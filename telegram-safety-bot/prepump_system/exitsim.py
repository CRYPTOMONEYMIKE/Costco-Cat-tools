#!/usr/bin/env python3
"""Component 10: PAPER-ONLY exit-rule simulator (exitsim-v1). Nothing posts, nothing trades.
For every coin in a cohort (prepump_watch flags, first-hour 'signal_up60' coins, matched controls, a seeded random sample of evaluated coins) we
simulate entering at the S60/flag price (3% haircut each way, see exitsim_config.json) and run several exit rules side by side on the stored
price path. EVERYTHING raw is logged so any new rule/threshold can be re-run later without re-collecting:
  ledgers/exitsim_raw.jsonl      (hash-chained, append-only)  entry rows (all entry features), path_chunk rows (every 5-15 min price+liquidity obs through 24h), tag rows
  ledgers/exitsim_results.jsonl  (hash-chained, append-only)  result rows (per coin x rule: legs, exit time/price/reason, gross/net return), metrics rows (peak, time-to-peak/2x, drawdowns, ...)
CSV exports: exports/exitsim_trades.csv, exitsim_rule_results.csv, exitsim_paths.csv.
Commands: tick | rerun | backfill_study | export | scorecard | status.   Rules are pure functions of (path, entry); see sim_rule().
Cohort labels: flag, signal_up60 (>=60% green 15m candles in first hour, >=3 candles), control_matched, random (seeded hash draw, outcome-blind);
source labels: forward (entered after exitsim went live), backfill_system (entered earlier, replayed from our stored prices), backfill_study (research-study candle paths)."""
import sys, csv, argparse
from common import *

SIMV = "exitsim-v1.1"   # v1.1: 2x confirmation no longer requires liquidity data on candle-only (study) paths; result ids carry the version (v1 rows are kept in the ledger, superseded)
DEFAULT = json.loads((CODE / "exitsim_config.json").read_text()) if (CODE / "exitsim_config.json").exists() else {}
def xcfg():
    p = CODE / "exitsim_config.json"
    return json.loads(p.read_text()) if p.exists() else DEFAULT
RAW = lambda: Ledger("exitsim_raw")
RES = lambda: Ledger("exitsim_results")
EXTRA_SCHEMA = """CREATE TABLE IF NOT EXISTS exitsim_coin(pool TEXT PRIMARY KEY, mint TEXT, source TEXT, t0 REAL, entry_price REAL, status TEXT,
  n_chunks INTEGER DEFAULT 0, last_pt_ts REAL DEFAULT 0, cohorts TEXT DEFAULT '[]', done_rules TEXT DEFAULT '[]', metrics_done INTEGER DEFAULT 0, kind TEXT DEFAULT 'poll');"""
def edb():
    d = db(); d.executescript(EXTRA_SCHEMA); return d

def spec_hash(spec): return hashlib.sha256(json.dumps({k: v for k, v in spec.items() if k not in ("desc", "active")}, sort_keys=True).encode()).hexdigest()[:8]   # 'active' is reporting-only and must not change a rule's identity
def active_rules(cfg): return [r for r in cfg["rules"] if r.get("active", True)]
def rule_key(spec): return f"{spec['name']}@{spec_hash(spec)}"
def liq_ok(o, cfg):
    """2x-confirmation liquidity check. Candle-only study paths ('gt') carry no liquidity, so they pass; live polls need liq >= min_liq_for_2x."""
    return o["pair"] == "gt" or (o["liq"] or 0) >= cfg["min_liq_for_2x"]
def pair8(p): return (p or "")[:8]

# ----------------------------------------------------------------------------- pure simulation core
def val(o, cfg=None):
    """Position value per token for an observation: 0 if the pair vanished OR the pool is effectively dead (liquidity < dead_liq_usd; after a rug the emptied pool
    keeps printing a garbage price, e.g. 0.31 vs 1e-5), else the price. Position cannot be sold in either case."""
    dead = (cfg or xcfg()).get("dead_liq_usd", 1000)
    if o["pair"] == "GONE" or (o["liq"] is not None and o["pair"] != "gt" and o["liq"] < dead): return 0.0
    return o["price"]

def alt_values(hist, cfg, entry):
    """Optimistic companion valuation: a dead/vanished pool is priced at the last good price seen before it died (DexScreener sometimes shows liq=0 with a frozen price after a
    pump.fun migration, so zero is the conservative bound and last-good the optimistic bound). Returns list aligned with hist."""
    out = []; last = entry
    for o in hist:
        v = val(o, cfg) if (o["price"] is not None or o["pair"] == "GONE") else None
        if v is None: out.append(last)
        elif v > 0: last = v; out.append(v)
        else: out.append(last)
    return out

def liq_trigger_at(hist, i, dcfg):
    """Replay of dumpwatch.price_triggers' liquidity part at observation i of `hist` (ascending obs dicts, incl. GONE rows).
    Same thresholds (config 'dump'): liquidity_pulled = pair gone (or liq down >= liq_pulled_pct) vs 1h max; liquidity_drop = >= liq_drop_pct vs the 1h max on the same pair; ref >= min_ref_liq."""
    cur = hist[i]; t = cur["ts"]
    rows = [r for r in hist[:i + 1] if r["ts"] >= t - 3 * 3600]
    if len(rows) < 3 or not any(r["price"] for r in reversed(rows)): return None
    gone = cur["pair"] == "GONE"
    ref_rows = [r for r in rows if r["ts"] >= t - dcfg["liq_ref_min"] * 60 and r["pair"] != "GONE" and r["liq"]]
    win = [r for r in rows if r["ts"] >= t - dcfg["liq_ref_min"] * 60 and r["pair"] == cur["pair"] and r["ts"] < cur["ts"]]
    if gone and ref_rows and max(r["liq"] for r in ref_rows) >= dcfg["min_ref_liq"]: return "liquidity_pulled"
    if win:
        ref = max((r["liq"] or 0) for r in win)
        if ref >= dcfg["min_ref_liq"] and cur["liq"] is not None:
            drop = (1 - cur["liq"] / ref) * 100
            if drop >= dcfg["liq_pulled_pct"]: return "liquidity_pulled"
            if drop >= dcfg["liq_drop_pct"]: return "liquidity_drop"
    return None

def net_ret(legs, entry, h, key="px"):
    """Return on the stake with entry at entry*(1+h) and each leg sold at px*(1-h). key='px_alt' = optimistic dead-pool valuation."""
    return sum(l["frac"] * l.get(key, l["px"]) * (1 - h) for l in legs) / (entry * (1 + h)) - 1

def sim_rule(spec, entry, t0, hist, as_of, cfg, dcfg):
    """Pure + causal. Returns {status: closed|open|no_data|not_applicable, legs:[{frac,ts,px,reason}]}.
    Observations are discrete polls: a stop/trigger fills at the FIRST poll that shows it (gap-through is captured at the observed price)."""
    H = cfg["horizon_h"] * 3600; tol = spec.get("tolerance_min", cfg["tolerance_min"]) * 60     # a rule may set a tighter per-rule tolerance (v1.2 short exits)
    obs = [(i, o) for i, o in enumerate(hist) if o["ts"] > t0 and (o["price"] is not None or o["pair"] == "GONE")]
    kind = spec["kind"]; alt = alt_values(hist, cfg, entry)
    if kind == "stop_hold" and spec.get("liq_exit") and obs and all(o["pair"] == "gt" for _, o in obs): return {"status": "not_applicable", "legs": [], "why": "candle-only path has no liquidity data"}
    def at_horizon(h_s, frac, reason, legs):
        for i, o in obs:
            if o["ts"] >= t0 + h_s:
                if o["ts"] <= t0 + h_s + tol: return {"status": "closed", "legs": legs + [{"frac": frac, "ts": o["ts"], "px": val(o, cfg), "px_alt": alt[i], "reason": reason}]}
                return {"status": "no_data", "legs": legs, "why": "first observation after horizon is too late"}
        if as_of >= t0 + h_s + tol: return {"status": "no_data", "legs": legs, "why": "no observation at horizon"}
        return {"status": "open", "legs": legs}
    if kind == "time":
        h_s = spec["hours"] * 3600
        return at_horizon(h_s, 1.0, f"time_stop_{spec['hours']}h", [])
    if kind == "stop_hold":
        stop_px = (1 - spec["stop"]) * entry
        for i, o in obs:
            if o["ts"] >= t0 + H: break
            v = val(o, cfg); why = None
            if spec.get("liq_exit"): why = liq_trigger_at(hist, i, dcfg)
            if why is None and v == 0.0: why = "pair_gone_or_dead_pool"
            if why is None and v <= stop_px: why = "hard_stop"
            if why: return {"status": "closed", "legs": [{"frac": 1.0, "ts": o["ts"], "px": v, "px_alt": alt[i], "reason": why}]}
        return at_horizon(H, 1.0, "hold_24h", [])
    if kind == "target_all":      # v1.2: sell the whole position at the confirmed multiple, else hold to 24h
        cnt = 0
        for i, o in obs:
            if o["ts"] >= t0 + H: break
            v = val(o, cfg)
            if v == 0.0: return {"status": "closed", "legs": [{"frac": 1.0, "ts": o["ts"], "px": 0.0, "px_alt": alt[i], "reason": "pair_gone_or_dead_pool"}]}
            if spec.get("stop") and v <= (1 - spec["stop"]) * entry: return {"status": "closed", "legs": [{"frac": 1.0, "ts": o["ts"], "px": v, "px_alt": alt[i], "reason": "hard_stop"}]}
            cnt = cnt + 1 if (v >= spec["mult"] * entry and liq_ok(o, cfg)) else 0
            if cnt >= cfg["confirm_polls"]: return {"status": "closed", "legs": [{"frac": 1.0, "ts": o["ts"], "px": v, "px_alt": alt[i], "reason": f"take_{spec['mult']:g}x_all"}]}
        return at_horizon(H, 1.0, "hold_24h", [])
    if kind == "half_trail":
        peak = entry; hit = False; cnt = 0; legs = []; rem = 1.0
        for i, o in obs:
            if o["ts"] >= t0 + H: break
            v = val(o, cfg)
            if v == 0.0:
                return {"status": "closed", "legs": legs + [{"frac": rem, "ts": o["ts"], "px": 0.0, "px_alt": alt[i], "reason": "pair_gone_or_dead_pool"}]}
            if not hit:
                if spec.get("stop") and v <= (1 - spec["stop"]) * entry:
                    return {"status": "closed", "legs": [{"frac": 1.0, "ts": o["ts"], "px": v, "px_alt": alt[i], "reason": "hard_stop"}]}
                cnt = cnt + 1 if (v >= spec["mult"] * entry and liq_ok(o, cfg)) else 0
                if cnt >= cfg["confirm_polls"]:
                    legs.append({"frac": spec["sell_frac"], "ts": o["ts"], "px": v, "px_alt": alt[i], "reason": f"take_{spec['mult']:g}x"}); rem = round(1 - spec["sell_frac"], 6); hit = True
                peak = max(peak, v)
            else:
                if v <= (1 - spec["trail"]) * peak:
                    return {"status": "closed", "legs": legs + [{"frac": rem, "ts": o["ts"], "px": v, "px_alt": alt[i], "reason": "trail_stop"}]}
                peak = max(peak, v)
        return at_horizon(H, rem, "hold_24h", legs)
    raise ValueError(f"unknown rule kind {kind}")

def path_metrics(entry, t0, hist, cfg):
    """Per-coin raw metrics over (t0, t0+24h+tol]: peak, time-to-peak, time-to-2x, drawdown before/after peak, liquidity path facts."""
    H = cfg["horizon_h"] * 3600; tol = cfg["tolerance_min"] * 60
    obs = [o for o in hist if t0 < o["ts"] <= t0 + H + tol and (o["price"] is not None or o["pair"] == "GONE")]
    if not obs: return {"n_points": 0}
    pts = [(o["ts"], val(o, cfg), o) for o in obs]
    peak = entry; peak_ts = t0; run = entry; mdd = 0.0; mdd_before = 0.0; minp = entry; min_ts = t0; t2x = None; t2xc = None; cnt = 0; tm30 = None
    cut = None
    for ts, p, o in pts:
        if p > peak: peak, peak_ts = p, ts
    for ts, p, o in pts:
        if ts <= peak_ts:
            run = max(run, p); mdd_before = min(mdd_before, p / run - 1)
        if p < minp: minp, min_ts = p, ts
        if t2x is None and p >= 2 * entry: t2x = ts
        cnt = cnt + 1 if (p >= 2 * entry and liq_ok(o, cfg)) else 0
        if t2xc is None and cnt >= cfg["confirm_polls"]: t2xc = ts
        if tm30 is None and p <= 0.7 * entry: tm30 = ts
    r2 = entry; mdd_all = 0.0
    for ts, p, o in pts:
        r2 = max(r2, p); mdd_all = min(mdd_all, p / r2 - 1)
    pre_peak = [p for ts, p, o in pts if ts <= peak_ts]
    liqs = [o["liq"] for ts, p, o in pts if o["liq"]]
    gaps = [(b[0] - a[0]) / 60 for a, b in zip(pts, pts[1:])]
    first_gone = next((ts for ts, p, o in pts if p == 0.0), None)
    return {"n_points": len(pts), "peak_x": round(peak / entry, 4), "time_to_peak_min": round((peak_ts - t0) / 60, 1),
            "time_to_2x_min": round((t2x - t0) / 60, 1) if t2x else None, "time_to_2x_confirmed_min": round((t2xc - t0) / 60, 1) if t2xc else None,
            "max_drawdown_before_peak": round(mdd_before, 4), "min_x_before_peak": round(min(pre_peak + [entry]) / entry, 4),
            "max_drawdown_any": round(mdd_all, 4), "min_x": round(minp / entry, 4), "time_to_min_min": round((min_ts - t0) / 60, 1),
            "time_to_minus30_min": round((tm30 - t0) / 60, 1) if tm30 else None, "last_x": round(pts[-1][1] / entry, 4),
            "first_obs_delay_min": round((pts[0][0] - t0) / 60, 1), "liq_obs_frac": round(sum(1 for ts, p, o in pts if o["liq"] is not None) / len(pts), 3), "max_gap_min": round(max(gaps), 1) if gaps else None,
            "min_liq": min(liqs) if liqs else None, "max_liq": max(liqs) if liqs else None, "last_liq": liqs[-1] if liqs else None,
            "first_dead_or_gone_min": round((first_gone - t0) / 60, 1) if first_gone else None}

def complete(t0, hist, as_of, cfg):
    H = t0 + cfg["horizon_h"] * 3600; tol = cfg["tolerance_min"] * 60
    return any(o["ts"] >= H for o in hist) or as_of >= H + tol

# ----------------------------------------------------------------------------- data access
def load_hist(mint, t0, as_of_cap=None, cfg=None):
    cfg = cfg or xcfg(); end = t0 + cfg["horizon_h"] * 3600 + cfg["tolerance_min"] * 60 + 7200
    rows = db().execute("SELECT ts, price, liq, vol_m5, buys_m5, sells_m5, pair FROM prices WHERE mint=? AND ts>=? AND ts<=? ORDER BY ts", (mint, t0 - 3 * 3600, end)).fetchall()
    return [{"ts": r["ts"], "price": r["price"], "liq": r["liq"], "vol_m5": r["vol_m5"], "buys_m5": r["buys_m5"], "sells_m5": r["sells_m5"], "pair": pair8(r["pair"])} for r in rows]

def pt_to_row(o): return [round(o["ts"], 2), o["price"], o["liq"], o["pair"], o.get("vol_m5"), o.get("buys_m5"), o.get("sells_m5")]
def row_to_obs(r): return {"ts": r[0], "price": r[1], "liq": r[2], "pair": r[3], "vol_m5": r[4], "buys_m5": r[5], "sells_m5": r[6]}

def daypart(ts, cfg=None):
    cfg = cfg or xcfg(); h = datetime.datetime.fromtimestamp(ts, TZ).hour
    part = "night_00_06" if h < 6 else "morning_06_12" if h < 12 else "afternoon_12_18" if h < 18 else "evening_18_24"
    night = h >= cfg["night_start_pt"] or h < cfg["night_end_pt"]
    return h, part, ("night" if night else "day")

def random_draw(pool, cfg=None):
    cfg = cfg or xcfg(); hx = hashlib.sha256((cfg["random_seed"] + pool).encode()).hexdigest()
    return (int(hx[:8], 16) % 10000) / 100.0 < cfg["random_draw_pct"], hx[:16]

def start_ts():
    v = meta_get("exitsim_start_ts")
    if v is None: meta_set("exitsim_start_ts", now()); v = meta_get("exitsim_start_ts")
    return float(v)

EXCLUDED_RULES = ("hard_block", "no_candles", "stale_candles")

def cohorts_for(ev, f, ctrl_pools, cfg):
    c = []
    if ev["flagged"]: c.append("flag")
    if f and f.get("up_frac") is not None and f.get("n_candles", 0) >= cfg["signal_min_candles"] and f["up_frac"] >= cfg["signal_up_frac"] and ev["rule"] not in EXCLUDED_RULES: c.append("signal_up60")
    if ev["pool"] in ctrl_pools: c.append("control_matched")
    if ev["rule"] not in EXCLUDED_RULES and random_draw(ev["pool"], cfg)[0]: c.append("random")
    return c

def ctrl_set():
    p = Ledger("prepump_watch"); return {r["data"]["pool"] for r in p.rows("control")}

def make_entry(ev, f, cohorts, source, cfg):
    d = db(); t0 = ev["ts"]; h_pt, part, dn = daypart(t0, cfg); price = f.get("price60")
    snaps = [{"stage": r["stage"], "ts": iso(r["ts"]), "age_min": r["age_min"], "price": r["dx_price"] or r["price"], "liq": r["dx_liq"] or r["liq"], "fdv": r["fdv"], "vol_h1": r["vol_h1"],
              "buys_h1": r["buys_h1"], "sells_h1": r["sells_h1"], "pc_h1": r["pc_h1"]} for r in d.execute("SELECT * FROM snapshots WHERE pool=? AND missed=0 ORDER BY ts", (ev["pool"],)).fetchall()]
    rnd, hx = random_draw(ev["pool"], cfg)
    return {"sim_version": SIMV, "pool": ev["pool"], "mint": ev["mint"], "name": f.get("name"), "source": source, "cohorts": cohorts, "t0_unix": t0, "t0": iso(t0),
            "hour_pt": h_pt, "daypart": part, "day_night": dn, "entry_price_gross": price, "entry_price_effective": price * (1 + cfg["haircut_each_way"]), "haircut_each_way": cfg["haircut_each_way"],
            "liq": f.get("liq"), "mcap_fdv": f.get("fdv"), "holders": f.get("holders"), "age_min": f.get("snap_age_min"), "created_at": f.get("created_at"),
            "up_frac": f.get("up_frac"), "ret60": f.get("ret60"), "n_candles": f.get("n_candles"), "organic_share": f.get("organic_share"), "organic_vol_h1": f.get("organic_vol_h1"),
            "vol_h1": f.get("vol_h1"), "buys_h1": f.get("buys_h1"), "sells_h1": f.get("sells_h1"), "top1_pct": f.get("top1_pct"), "top10_ex_pool": f.get("top10_ex_pool"),
            "dex": f.get("dex"), "decision_rule": ev["rule"], "flagged": ev["flagged"], "liq_bucket": ev["liq_bucket"], "organic_pass": ev["rule"] not in ("bot_volume_discount", "organic_volume_low", "organic_unknown"),
            "random_draw": {"drawn": rnd, "pct": cfg["random_draw_pct"], "hash16": hx, "seed": cfg["random_seed"], "uses_outcomes": False},
            "pre_entry_snapshots": snaps, "features": f, "path_kind": "dexscreener_poll_5_15min", "entry_assumption": "S60 snapshot/flag price (instant action; real-world lag would be worse)"}

# ----------------------------------------------------------------------------- the engine
def _write_chunks(d, pool, mint, t0, obs_rows, st, final, raw):
    """Append path obs not yet in the raw ledger (>= 24 new points or at finalisation)."""
    new = [o for o in obs_rows if o["ts"] > st["last_pt_ts"]]
    if not new or (len(new) < 24 and not final): return st["n_chunks"], st["last_pt_ts"]
    n = st["n_chunks"]; last = st["last_pt_ts"]
    for i in range(0, len(new), 100):
        ch = new[i:i + 100]
        raw.append("path_chunk", f"{pool}|{n}", {"pool": pool, "mint": mint, "n": n, "t0_unix": t0, "cols": ["ts", "price", "liq", "pair8", "vol_m5", "buys_m5", "sells_m5"],
                   "points": [pt_to_row(o) for o in ch], "final": bool(final and i + 100 >= len(new))}, ts=ch[-1]["ts"], once=False)
        n += 1; last = ch[-1]["ts"]
    return n, last

def advance_coin(row, cfg, raw, res, as_of=None, hist=None, static=False):
    d = edb(); dcfg = load_config()["dump"]; as_of = as_of or now(); t0 = row["t0"]; entry = row["entry_price"]
    hist = hist if hist is not None else load_hist(row["mint"], t0, cfg=cfg)
    H = cfg["horizon_h"] * 3600; tol = cfg["tolerance_min"] * 60
    path = [o for o in hist if t0 < o["ts"] <= t0 + H + tol and (o["price"] is not None or o["pair"] == "GONE")]
    fin = complete(t0, hist, as_of, cfg)
    n, last = _write_chunks(d, row["pool"], row["mint"], t0, path, row, fin or static, raw)
    done = set(json.loads(row["done_rules"])); changed = False
    for spec in active_rules(cfg):
        k = rule_key(spec)
        if k in done: continue
        r = sim_rule(spec, entry, t0, hist, as_of, cfg, dcfg)
        if r["status"] == "open": continue
        write_result(res, row, spec, r, cfg, as_of); done.add(k); changed = True
    md = row["metrics_done"]
    if (fin or static) and not md:
        m = path_metrics(entry, t0, hist, cfg); m.update({"pool": row["pool"], "mint": row["mint"], "source": row["source"], "sim_version": SIMV, "path_complete": bool(fin)})
        res.append("metrics", f"{row['pool']}|{SIMV}", m, ts=as_of, once=False); md = 1
    status = row["status"]
    if fin and all(rule_key(sp) in done for sp in active_rules(cfg)): status = "done" if path else "no_path"
    d.execute("UPDATE exitsim_coin SET n_chunks=?, last_pt_ts=?, done_rules=?, metrics_done=?, status=? WHERE pool=?", (n, last, json.dumps(sorted(done)), md, status, row["pool"]))
    return changed

def write_result(res, row, spec, r, cfg, as_of):
    entry = row["entry_price"]; legs = r.get("legs", [])
    data = {"pool": row["pool"], "mint": row["mint"], "source": row["source"], "rule": spec["name"], "spec_hash": spec_hash(spec), "spec": {k: v for k, v in spec.items() if k != "desc"},
            "sim_version": SIMV, "rules_version": cfg.get("version"), "status": r["status"], "why": r.get("why"), "entry_price_gross": entry, "entry_ts": row["t0"], "haircut_each_way": cfg["haircut_each_way"],
            "rule_added_at": spec.get("added_at"), "entered_after_rule_added": (row["t0"] >= parse_iso(spec["added_at"])) if spec.get("added_at") else None}
    if r["status"] == "closed" and abs(sum(l["frac"] for l in legs) - 1) < 1e-6:
        h = cfg["haircut_each_way"]; nr = net_ret(legs, entry, h); last = legs[-1]
        data.update({"legs": [{**l, "ts_iso": iso(l["ts"]), "x_vs_entry": round(l["px"] / entry, 4)} for l in legs], "exit_ts": last["ts"], "exit_ts_iso": iso(last["ts"]), "hold_min": round((last["ts"] - row["t0"]) / 60, 1),
                     "exit_reason": last["reason"], "first_leg_reason": legs[0]["reason"], "gross_ret": round(sum(l["frac"] * l["px"] for l in legs) / entry - 1, 5),
                     "net_ret": round(nr, 5), "net_ret_lastgood": round(net_ret(legs, entry, h, "px_alt"), 5), "pnl_per_100": round(100 * nr, 2)})
    res.append("result", f"{row['pool']}|{rule_key(spec)}|{SIMV}", data, ts=as_of, once=False)

def tick(score=True, force=False, budget_s=20):
    """Called from collector.tick (every ~5 min via the `score` flag) and from watchdog.sh as a fallback. Idempotent; flock-protected."""
    if not force and not score: return 0
    if not force and now() - float(meta_get("exitsim_last_run", 0)) < 240: return 0
    lk = open(P.data / ".exitsim.lock", "w")
    try: fcntl.flock(lk, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError: return 0
    try:
        t_end = now() + budget_s; cfg = xcfg(); d = edb(); st0 = start_ts(); raw = RAW(); res = RES(); ctrls = ctrl_set(); n_new = 0
        evs = d.execute("""SELECT e.* FROM evals e LEFT JOIN exitsim_coin c ON c.pool=e.pool WHERE c.pool IS NULL OR (c.status='skip' AND e.pool IN (%s))""" % ",".join("?" * len(ctrls)) if ctrls else
                        "SELECT e.* FROM evals e LEFT JOIN exitsim_coin c ON c.pool=e.pool WHERE c.pool IS NULL", list(ctrls)).fetchall()
        for ev in evs:
            if now() > t_end: break
            f = json.loads(ev["features"]); coh = cohorts_for(ev, f, ctrls, cfg)
            if not coh or not f.get("price60"):
                d.execute("INSERT OR IGNORE INTO exitsim_coin(pool,mint,source,t0,entry_price,status) VALUES(?,?,?,?,?,'skip')", (ev["pool"], ev["mint"], None, ev["ts"], f.get("price60"))); continue
            source = "forward" if ev["ts"] >= st0 else "backfill_system"
            raw.append("entry", ev["pool"], make_entry(ev, f, coh, source, cfg), ts=ev["ts"], once=False)
            d.execute("INSERT OR REPLACE INTO exitsim_coin(pool,mint,source,t0,entry_price,status,cohorts) VALUES(?,?,?,?,?,'active',?)", (ev["pool"], ev["mint"], source, ev["ts"], f["price60"], json.dumps(coh))); n_new += 1
        # cohort tags learned after entry (matched controls are drawn >= 4h after the flag)
        for r in d.execute("SELECT * FROM exitsim_coin WHERE status!='skip'").fetchall():
            coh = set(json.loads(r["cohorts"]))
            if r["pool"] in ctrls and "control_matched" not in coh:
                coh.add("control_matched"); raw.append("tag", f"{r['pool']}|control_matched", {"pool": r["pool"], "cohort": "control_matched", "learned_at": iso()}, once=False)
                d.execute("UPDATE exitsim_coin SET cohorts=? WHERE pool=?", (json.dumps(sorted(coh)), r["pool"]))
        for r in d.execute("SELECT * FROM exitsim_coin WHERE status='active' AND kind='poll' ORDER BY t0").fetchall():
            if now() > t_end: break
            advance_coin(r, cfg, raw, res)
        meta_set("exitsim_last_run", now())
        return n_new
    finally:
        fcntl.flock(lk, fcntl.LOCK_UN); lk.close()

# ----------------------------------------------------------------------------- rebuild state / rerun on raw ledger
def load_raw():
    """Reassemble coins from the raw ledger: {pool: {entry, points[obs]}}."""
    coins = {}
    for r in RAW().rows():
        if r["type"] == "entry": coins.setdefault(r["id"], {"entry": r["data"], "chunks": {}, "tags": set()})
        elif r["type"] == "path_chunk":
            c = coins.setdefault(r["data"]["pool"], {"entry": None, "chunks": {}, "tags": set()}); c["chunks"][r["data"]["n"]] = r["data"]["points"]
        elif r["type"] == "tag":
            coins.setdefault(r["data"]["pool"], {"entry": None, "chunks": {}, "tags": set()})["tags"].add(r["data"]["cohort"])
    for p, c in coins.items():
        pts = [row_to_obs(x) for n in sorted(c["chunks"]) for x in c["chunks"][n]]
        c["obs"] = sorted({o["ts"]: o for o in pts}.values(), key=lambda o: o["ts"])
        if c["entry"]: c["entry"]["cohorts"] = sorted(set(c["entry"]["cohorts"]) | c["tags"])
    return {p: c for p, c in coins.items() if c["entry"]}

def rerun(rules_file=None, since_version=None):
    """Evaluate every rule spec in exitsim_config.json (or --rules-file) on every stored raw path of FINISHED/static coins; append result rows not yet present
    (still-active coins are picked up by tick(), which evaluates every configured rule from the live prices). This is how a NEW exit rule / threshold is tested later on the
    same data without re-collecting. Also (re)writes the per-coin metrics row for the current sim version when missing."""
    cfg = json.loads(json.dumps(xcfg()))
    if rules_file: cfg["rules"] = json.loads(Path(rules_file).read_text())
    dcfg = load_config()["dump"]; res = RES(); have = {r["id"] for r in res.rows("result")}; havem = {r["id"] for r in res.rows("metrics")}; coins = load_raw(); n = 0
    active = {r["pool"] for r in edb().execute("SELECT pool FROM exitsim_coin WHERE status='active'").fetchall()}
    for pool, c in coins.items():
        if pool in active: continue
        e = c["entry"]; t0 = e["t0_unix"]; entry = e["entry_price_gross"]; obs = c["obs"]
        as_of = e.get("static_as_of") or max([o["ts"] for o in obs] + [t0])
        if e["source"] != "backfill_study" and now() - t0 > cfg["horizon_h"] * 3600 + 7200: as_of = now()
        row = {"pool": pool, "mint": e["mint"], "source": e["source"], "t0": t0, "entry_price": entry}
        for spec in active_rules(cfg):
            if f"{pool}|{rule_key(spec)}|{SIMV}" in have: continue
            r = sim_rule(spec, entry, t0, obs, as_of, cfg, dcfg)
            if r["status"] == "open": continue
            write_result(res, row, spec, r, cfg, as_of); n += 1
        if f"{pool}|{SIMV}" not in havem and (complete(t0, obs, as_of, cfg) or e["source"] == "backfill_study"):
            m = path_metrics(entry, t0, obs, cfg); m.update({"pool": pool, "mint": e["mint"], "source": e["source"], "sim_version": SIMV, "path_complete": bool(complete(t0, obs, as_of, cfg))})
            res.append("metrics", f"{pool}|{SIMV}", m, ts=as_of, once=False)
    return n

def rebuild_state():
    """Rebuild the operational sqlite state from the ledgers (only needed if state.db rows were lost)."""
    d = edb(); coins = load_raw(); have = {r["id"] for r in RES().rows("result")}; cfg = xcfg()
    for pool, c in coins.items():
        e = c["entry"]; done = [k for k in (rule_key(s) for s in cfg["rules"]) if f"{pool}|{k}|{SIMV}" in have]
        d.execute("INSERT OR IGNORE INTO exitsim_coin(pool,mint,source,t0,entry_price,status,n_chunks,last_pt_ts,cohorts,done_rules,kind) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                  (pool, e["mint"], e["source"], e["t0_unix"], e["entry_price_gross"], "active" if e["source"] != "backfill_study" else "done", len(c["chunks"]),
                   c["obs"][-1]["ts"] if c["obs"] else 0, json.dumps(e["cohorts"]), json.dumps(done), "static" if e["source"] == "backfill_study" else "poll"))

# ----------------------------------------------------------------------------- study backfill (research candle paths)
STUDY = CODE.parent / "prepump_research"
def backfill_study():
    """Backfill from the research study's GeckoTerminal 15-min candles (paths = candle CLOSES on a 15-min grid, flat-filled over no-trade gaps; no liquidity data, so the
    liquidity-drop rule is not applicable). Entry = close of the last first-hour candle. Labelled source=backfill_study; selection-biased sample (promoted/scanned tokens)."""
    cfg = xcfg(); d = edb(); raw = RAW(); res = RES(); dcfg = load_config()["dump"]
    rows = json.loads((STUDY / "launch_anchor_rows.json").read_text()); m2 = {r["mint"]: r for r in json.loads((STUDY / "master2.json").read_text())}
    gt = json.loads((STUDY / "gt_cache.json").read_text()); sys_mints = {r["mint"] for r in d.execute("SELECT mint FROM exitsim_coin WHERE status!='skip'")}
    n = skipped = 0
    for r in rows:
        mint = r["mint"]; b = m2.get(mint) or {}; pool = b.get("pool")
        if not pool or mint in sys_mints or d.execute("SELECT 1 FROM exitsim_coin WHERE pool=?", (pool,)).fetchone(): skipped += 1; continue
        c = sorted(gt.get(pool, {}).get("candles") or [])
        if not c or not b.get("launch_covered"): skipped += 1; continue
        T = c[0][0] + 3600; pre = [k for k in c if k[0] < T]; post = [k for k in c if k[0] >= T]
        if not pre or not post: skipped += 1; continue
        entry = pre[-1][4]; t0 = pre[-1][0] + 900
        if not entry: skipped += 1; continue
        byts = {k[0]: k[4] for k in c}; last_close = entry; hist = []; ts = pre[-1][0] + 900; end = c[-1][0] + 900; ff = 0
        while ts <= min(end, t0 + cfg["horizon_h"] * 3600 + cfg["tolerance_min"] * 60):
            cs = ts - 900                     # the candle that closes at ts
            if cs in byts: last_close = byts[cs]
            else: ff += 1
            hist.append({"ts": float(ts), "price": last_close, "liq": None, "pair": "gt", "vol_m5": None, "buys_m5": None, "sells_m5": None}); ts += 900
        coh = []
        if r["up_frac"] >= cfg["signal_up_frac"] and r["n_c"] >= cfg["signal_min_candles"]: coh.append("signal_up60")
        if r["arm"] == "random_control": coh.append("random")
        h_pt, part, dn = daypart(t0, cfg)
        f = {"up_frac": r["up_frac"], "ret60": r["ret60"], "n_candles": r["n_c"], "vol60_usd": r["vol60"], "maxup_first_hour": r["maxup"], "dd_first_hour": r["dd"], "arm": r["arm"], "symbol": r.get("symbol"),
             "scan_time_snapshot_NOT_AT_ENTRY": {k: b.get(k) for k in ("holders", "liq0", "fdv0", "top10_ex_pool", "age_h0", "baseline_at")}}
        e = {"sim_version": SIMV, "pool": pool, "mint": mint, "name": r.get("symbol"), "source": "backfill_study", "cohorts": coh, "t0_unix": t0, "t0": iso(t0), "hour_pt": h_pt, "daypart": part, "day_night": dn,
             "entry_price_gross": entry, "entry_price_effective": entry * (1 + cfg["haircut_each_way"]), "haircut_each_way": cfg["haircut_each_way"], "liq": None, "mcap_fdv": None, "holders": None,
             "age_min": 60.0, "created_at": iso(c[0][0]), "up_frac": r["up_frac"], "ret60": r["ret60"], "n_candles": r["n_c"], "decision_rule": "study_first_hour_features", "flagged": 0, "organic_pass": None,
             "path_kind": "gt_15m_candle_close_ffilled", "ffilled_points": ff, "static_as_of": float(hist[-1]["ts"]) if hist else None, "features": f,
             "entry_assumption": "close of last first-hour 15m candle; liquidity/mcap/holders at entry unknown (scan-time values stored under features)", "random_draw": None}
        raw.append("entry", pool, e, ts=t0, once=False)
        row = {"pool": pool, "mint": mint, "source": "backfill_study", "t0": t0, "entry_price": entry, "status": "done", "n_chunks": 0, "last_pt_ts": 0, "cohorts": json.dumps(coh), "done_rules": "[]", "metrics_done": 0}
        d.execute("INSERT OR REPLACE INTO exitsim_coin(pool,mint,source,t0,entry_price,status,cohorts,kind) VALUES(?,?,?,?,?,'done',?,'static')", (pool, mint, "backfill_study", t0, entry, json.dumps(coh)))
        as_of = float(hist[-1]["ts"]) if hist else t0
        advance_coin(row, cfg, raw, res, as_of=as_of, hist=hist, static=True)
        d.execute("UPDATE exitsim_coin SET status='done' WHERE pool=?", (pool,)); n += 1
    return n, skipped

# ----------------------------------------------------------------------------- exports + scorecard
def entries_and_results():
    ent = {}; 
    for r in RAW().rows():
        if r["type"] == "entry": ent[r["id"]] = r["data"]
    for r in RAW().rows("tag"): 
        if r["data"]["pool"] in ent and r["data"]["cohort"] not in ent[r["data"]["pool"]]["cohorts"]: ent[r["data"]["pool"]]["cohorts"] = list(ent[r["data"]["pool"]]["cohorts"]) + [r["data"]["cohort"]]
    seen = {}
    for r in RES().rows("result"):
        if r["data"].get("sim_version") == SIMV: seen.setdefault(r["id"], r["data"])
    results = list(seen.values()); metrics = {}
    for d_ in results:     # reporting source: a coin entered BEFORE a rule was pre-registered is a replay of that rule (backfill_system), not forward evidence for it
        e_ = ent.get(d_["pool"]); d_["_src"] = e_["source"] if e_ else d_.get("source")
        if d_.get("entered_after_rule_added") is False and d_["_src"] == "forward": d_["_src"] = "backfill_system"
    for r in RES().rows("metrics"):
        if r["data"].get("sim_version") == SIMV: metrics.setdefault(r["data"]["pool"], r["data"])
    return ent, results, metrics

def export_csv():
    cfg = xcfg(); coins = load_raw(); res = [r for r in RES().rows("result") if r["data"].get("sim_version") == SIMV]; mets = {r["data"]["pool"]: r["data"] for r in RES().rows("metrics") if r["data"].get("sim_version") == SIMV}
    with open(P.exports / "exitsim_trades.csv", "w", newline="") as f:
        w = csv.writer(f); cols = ["pool", "mint", "name", "source", "cohorts", "entry_ts", "hour_pt", "daypart", "day_night", "entry_price", "liq", "mcap_fdv", "holders", "age_min", "up_frac", "ret60", "n_candles", "organic_share",
                                   "vol_h1", "decision_rule", "peak_x", "time_to_peak_min", "time_to_2x_min", "time_to_2x_confirmed_min", "max_drawdown_before_peak", "max_drawdown_any", "min_x", "time_to_minus30_min", "last_x", "n_points", "max_gap_min", "min_liq", "first_dead_or_gone_min"]
        w.writerow(cols)
        for p, c in coins.items():
            e = c["entry"]; m = mets.get(p, {})
            w.writerow([p, e["mint"], e.get("name"), e["source"], "|".join(e["cohorts"]), e["t0"], e["hour_pt"], e["daypart"], e["day_night"], e["entry_price_gross"], e.get("liq"), e.get("mcap_fdv"), e.get("holders"), e.get("age_min"),
                        e.get("up_frac"), e.get("ret60"), e.get("n_candles"), e.get("organic_share"), e.get("vol_h1"), e.get("decision_rule")] + [m.get(k) for k in cols[20:]])
    with open(P.exports / "exitsim_rule_results.csv", "w", newline="") as f:
        w = csv.writer(f); w.writerow(["pool", "source", "cohorts", "day_night", "rule", "spec_hash", "status", "exit_ts", "hold_min", "exit_reason", "first_leg_reason", "legs_json", "gross_ret", "net_ret", "haircut_each_way", "pnl_per_100"])
        for r in res:
            d = r["data"]; c = coins.get(d["pool"], {}).get("entry") or {}
            w.writerow([d["pool"], d["source"], "|".join(c.get("cohorts", [])), c.get("day_night"), d["rule"], d["spec_hash"], d["status"], d.get("exit_ts_iso"), d.get("hold_min"), d.get("exit_reason"), d.get("first_leg_reason"),
                        json.dumps(d.get("legs")), d.get("gross_ret"), d.get("net_ret"), d["haircut_each_way"], d.get("pnl_per_100")])
    with open(P.exports / "exitsim_paths.csv", "w", newline="") as f:
        w = csv.writer(f); w.writerow(["pool", "mint", "source", "ts", "iso_pt", "min_since_entry", "price", "liq", "pair8", "vol_m5", "buys_m5", "sells_m5", "x_vs_entry", "running_peak_x", "drawdown_from_peak"])
        for p, c in coins.items():
            e = c["entry"]; ent = e["entry_price_gross"]; pk = 1.0
            for o in c["obs"]:
                v = val(o, cfg); x = v / ent; pk = max(pk, x)
                w.writerow([p, e["mint"], e["source"], o["ts"], iso(o["ts"]), round((o["ts"] - e["t0_unix"]) / 60, 1), o["price"], o["liq"], o["pair"], o["vol_m5"], o["buys_m5"], o["sells_m5"], round(x, 4), round(pk, 4), round(x / pk - 1, 4)])
    with open(P.exports / "exitsim_peak_timing.csv", "w", newline="") as f:
        rows = peak_timing_rows(cfg, coins)
        if rows:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys())); w.writeheader(); [w.writerow(r) for r in rows]
    return len(coins), len(res)

# ----------------------------------------------------------------------------- reporting-only glitch guard (sections 10 and 12)
# A return over +900% (net_ret > 9.0), or a gross/official-fill price print that implies that,
# is excluded from averages, win rates, medians, P&L and flag-vs-random differences only.
# Raw ledger rows are never deleted or rewritten. Trading rules and frozen thresholds are unchanged.
# Mike approved 2026-11-15 10:20 PM Pacific.
OUTLIER_NET = 9.0  # exclusive: over +900% net

def implied_price_ret(row):
    """Gross return implied by entry vs any positive official sale-leg fill (not last-good alt)."""
    entry = row.get("entry_price_gross") or 0
    if not entry or entry <= 0:
        return None
    pxs = [l.get("px") for l in (row.get("legs") or []) if isinstance(l, dict) and l.get("px") is not None and l.get("px") > 0]
    if not pxs:
        return None
    return max(pxs) / entry - 1

def is_outlier_row(row):
    """True if this closed paper trade's recorded return or official fill is over +900%."""
    if not row:
        return False
    for v in (row.get("net_ret"), row.get("gross_ret"), implied_price_ret(row)):
        if v is not None and v > OUTLIER_NET:
            return True
    return False

def split_outliers(rows):
    """Split into (headline_rows, outlier_rows). Does not mutate or drop raw data."""
    clean, bad = [], []
    for r in rows or []:
        (bad if is_outlier_row(r) else clean).append(r)
    return clean, bad

def collect_glitch_trades(results, active_names=None):
    """Deduped closed trades excluded from averages, stable by source / pool / rule."""
    seen, out = set(), []
    for r in results or []:
        if r.get("status") != "closed" or not is_outlier_row(r):
            continue
        if active_names is not None and r.get("rule") not in active_names:
            continue
        k = (r.get("source") or r.get("_src"), r.get("pool"), r.get("rule"), r.get("spec_hash"))
        if k in seen:
            continue
        seen.add(k)
        out.append(r)
    out.sort(key=lambda r: (-(r.get("net_ret") if r.get("net_ret") is not None else r.get("gross_ret") or 0), str(r.get("source") or ""), str(r.get("pool") or ""), str(r.get("rule") or "")))
    return out

def _pct_ret(x, d=1):
    return "n/a" if x is None else f"{x * 100:+.{d}f}%"

def glitch_exclusion_md(results, ent=None, active_names=None):
    """Markdown block listing trades left out of the averages. Empty string if none."""
    bad = collect_glitch_trades(results, active_names=active_names)
    if not bad:
        return ""
    n_pools = len({r.get("pool") for r in bad})
    s = "### Excluded as likely price glitch (>+900%)\n"
    s += (f"Reporting only (Mike approved 2026-11-15 10:20 PM Pacific). **{len(bad)}** closed paper trade(s) across "
          f"**{n_pools}** unique pool(s) had a return over +900% (net, gross, or official fill) and were excluded from "
          "the averages, win rates, medians, P&L and flag-vs-random differences in this section. "
          "Raw ledger rows were kept (append-only). No trading rule, frozen threshold, or entry/exit logic changed. "
          "The last-good (optimistic) column also skips last-good values over +900% even when the official net was not, "
          "so a dead-pool exit at 0 with a glitch last-good price stays in official EV as a -100% trade.\n\n")
    lines = []
    for r in bad:
        e = (ent or {}).get(r.get("pool") or "", {})
        cohorts = e.get("cohorts") or []
        if isinstance(cohorts, str):
            cohorts = [cohorts]
        last = (r.get("legs") or [{}])[-1] if r.get("legs") else {}
        if not isinstance(last, dict):
            last = {}
        lines.append([
            r.get("source") or r.get("_src") or "",
            ", ".join(cohorts) if cohorts else "",
            r.get("pool") or "",
            (r.get("mint") or "")[:12],
            r.get("rule") or "",
            _pct_ret(r.get("net_ret")),
            _pct_ret(r.get("gross_ret") if r.get("gross_ret") is not None else implied_price_ret(r)),
            r.get("exit_reason") or "",
            r.get("exit_ts_iso") or last.get("ts_iso") or "",
        ])
    s += _mdtable(lines, ["Source", "Cohorts", "Pool", "Mint (prefix)", "Rule", "Net return", "Gross / implied", "Exit reason", "Exit time (Pacific)"]) + "\n"
    return s

def _stats(rs, cfg, stress=True):
    """rs: result dicts (closed). Returns row stats with net returns at the stored haircut and at the stress haircut.
    Trades with a return over +900% (likely price glitches) are excluded from averages only; raw rows are not modified."""
    clean, bad = split_outliers(rs)
    n = len(clean)
    if not n:
        return None
    nr = [r["net_ret"] for r in clean]; hs = cfg["stress_haircut_each_way"]
    st = [net_ret(r["legs"], r["entry_price_gross"], hs) for r in clean]
    lg = [r.get("net_ret_lastgood", r["net_ret"]) for r in clean if (r.get("net_ret_lastgood", r["net_ret"]) is None or r.get("net_ret_lastgood", r["net_ret"]) <= OUTLIER_NET)]
    return {"n": n, "win": sum(1 for x in nr if x > 0) / n, "avg": sum(nr) / n, "med": median(nr), "worst": min(nr), "pnl": 100 * sum(nr),
            "avg_stress": sum(st) / n, "avg_lg": (sum(lg) / len(lg)) if lg else None, "n_glitch": len(bad), "n_raw": n + len(bad)}

def md_section(date=None):
    cfg = xcfg(); ent, results, metrics = entries_and_results(); s = "## 10. Exit-rule paper simulation (exitsim-v1.2 rule set) - PAPER ONLY, nothing traded or posted\n"
    s += f"Entry = flag/S60 price with a **{cfg['haircut_each_way']*100:.0f}% haircut each way** (stress column: {cfg['stress_haircut_each_way']*100:.0f}%). Stops/triggers fill at the first 5-15 min poll that shows them; a vanished pair is valued at 0. `$100/trade` = sum of net P&L if $100 were staked on every closed trade. **n < {cfg['min_closed_for_result']} closed trades = insufficient data.** "
    s += "Averages, win rates, medians, P&L and flag-vs-random differences **exclude trades with a return over +900%** (net, gross, or official fill), treated as likely price glitches (Mike approved 2026-11-15 10:20 PM Pacific). Raw ledger rows are not deleted or edited. Those trades are listed under **Excluded as likely price glitch (>+900%)**.\n"
    s += "Active rules: " + "; ".join(f"`{r['name']}` ({r['desc']})" for r in active_rules(cfg)) + "\n\n"
    s += "Inactive (historical rows kept in the ledger/CSV, not reported): " + (", ".join(f"`{r['name']}`" for r in cfg["rules"] if not r.get("active", True)) or "none") + f". Rules added in v1.2 (T30m, T1h, X2) count as FORWARD only for coins entered after they were pre-registered ({max([r.get('added_at') or '' for r in cfg['rules']])}); earlier coins are shown as replays under BACKFILL.\n\n"
    keys = {(r["name"], spec_hash(r)): r for r in active_rules(cfg)}
    if not ent: return s + "No entries yet.\n"
    cohort_of = lambda e: set(e["cohorts"]) | ({"random_nonsignal"} if "random" in e["cohorts"] and "signal_up60" not in e["cohorts"] else set()) | ({"signal_up60_organic"} if "signal_up60" in e["cohorts"] and e.get("organic_pass") else set())
    ordering = ["flag", "signal_up60", "signal_up60_organic", "control_matched", "random", "random_nonsignal"]
    srcs = [("forward", "FORWARD (entered after exitsim went live)"), ("backfill_system", "BACKFILL - system coins replayed from our stored prices (entered before exitsim existed)"), ("backfill_study", "BACKFILL - research-study candle paths (15m closes, no liquidity data, selection-biased)")]
    st_counts = {}
    for p, e in ent.items(): st_counts[e["source"]] = st_counts.get(e["source"], 0) + 1
    done24 = {p for p, m in metrics.items() if m.get('path_complete')}
    s += "**Coins entered:** " + ", ".join(f"{k}: {v} ({sum(1 for p, e in ent.items() if e['source'] == k and p in done24)} with full 24h path)" for k, v in st_counts.items()) + "\n\n"
    cur_src = [None]
    def rule_rows(pools, label_n=True):
        rows = []
        for (name, h), spec in keys.items():
            rs = [r for r in results if (r["rule"], r["spec_hash"]) == (name, h) and r["pool"] in pools and r["status"] == "closed" and r["_src"] == cur_src[0]]
            na = sum(1 for r in results if (r["rule"], r["spec_hash"]) == (name, h) and r["pool"] in pools and r["status"] in ("no_data", "not_applicable") and r["_src"] == cur_src[0])
            return_rows = _stats(rs, cfg)
            rows.append((name, rs, return_rows, na))
        return rows
    def fmt(rr):
        name, rs, x, na = rr
        if not x: return [name, 0, "-", "-", "-", "-", "-", "-", "-", f"{na} excluded (no data/n.a.)" if na else "waiting"]
        flag = "**insufficient data**" if x["n"] < cfg["min_closed_for_result"] else ""
        bits = []
        if flag: bits.append(flag)
        if na: bits.append(f"{na} excl.")
        ng = x.get("n_glitch") or 0
        if ng: bits.append(f"{ng} glitch >+900%")
        note = " ".join(f"({b})" if not b.startswith("**") else b for b in bits) if bits else ""
        lg = x.get("avg_lg"); lg_s = "-" if lg is None else f"{lg*100:+.1f}%"
        return [name, x["n"], f"{x['win']*100:.0f}%", f"{x['avg']*100:+.1f}%", f"{x['med']*100:+.1f}%", f"{x['worst']*100:+.0f}%", f"${x['pnl']:+,.0f}", f"{x['avg_stress']*100:+.1f}%", lg_s, note.strip()]
    hdr = ["Rule", "n closed", "Win rate", "Avg net", "Median net", "Worst", "$100/trade total", f"Avg @{cfg['stress_haircut_each_way']*100:.0f}% haircut", "Avg if dead pools priced at last good price (optimistic bound)", "Note"]
    for src, title in srcs:
        cur_src[0] = src
        pools_src = {r["pool"] for r in results if r["_src"] == src} | {p for p, e in ent.items() if e["source"] == src}
        if not pools_src: continue
        s += f"### {title}\n"
        for co in ordering:
            pools = {p for p in pools_src if co in cohort_of(ent[p])}
            if not pools: continue
            if not (pools & done24): s += f"**Cohort `{co}`** - {len(pools)} coins entered, none with a complete 24h path yet (full-window table starts once the first ones finish)\n\n"; continue
            s += f"**Cohort `{co}`** - {len(pools)} coins entered, {len(pools & done24)} with a complete 24h path (table uses only those, so every rule is judged on the same coins)\n\n" + _mdtable([fmt(rr) for rr in rule_rows(pools & done24)], hdr) + "\n"
        # signal vs random compact
        cmp_rows = []
        sets = {c: {p for p in pools_src if c in cohort_of(ent[p]) and p in done24} for c in ("flag", "signal_up60", "random", "random_nonsignal")}
        for (name, h), spec in keys.items():
            row = [name]
            for c in ("flag", "signal_up60", "random", "random_nonsignal"):
                rs = [r for r in results if (r["rule"], r["spec_hash"]) == (name, h) and r["pool"] in sets[c] and r["status"] == "closed" and r["_src"] == src]
                x = _stats(rs, cfg); row.append("-" if not x else f"{x['avg']*100:+.1f}% [lg {x['avg_lg']*100:+.1f}%] (n={x['n']}{'*' if x['n'] < cfg['min_closed_for_result'] else ''})")
            sg = _stats([r for r in results if (r["rule"], r["spec_hash"]) == (name, h) and r["pool"] in sets["signal_up60"] and r["status"] == "closed" and r["_src"] == src], cfg)
            rd = _stats([r for r in results if (r["rule"], r["spec_hash"]) == (name, h) and r["pool"] in sets["random"] and r["status"] == "closed" and r["_src"] == src], cfg)
            row.append("-" if not (sg and rd) else f"{(sg['avg'] - rd['avg'])*100:+.1f} pts")
            cmp_rows.append(row)
        s += "**Signal vs random** (complete-24h coins; avg net return per trade; `*` = n below the insufficient-data line)\n\n" + _mdtable(cmp_rows, ["Rule", "flag", "signal_up60", "random", "random_nonsignal", "signal_up60 minus random"]) + "\n"
        # early read: time-stop rules are unbiased on every coin old enough (no survivorship in WHEN they close)
        er = []
        for (name, h), spec in keys.items():
            if spec["kind"] != "time" or spec["hours"] >= cfg["horizon_h"]: continue
            row = [name]
            for c in ("flag", "signal_up60", "random", "random_nonsignal"):
                pp = {p for p in pools_src if c in cohort_of(ent[p])}
                x = _stats([r for r in results if (r["rule"], r["spec_hash"]) == (name, h) and r["pool"] in pp and r["status"] == "closed" and r["_src"] == src], cfg)
                row.append("-" if not x else f"{x['avg']*100:+.1f}% [lg {x['avg_lg']*100:+.1f}%] / win {x['win']*100:.0f}% (n={x['n']}{'*' if x['n'] < cfg['min_closed_for_result'] else ''})")
            er.append(row)
        if er: s += "**Early read - time stops on every coin old enough** (not limited to complete-24h coins; stop/trail rules are left out here because they only close on losers early and would look biased)\n\n" + _mdtable(er, ["Rule", "flag", "signal_up60", "random", "random_nonsignal"]) + "\n"
    # day vs night
    s += "### Day vs night (entry hour PT; night = 18:00-06:00), signal_up60 + flag coins, system sources only (time stops on all coins old enough; other rules on complete-24h coins only)\n"
    rows = []
    for (name, h), spec in keys.items():
        row = [name]
        for dn in ("day", "night"):
            pools = {p for p, e in ent.items() if e["source"] != "backfill_study" and e["day_night"] == dn and ({"flag", "signal_up60"} & set(e["cohorts"]))}
            if not (spec["kind"] == "time" and spec["hours"] < cfg["horizon_h"]): pools &= done24      # stop/trail/hold rules only on complete-24h coins (no early-close bias)
            x = _stats([r for r in results if (r["rule"], r["spec_hash"]) == (name, h) and r["pool"] in pools and r["status"] == "closed" and r["_src"] != "backfill_study"], cfg)
            row.append("-" if not x else f"{x['avg']*100:+.1f}% (n={x['n']}{'*' if x['n'] < cfg['min_closed_for_result'] else ''})")
        rows.append(row)
    s += _mdtable(rows, ["Rule", "day", "night"]) + "\n"
    ms = [m for m in metrics.values() if m.get("n_points") and m.get("path_complete")]
    if ms:
        s += f"### Per-coin path facts (coins with full 24h path: {len(ms)}; all sources)\n"
        def med(k): 
            v = [m[k] for m in ms if m.get(k) is not None]; return median(v) if v else None
        s += f"- median peak {med('peak_x')}x of entry; median time-to-peak {med('time_to_peak_min')} min; reached 2x: {sum(1 for m in ms if m.get('time_to_2x_min') is not None)}/{len(ms)} (median time-to-2x {med('time_to_2x_min')} min); median max drawdown before peak {(med('max_drawdown_before_peak') or 0)*100:.1f}%; pairs vanished/dead: {sum(1 for m in ms if m.get('first_dead_or_gone_min') is not None)}/{len(ms)}.\n"
    s += "\n" + peak_timing_md(cfg)
    s += "\n" + glitch_exclusion_md(results, ent, active_names={r["name"] for r in active_rules(cfg)})
    s += "\n**Honest limits:** prices are 5-15 min polls (intra-poll wicks and exact stop fills are not seen; real fills in thin pools can be much worse than the 3% haircut, especially when exiting a dump); entry assumes instant action at the S60 price; liquidity-drop rule uses the same thresholds as the dump-risk watcher but replayed on stored polls; flags/signals overlap (a coin can be in several cohorts) and coins within an evening are correlated; backfill rows are replays of the same sample that produced the signal idea (not out-of-sample). Only FORWARD rows count as evidence. Averages in this section leave out trades over +900% as noted above; those raw rows remain in the ledger.\n"
    return s

# ----------------------------------------------------------------------------- time-to-peak distribution (v1.2: tests the unverified "pumps peak early" claim)
PEAK_WINDOWS_H = [1, 2, 6, 12, 24]
def _pct(xs, q):
    xs = sorted(xs); return xs[min(len(xs) - 1, int(q * len(xs)))] if xs else None
def peak_timing_rows(cfg=None, coins=None):
    """For every coin whose observed path covers a window W (last observation >= t0+W), find the peak value (dead/vanished pool = 0) inside (t0, t0+W] and WHEN it happened.
    'rose' = the peak was above the entry price at some poll; coins that never rose above entry are counted separately (their peak is 'at entry').
    Rows are computed per source x cohort x window; windows are nested, so a coin that peaks at hour 5 counts as 'peaked late' in the 2h window only as 'peak at/near the end'."""
    cfg = cfg or xcfg(); coins = coins if coins is not None else load_raw(); out = []
    per = {}   # (src, cohort, W) -> list of dict(rose, t_peak_min, t2x_min)
    for pool, c in coins.items():
        e = c["entry"]; t0 = e["t0_unix"]; entry = e["entry_price_gross"]; obs = c["obs"]
        if not obs or not entry: continue
        co = set(e["cohorts"]) | ({"random_nonsignal"} if "random" in e["cohorts"] and "signal_up60" not in e["cohorts"] else set()); co.add("all")
        for W in PEAK_WINDOWS_H:
            end = t0 + W * 3600
            if obs[-1]["ts"] < end: continue
            pts = [(o["ts"], val(o, cfg)) for o in obs if t0 < o["ts"] <= end and (o["price"] is not None or o["pair"] == "GONE")]
            if not pts: continue
            pk_ts, pk = max(pts, key=lambda x: (x[1], -x[0]))        # earliest time of the max
            rose = pk > entry; t2 = next((ts for ts, v in pts if v >= 2 * entry), None)
            rec = {"rose": rose, "t_peak_min": (pk_ts - t0) / 60 if rose else None, "peak_x": pk / entry, "t2x_min": (t2 - t0) / 60 if t2 else None}
            for cname in co: per.setdefault((e["source"], cname, W), []).append(rec)
    for (src, cname, W), recs in sorted(per.items()):
        rose = [r for r in recs if r["rose"]]; tp = [r["t_peak_min"] for r in rose]; t2 = [r["t2x_min"] for r in recs if r["t2x_min"] is not None]
        fr = lambda m: (sum(1 for x in tp if x <= m) / len(tp)) if tp else None
        out.append({"source": src, "cohort": cname, "window_h": W, "n": len(recs), "n_rose": len(rose), "pct_rose": len(rose) / len(recs), "n_never_above_entry": len(recs) - len(rose),
                    "tp_p25": _pct(tp, .25), "tp_med": _pct(tp, .5), "tp_p75": _pct(tp, .75), "tp_p90": _pct(tp, .9), "pct_peak_le_30m": fr(30), "pct_peak_le_60m": fr(60), "pct_peak_le_120m": fr(120),
                    "pct_peak_in_last_half_of_window": (sum(1 for x in tp if x > W * 30) / len(tp)) if tp else None, "n_2x": len(t2), "pct_2x": len(t2) / len(recs), "t2x_med_min": _pct(t2, .5),
                    "median_peak_x": _pct([r["peak_x"] for r in recs], .5)})
    return out

def peak_timing_md(cfg=None):
    cfg = cfg or xcfg(); rows = peak_timing_rows(cfg)
    s = "### Do pumps peak early? Time-to-peak distribution (v1.2; this claim was UNVERIFIED when the shorter exits were requested)\n"
    s += "For each coin whose observed path covers the window, the peak (dead/vanished pool = 0) inside the window and when it happened. 'rose' = peak above the entry price; coins that never rose above entry are counted in the 'never above' column (their peak is the entry itself). All numbers are minutes after entry. Poll resolution 5-15 min; censored at the window end.\n\n"
    if not rows: return s + "No paths long enough yet.\n"
    f = lambda x, d=0: "-" if x is None else f"{x:.{d}f}"
    pc = lambda x: "-" if x is None else f"{x*100:.0f}%"
    hdr = ["Source", "Cohort", "Window", "n coins", "Never above entry", "Rose above entry", "Median min to peak (rose)", "p25/p75/p90", "Peak <=30m", "<=60m", "<=120m", "Peak in 2nd half of window", "Reached 2x", "Median min to 2x", "Median peak x"]
    body = []
    for r in rows:
        if r["cohort"] not in ("all", "flag", "signal_up60", "random", "random_nonsignal"): continue
        flag = "*" if r["n"] < cfg["min_closed_for_result"] else ""
        body.append([r["source"], r["cohort"], f"{r['window_h']}h", f"{r['n']}{flag}", f"{r['n_never_above_entry']} ({pc(1 - r['pct_rose'])})", r["n_rose"], f(r["tp_med"]), f"{f(r['tp_p25'])}/{f(r['tp_p75'])}/{f(r['tp_p90'])}",
                     pc(r["pct_peak_le_30m"]), pc(r["pct_peak_le_60m"]), pc(r["pct_peak_le_120m"]), pc(r["pct_peak_in_last_half_of_window"]), f"{r['n_2x']} ({pc(r['pct_2x'])})", f(r["t2x_med_min"]), f(r["median_peak_x"], 2)])
    s += _mdtable(body, hdr) + f"\n`*` = fewer than {cfg['min_closed_for_result']} coins (insufficient data). Source `backfill_study` = research-study candles (selection-biased, 15-min grid); `backfill_system`/`forward` = our own 5-15 min polls.\n\n"
    # plain verdict on the best-covered long window
    cands = [r for r in rows if r["window_h"] == 24 and r["cohort"] == "all" and r["n"] >= 30]
    if cands:
        r = max(cands, key=lambda r: r["n"])
        s += (f"**Verdict from the largest 24h sample ({r['source']}, n={r['n']}):** {pc(1 - r['pct_rose'])} of coins never traded above their entry price after entry; among the {r['n_rose']} that did, the median peak came {f(r['tp_med'])} min after entry, "
              f"{pc(r['pct_peak_le_60m'])} peaked within 1h, {pc(r['pct_peak_le_120m'])} within 2h and {pc(r['pct_peak_in_last_half_of_window'])} in the 2nd half of the 24h window. "
              f"(A flat 24h spread would put about 4% of peaks in the first hour and 8% in the first two.)\n\n")
    else:
        s += "**Verdict:** no source has 30+ coins with a complete 24h path yet; the shorter windows above are the only read (system coins reach a full 24h path from about 5 PM PT Nov 10).\n\n"
    return s

def _mdtable(rows, hdr):
    out = "| " + " | ".join(hdr) + " |\n|" + "---|" * len(hdr) + "\n"
    for r in rows: out += "| " + " | ".join(str(x) for x in r) + " |\n"
    return out

def write_scorecard(date=None):
    date = date or datetime.datetime.now(TZ).strftime("%Y-%m-%d"); s = f"# Exit-rule paper simulation scorecard - {date}\nGenerated {iso()} ({TZ_LABEL}). PRIVATE, PAPER-ONLY. Not advice.\n\n" + md_section(date)
    p = P.reports / f"exitsim_scorecard_{date}.md"; p.write_text(s); return s, p

def status_line():
    d = edb(); c = lambda q: d.execute(q).fetchone()[0]
    ok1 = RAW().verify(); ok2 = RES().verify()
    return {"coins": {r[0]: r[1] for r in d.execute("SELECT status, COUNT(*) FROM exitsim_coin GROUP BY status")}, "raw_ledger": [ok1[0], ok1[1]], "results_ledger": [ok2[0], ok2[1]], "last_run": meta_get("exitsim_last_run"), "start_ts": meta_get("exitsim_start_ts")}

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("cmd", choices=["tick", "tick_now", "rerun", "backfill_study", "export", "scorecard", "status", "rebuild_state"]); ap.add_argument("--rules-file"); a = ap.parse_args()
    if a.cmd == "tick": print("new entries:", tick(score=True))
    elif a.cmd == "tick_now": print("new entries:", tick(force=True, budget_s=120))
    elif a.cmd == "rerun": print("new result rows:", rerun(a.rules_file))
    elif a.cmd == "backfill_study": print("study entries, skipped:", backfill_study())
    elif a.cmd == "export": print("exported coins, results:", export_csv())
    elif a.cmd == "scorecard": s, p = write_scorecard(); print(s); print("wrote", p)
    elif a.cmd == "status": print(json.dumps(status_line(), indent=1))
    elif a.cmd == "rebuild_state": rebuild_state(); print("ok")
