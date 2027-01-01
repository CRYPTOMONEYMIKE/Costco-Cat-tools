#!/usr/bin/env python3
"""PAPER-ONLY default exit rule exit-v1 (tp30_s30) and shadow rule exit-v1b (50% at +20%, rest at +30%, -30% stop).

Applied to every prepump_watch flag and its matched random controls. Outcomes (hit_tp30 /
stopped_-30 / dead / open, plus v1b labels) are appended at 1h / 6h / 24h / 7d checkpoints.
Pool age at flag time is logged and bucketed. A pre-registered "fresh only" cutoff (80 min)
is tested only on entries with t0 after 2026-11-10T20:05:00-07:00.

Nothing posts, nothing trades. Frozen prepump-v1 / rugwarn-v1 / rugfilter-v1 /
callercluster-v1 / v13 thresholds and exitsim-v1.2 rule specs are not modified.

Commands: tick | tick_now | report | export | status | exploratory | pnl
"""
import sys, csv, argparse, fcntl, hashlib
from common import *
import outcomes

LED = lambda: Ledger("exit_v1")
CFG_PATH = CODE / "exit_v1_config.json"

def ecfg():
    return json.loads(CFG_PATH.read_text())

def cfg_hash():
    return hashlib.sha256(CFG_PATH.read_bytes()).hexdigest()

def registered_ts(cfg=None):
    return parse_iso((cfg or ecfg())["registered_at"])

def source_for(t0, cfg=None):
    reg = registered_ts(cfg)
    return "forward" if (reg is not None and t0 > reg) else "backfill_system"

def horizon_label(h, cfg=None):
    cfg = cfg or ecfg()
    return cfg["horizon_labels"][str(int(h) if float(h) == int(h) else h)]

def age_at_flag_min(t0, created_ts):
    if t0 is None or created_ts is None: return None
    return round((t0 - created_ts) / 60.0, 2)

def age_bucket(age, cfg=None):
    if age is None: return "unknown"
    edges = (cfg or ecfg()).get("age_buckets_min") or [5, 15, 60]
    labels = (cfg or ecfg()).get("age_bucket_labels") or ["<5", "5-15", "15-60", "60+"]
    for e, lab in zip(edges, labels):
        if age < e: return lab
    return labels[-1]

def is_fresh(age, cfg=None):
    cut = (cfg or ecfg())["fresh_only_hypothesis"]["cutoff_age_min"]
    return None if age is None else bool(age <= cut)

def is_dead_obs(o, dead_liq=1000):
    pair = o.get("pair") or ""
    if pair == "GONE": return True
    if o.get("liq") is not None and pair != "gt" and o["liq"] < dead_liq: return True
    return False

def net_ret(legs, entry, h=0.0):
    """Return on stake with entry at entry*(1+h) and each leg sold at px*(1-h). Dead legs have px=0."""
    if not entry or entry <= 0 or not legs: return None
    sold = sum(l["frac"] * l["px"] * (1 - h) for l in legs)
    return sold / (entry * (1 + h)) - 1

# ----------------------------------------------------------------------------- pure simulation
def event_v1(o, entry, cfg=None):
    """First event at this poll for exit-v1. Conservative order: dead, then stop, then take-profit."""
    cfg = cfg or ecfg(); rule = cfg["default_rule"]; dead = cfg["dead_liq_usd"]
    if is_dead_obs(o, dead): return "dead", 0.0
    px = o.get("price")
    if px is None or px <= 0: return None
    if px <= entry * (1 - rule["stop"]): return "stopped_-30", px
    if px >= entry * (1 + rule["tp"]): return "hit_tp30", px
    return None

def _horizon_ready(t0, horizon_h, as_of, cfg, hist):
    end = t0 + horizon_h * 3600
    slack = max(cfg["wait_after_horizon_s"], horizon_h * 3600 * cfg.get("coverage_slack_frac", 0.1))
    if as_of < end + cfg["wait_after_horizon_s"]:
        # still allow a determined close before the horizon ends (caller checks)
        return end, slack, False
    return end, slack, True

def _mark_obs(hist, t0, end, slack):
    """Best observation to mark an still-open position at the horizon."""
    near = [o for o in hist if end <= o["ts"] <= end + slack and (o.get("price") or (o.get("pair") == "GONE"))]
    if near: return near[0]
    inside = [o for o in hist if t0 < o["ts"] <= end and (o.get("price") is not None or o.get("pair") == "GONE")]
    if inside and inside[-1]["ts"] >= end - slack: return inside[-1]
    return None

def sim_v1(entry, t0, hist, horizon_h, as_of, cfg=None):
    """Pure. Returns a result dict, or None if the checkpoint is not yet scorable."""
    cfg = cfg or ecfg()
    if not entry or entry <= 0: return None
    end, slack, window_due = _horizon_ready(t0, horizon_h, as_of, cfg, hist)
    obs = [o for o in hist if t0 < o["ts"] <= end]
    for o in obs:
        ev = event_v1(o, entry, cfg)
        if ev:
            kind, px = ev
            legs = [{"frac": 1.0, "ts": o["ts"], "px": px, "reason": kind}]
            return _pack("closed", kind, legs, t0, entry, cfg, time_to=round((o["ts"] - t0) / 60.0, 2))
    if not window_due: return None
    mark = _mark_obs(hist, t0, end, slack)
    if mark is None: return None
    ev = event_v1(mark, entry, cfg)
    if ev and ev[0] == "dead":
        legs = [{"frac": 1.0, "ts": mark["ts"], "px": 0.0, "reason": "dead"}]
        return _pack("closed", "dead", legs, t0, entry, cfg, time_to=round((mark["ts"] - t0) / 60.0, 2))
    px = mark.get("price")
    if px is None or px <= 0: return None
    legs = [{"frac": 1.0, "ts": mark["ts"], "px": px, "reason": "open"}]
    return _pack("open", "open", legs, t0, entry, cfg, time_to=None)

def sim_v1b(entry, t0, hist, horizon_h, as_of, cfg=None):
    """Pure shadow rule: 50% at +20%, rest at +30%, -30% stop. Same dead / stop-first conventions."""
    cfg = cfg or ecfg(); rule = cfg["shadow_rule"]; dead = cfg["dead_liq_usd"]
    if not entry or entry <= 0: return None
    end, slack, window_due = _horizon_ready(t0, horizon_h, as_of, cfg, hist)
    obs = [o for o in hist if t0 < o["ts"] <= end]
    rem, legs, sold1 = 1.0, [], False

    def close(kind, o, px):
        L = legs + [{"frac": rem, "ts": o["ts"], "px": px, "reason": kind.split("then_")[-1] if sold1 and kind != "hit_tp20_and_tp30" else kind}]
        # keep reason on the last leg readable; outcome is `kind`
        L[-1]["reason"] = {"dead": "dead", "stopped_-30": "stopped_-30", "hit_tp20_then_dead": "dead",
                           "hit_tp20_then_stopped_-30": "stopped_-30", "hit_tp20_and_tp30": "hit_tp30"}.get(kind, kind)
        return _pack("closed", kind, L, t0, entry, cfg, time_to=round((o["ts"] - t0) / 60.0, 2))

    for o in obs:
        if is_dead_obs(o, dead):
            return close("hit_tp20_then_dead" if sold1 else "dead", o, 0.0)
        px = o.get("price")
        if px is None or px <= 0: continue
        if px <= entry * (1 - rule["stop"]):
            return close("hit_tp20_then_stopped_-30" if sold1 else "stopped_-30", o, px)
        if not sold1 and px >= entry * (1 + rule["tp1"]):
            frac = rule["sell_frac_at_tp1"]; legs.append({"frac": frac, "ts": o["ts"], "px": px, "reason": "hit_tp20"})
            rem = round(1 - frac, 6); sold1 = True
            if px >= entry * (1 + rule["tp2"]):
                legs.append({"frac": rem, "ts": o["ts"], "px": px, "reason": "hit_tp30"})
                rem = 0.0
                return _pack("closed", "hit_tp20_and_tp30", legs, t0, entry, cfg, time_to=round((o["ts"] - t0) / 60.0, 2))
            continue
        if sold1 and px >= entry * (1 + rule["tp2"]):
            legs.append({"frac": rem, "ts": o["ts"], "px": px, "reason": "hit_tp30"}); rem = 0.0
            return _pack("closed", "hit_tp20_and_tp30", legs, t0, entry, cfg, time_to=round((o["ts"] - t0) / 60.0, 2))
    if rem <= 1e-12:
        return _pack("closed", "hit_tp20_and_tp30", legs, t0, entry, cfg, time_to=round((legs[-1]["ts"] - t0) / 60.0, 2))
    if not window_due: return None
    mark = _mark_obs(hist, t0, end, slack)
    if mark is None: return None
    if is_dead_obs(mark, dead):
        return close("hit_tp20_then_dead" if sold1 else "dead", mark, 0.0)
    px = mark.get("price")
    if px is None or px <= 0: return None
    ev = event_v1(mark, entry, cfg)  # stop/tp at the mark bar (v1 levels); v1b stop already checked in loop for ts<=end
    if ev and ev[0] == "stopped_-30" and mark["ts"] <= end:
        return close("hit_tp20_then_stopped_-30" if sold1 else "stopped_-30", mark, ev[1])
    legs = legs + [{"frac": rem, "ts": mark["ts"], "px": px, "reason": "open"}]
    kind = "hit_tp20_open" if sold1 else "open"
    return _pack("open", kind, legs, t0, entry, cfg, time_to=round((legs[0]["ts"] - t0) / 60.0, 2) if sold1 else None)

def _pack(status, outcome, legs, t0, entry, cfg, time_to):
    h0, hs = cfg["haircut_each_way"], cfg["stress_haircut_each_way"]
    out = {"status": status, "outcome": outcome, "legs": [{**l, "ts_iso": iso(l["ts"]), "x_vs_entry": None if entry <= 0 else round(l["px"] / entry, 4)} for l in legs],
           "time_to_outcome_min": time_to, "gross_ret": net_ret(legs, entry, 0.0),
           "net_ret": net_ret(legs, entry, h0), "net_ret_stress": net_ret(legs, entry, hs),
           "haircut_each_way": h0, "stress_haircut_each_way": hs}
    for k in ("gross_ret", "net_ret", "net_ret_stress"):
        if out[k] is not None: out[k] = round(out[k], 6)
    return out

# ----------------------------------------------------------------------------- data
def load_hist(mint, t0, t1):
    """Poller prices (including GONE / null-price dead rows) plus stage snapshots to fill gaps."""
    rows = db().execute("SELECT ts, price, liq, pair FROM prices WHERE mint=? AND ts>=? AND ts<=? ORDER BY ts", (mint, t0, t1)).fetchall()
    pts = [{"ts": r["ts"], "price": r["price"], "liq": r["liq"], "pair": r["pair"] or ""} for r in rows]
    have = {p["ts"] for p in pts}
    try:
        srows = db().execute("""SELECT s.ts, COALESCE(s.dx_price, s.price) p, COALESCE(s.dx_liq, s.liq) l FROM snapshots s JOIN pools o ON o.pool=s.pool
            WHERE o.mint=? AND s.ts>=? AND s.ts<=? AND s.missed=0""", (mint, t0, t1)).fetchall()
        for r in srows:
            if r["ts"] not in have and r["p"] is not None:
                pts.append({"ts": r["ts"], "price": r["p"], "liq": r["l"], "pair": "snap"}); have.add(r["ts"])
    except Exception:
        pass
    return sorted(pts, key=lambda o: o["ts"])

def _created_ts(d):
    f = d.get("features") or {}
    return parse_iso(f.get("created_at")) or f.get("created_ts")

def _entry_payload(typ, r, cfg):
    d = r["data"]; t0 = d.get("t0_unix"); created = _created_ts(d)
    age = age_at_flag_min(t0, created)
    snap_age = (d.get("features") or {}).get("snap_age_min")
    ev_delay = None if age is None else round(age - 60.0, 2)
    return {"of": typ, "ref": r["id"], "pool": d.get("pool") or (None if typ == "flag" else d.get("pool")) or (r["id"] if typ == "flag" else d.get("pool")),
            "mint": d["mint"], "for_flag": d.get("for_flag") if typ == "control" else None,
            "t0": d.get("t0"), "t0_unix": t0, "entry_price_paper": d.get("entry_price_paper"),
            "created_at": (d.get("features") or {}).get("created_at"), "created_ts": created,
            "age_at_flag_min": age, "snap_age_min": snap_age, "eval_delay_min": ev_delay,
            "age_bucket": age_bucket(age, cfg), "fresh_only_h1": is_fresh(age, cfg),
            "fresh_cutoff_min": cfg["fresh_only_hypothesis"]["cutoff_age_min"],
            "source": source_for(t0, cfg), "rule_default": "exit-v1", "rule_shadow": "exit-v1b",
            "name": (d.get("features") or {}).get("name"), "paper_only": True,
            "note": "Hidden paper exit. Not published, not advice."}

def ensure_config_snapshot(cfg=None):
    cfg = cfg or ecfg(); led = LED()
    if led.has("config_snapshot", cfg["version"]): return None
    return led.append("config_snapshot", cfg["version"], {"config": cfg, "sha256": cfg_hash(),
                       "registered_at": cfg["registered_at"], "hypothesis": cfg["fresh_only_hypothesis"],
                       "note": "Immutable copy of exit_v1_config.json at first run. Append-only; later config changes need a new version."})

def ingest_entries(cfg=None):
    """Append one entry row per prepump_watch flag and matched control not yet in this ledger. Extends the 7d watch."""
    cfg = cfg or ecfg(); led = LED(); n = 0
    try:
        from collector import watch_add
    except Exception:
        watch_add = None
    pw = Ledger("prepump_watch")
    for typ in ("flag", "control"):
        for r in pw.rows(typ):
            eid = f"{typ}|{r['id']}"
            if led.has("entry", eid): continue
            if not r["data"].get("entry_price_paper") or not r["data"].get("t0_unix"): continue
            payload = _entry_payload(typ, r, cfg)
            led.append("entry", eid, payload, ts=payload["t0_unix"])
            if watch_add and payload.get("mint"):
                try:
                    watch_add(payload["mint"], "exit_v1", "A" if typ == "flag" else "B",
                              payload.get("entry_price_paper"), payload.get("name"), payload.get("pool"),
                              payload.get("created_ts"), note="exit-v1 7d paper track", track_h=cfg["track_hours"],
                              ts=payload["t0_unix"])
                except Exception:
                    pass
            n += 1
    return n

def score_outcomes(cfg=None, as_of=None):
    cfg = cfg or ecfg(); led = LED(); n = 0; as_of = as_of or now()
    sims = (("exit-v1", sim_v1), ("exit-v1b", sim_v1b))
    # max horizon padding for path load
    max_h = max(cfg["horizons_h"]); slack = max(cfg["wait_after_horizon_s"], max_h * 3600 * cfg.get("coverage_slack_frac", 0.1))
    for e in led.rows("entry"):
        d = e["data"]; t0 = d["t0_unix"]; entry = d["entry_price_paper"]; mint = d["mint"]
        import retired_variants as RV
        need = False
        for rule, _fn in sims:
            if RV.is_retired(rule, t0):
                continue
            for h in cfg["horizons_h"]:
                if not led.has("outcome", f"{e['id']}|{rule}|{horizon_label(h, cfg)}"):
                    need = True
        if not need: continue
        hist = load_hist(mint, t0, t0 + max_h * 3600 + slack + 3600)
        import retired_variants as RV
        for rule, fn in sims:
            if RV.is_retired(rule, t0):
                continue
            last_closed = None
            for h in cfg["horizons_h"]:
                oid = f"{e['id']}|{rule}|{horizon_label(h, cfg)}"
                if led.has("outcome", oid):
                    # if already closed at an earlier horizon, we may still need later rows
                    continue
                # once fully closed, later horizons copy the same realized exit
                if last_closed and last_closed["status"] == "closed":
                    res = dict(last_closed)
                else:
                    res = fn(entry, t0, hist, h, as_of, cfg)
                    if res is None: continue
                    if res["status"] == "closed": last_closed = res
                    elif not (as_of >= t0 + h * 3600 + cfg["wait_after_horizon_s"]):
                        continue
                row = dict(res)
                row.update({"of": d["of"], "ref": e["id"], "mint": mint, "pool": d.get("pool"), "t0": d["t0"],
                            "t0_unix": t0, "entry_price_paper": entry, "horizon_h": h, "horizon": horizon_label(h, cfg),
                            "rule": rule, "source": d["source"], "age_at_flag_min": d.get("age_at_flag_min"),
                            "age_bucket": d.get("age_bucket"), "eval_delay_min": d.get("eval_delay_min"),
                            "fresh_only_h1": d.get("fresh_only_h1"), "paper_only": True})
                led.append("outcome", oid, row); n += 1
    return n

def tick(score=True, force=False, budget_s=90):
    if not score and not force: return None
    if not force and now() - float(meta_get("exit_v1_last_run", 0)) < 240: return None
    P.data.mkdir(parents=True, exist_ok=True)
    lk = open(P.data / ".exit_v1.lock", "a")
    try: fcntl.flock(lk, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError: return None
    try:
        cfg = ecfg(); ensure_config_snapshot(cfg)
        res = {"entries_new": ingest_entries(cfg), "outcomes_new": 0}
        if score: res["outcomes_new"] = score_outcomes(cfg)
        meta_set("exit_v1_last_run", now()); meta_set("exit_v1_last_result", json.dumps(res))
        return res
    finally:
        fcntl.flock(lk, fcntl.LOCK_UN); lk.close()

# ----------------------------------------------------------------------------- profit metrics
def _mean(xs):
    xs = [x for x in xs if x is not None]
    return None if not xs else sum(xs) / len(xs)

def profit_stats(rets, stake=100):
    """EV / win rate / avg win / avg loss for a list of per-trade returns. Empty -> n=0."""
    xs = [x for x in rets if x is not None]; n = len(xs)
    if not n:
        return {"n": 0, "ev": None, "win_rate": None, "n_wins": 0, "n_losses": 0, "avg_win": None, "avg_loss": None,
                "median": None, "cum_pnl": None, "stake": stake, "expectancy_check": None}
    wins = [x for x in xs if x > 0]; losses = [x for x in xs if x <= 0]
    ev = _mean(xs); aw, al = _mean(wins), _mean(losses)
    wr = len(wins) / n
    chk = None if aw is None and al is None else (wr * (aw or 0) + (1 - wr) * (al or 0))
    return {"n": n, "ev": ev, "win_rate": wr, "n_wins": len(wins), "n_losses": len(losses),
            "avg_win": aw, "avg_loss": al, "median": median(xs), "cum_pnl": n * ev * stake if ev is not None else None,
            "stake": stake, "expectancy_check": chk, "p10": (sorted(xs)[max(0, int(0.1 * n) - (0 if n < 10 else 1))] if n else None)}

def verdict(stats, cfg=None):
    """Plain-language profitability call. Requires EV after costs > 0 and a large enough sample."""
    cfg = cfg or ecfg(); n = stats.get("n") or 0; ev = stats.get("ev")
    if n == 0 or ev is None: return "insufficient_data", "No scored paper trades yet, so there is no profitability read."
    bar = cfg["min_closed_for_result"]; soft = cfg["min_closed_directional"]
    size = "insufficient data (n<%d) — directional only, not a result" % soft if n < soft else (
        "preliminary (n<%d) — directional only" % bar if n < bar else "sample large enough to read (n>=%d)" % bar)
    if ev > 0:
        return "profitable_so_far", ("Yes, on this paper sample the expected value after the 3%% each-way cost assumption is positive (%s per trade, n=%d). %s. This is paper only, not a recommendation."
                                    % (_pct(ev), n, size.capitalize()))
    if ev == 0:
        return "flat", ("Flat: expected value after costs is about zero (%s per trade, n=%d). %s. Not profitable."
                        % (_pct(ev), n, size.capitalize()))
    return "not_profitable", ("No. Nothing is profitable yet. Expected value after the 3%% each-way cost assumption is %s per trade (n=%d). %s. Cutting a loss versus holding is not the same as making money."
                             % (_pct(ev), n, size.capitalize()))

def _pct(x, d=1):
    return "n/a" if x is None else f"{x * 100:.{d}f}%"

def _usd(x, d=2):
    return "n/a" if x is None else f"${x:,.{d}f}"

def outcome_rows(rule="exit-v1", typ=None, horizon_h=None, source=None, fresh=None):
    out = []
    for r in LED().rows("outcome"):
        d = r["data"]
        if rule and d.get("rule") != rule: continue
        if typ and d.get("of") != typ: continue
        if horizon_h is not None and d.get("horizon_h") != horizon_h: continue
        if source and d.get("source") != source: continue
        if fresh is True and not d.get("fresh_only_h1"): continue
        if fresh is False and d.get("fresh_only_h1") is not False: continue
        out.append(d)
    return out

def entries():
    return list(LED().rows("entry"))

def _rets(rows, field="net_ret"):
    return [r.get(field) for r in rows if r.get(field) is not None]

def pnl_curve(rows, stake=100, field="net_ret"):
    """Cumulative paper P&L, trades ordered by t0 then exit time. Returns list of {i,t0,ts,ret,cum,of,ref}."""
    items = sorted((r for r in rows if r.get(field) is not None),
                   key=lambda r: (r.get("t0_unix") or 0, (r.get("legs") or [{}])[-1].get("ts") or 0, r.get("ref") or ""))
    curve, cum = [], 0.0
    for i, r in enumerate(items, 1):
        ret = r[field]; cum += stake * ret
        last = (r.get("legs") or [{}])[-1]
        curve.append({"i": i, "t0_unix": r.get("t0_unix"), "t0": r.get("t0"), "exit_ts": last.get("ts"),
                      "exit_iso": last.get("ts_iso"), "ret": ret, "cum": round(cum, 2), "of": r.get("of"),
                      "ref": r.get("ref"), "mint": r.get("mint"), "outcome": r.get("outcome"),
                      "source": r.get("source"), "age_bucket": r.get("age_bucket")})
    return curve

def write_pnl_outputs(flag_curve, ctrl_curve, path_csv, path_svg, path_png, title, stake=100):
    """Append-safe: overwrite the dated export (regenerated reports are fine); also append a snapshot jsonl."""
    with open(path_csv, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["series", "i", "t0", "t0_unix", "exit_iso", "ret", "cum", "of", "ref", "mint", "outcome", "source", "age_bucket"])
        w.writeheader()
        for series, curve in (("flag", flag_curve), ("control", ctrl_curve)):
            for row in curve:
                w.writerow({"series": series, **{k: row.get(k) for k in w.fieldnames if k != "series"}})
    _svg_curve(flag_curve, ctrl_curve, path_svg, title, stake)
    try: _png_curve(flag_curve, ctrl_curve, path_png, title, stake)
    except Exception as e:
        path_png.write_text(f"png failed: {e}\n") if False else None
    return path_csv, path_svg, path_png

def _svg_curve(flag_curve, ctrl_curve, path, title, stake):
    W, H, pad = 900, 420, 60
    pts = [p["cum"] for p in flag_curve + ctrl_curve] or [0]
    ymin, ymax = min(min(pts), 0), max(max(pts), 0)
    if ymin == ymax: ymax = ymin + 1
    span = ymax - ymin
    ymin -= span * 0.08; ymax += span * 0.08; span = ymax - ymin
    def xy(i, n, cum):
        x = pad + (0 if n <= 1 else (i - 1) / (n - 1) * (W - 2 * pad))
        y = H - pad - (cum - ymin) / span * (H - 2 * pad)
        return x, y
    def poly(curve, color):
        if not curve: return ""
        n = len(curve); d = " ".join("%.1f,%.1f" % xy(p["i"], n, p["cum"]) for p in curve)
        return f'<polyline fill="none" stroke="{color}" stroke-width="2" points="{d}"/>'
    y0 = H - pad - (0 - ymin) / span * (H - 2 * pad)
    end_f = flag_curve[-1]["cum"] if flag_curve else 0
    end_c = ctrl_curve[-1]["cum"] if ctrl_curve else 0
    svg = f'''<?xml version="1.0" encoding="UTF-8"?>
<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">
<rect width="100%" height="100%" fill="#0f1419"/>
<text x="{W/2}" y="28" fill="#e7ecf3" text-anchor="middle" font-family="sans-serif" font-size="16">{_esc(title)}</text>
<text x="{W/2}" y="48" fill="#8b98a5" text-anchor="middle" font-family="sans-serif" font-size="11">Paper only. ${stake:.0f} notional per trade, no compounding. 3% each-way cost assumption. Not advice.</text>
<line x1="{pad}" y1="{y0:.1f}" x2="{W-pad}" y2="{y0:.1f}" stroke="#38444d" stroke-dasharray="4 4"/>
<line x1="{pad}" y1="{pad}" x2="{pad}" y2="{H-pad}" stroke="#38444d"/>
<line x1="{pad}" y1="{H-pad}" x2="{W-pad}" y2="{H-pad}" stroke="#38444d"/>
<text x="12" y="{pad+4}" fill="#8b98a5" font-family="sans-serif" font-size="10">{_usd(ymax,0)}</text>
<text x="12" y="{H-pad}" fill="#8b98a5" font-family="sans-serif" font-size="10">{_usd(ymin,0)}</text>
{poly(flag_curve, "#1d9bf0")}
{poly(ctrl_curve, "#f7a33a")}
<rect x="{W-280}" y="64" width="12" height="12" fill="#1d9bf0"/><text x="{W-262}" y="75" fill="#e7ecf3" font-family="sans-serif" font-size="12">Flags + exit  ({_usd(end_f,0)})</text>
<rect x="{W-280}" y="84" width="12" height="12" fill="#f7a33a"/><text x="{W-262}" y="95" fill="#e7ecf3" font-family="sans-serif" font-size="12">Random + exit ({_usd(end_c,0)})</text>
</svg>
'''
    path.write_text(svg)

def _esc(s):
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

def _png_curve(flag_curve, ctrl_curve, path, title, stake):
    from PIL import Image, ImageDraw, ImageFont
    W, H, pad = 1100, 520, 70
    img = Image.new("RGB", (W, H), "#0f1419"); dr = ImageDraw.Draw(img)
    try: font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 16); font_s = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 12)
    except Exception: font = ImageFont.load_default(); font_s = font
    pts = [p["cum"] for p in flag_curve + ctrl_curve] or [0]
    ymin, ymax = min(min(pts), 0), max(max(pts), 0)
    if ymin == ymax: ymax = ymin + 1
    span = ymax - ymin; ymin -= span * 0.08; ymax += span * 0.08; span = ymax - ymin
    def xy(i, n, cum):
        x = pad + (0 if n <= 1 else (i - 1) / (n - 1) * (W - 2 * pad))
        y = H - pad - (cum - ymin) / span * (H - 2 * pad)
        return x, y
    def draw_poly(curve, color):
        if len(curve) < 1: return
        n = len(curve); coords = [xy(p["i"], n, p["cum"]) for p in curve]
        if len(coords) == 1: dr.ellipse((coords[0][0]-3, coords[0][1]-3, coords[0][0]+3, coords[0][1]+3), fill=color); return
        dr.line(coords, fill=color, width=3)
    y0 = H - pad - (0 - ymin) / span * (H - 2 * pad)
    dr.line([(pad, y0), (W-pad, y0)], fill="#38444d", width=1)
    dr.line([(pad, pad), (pad, H-pad)], fill="#38444d", width=1)
    dr.line([(pad, H-pad), (W-pad, H-pad)], fill="#38444d", width=1)
    dr.text((W/2 - 200, 12), title, fill="#e7ecf3", font=font)
    dr.text((60, 36), f"Paper only. ${stake:.0f} notional/trade, no compounding. 3% each-way costs. Not advice.", fill="#8b98a5", font=font_s)
    draw_poly(flag_curve, "#1d9bf0"); draw_poly(ctrl_curve, "#f7a33a")
    end_f = flag_curve[-1]["cum"] if flag_curve else 0
    end_c = ctrl_curve[-1]["cum"] if ctrl_curve else 0
    dr.rectangle((W-340, 70, W-328, 82), fill="#1d9bf0"); dr.text((W-322, 68), f"Flags + exit  ${_usd(end_f,0)[1:] if False else _usd(end_f,0)}", fill="#e7ecf3", font=font_s)
    dr.rectangle((W-340, 92, W-328, 104), fill="#f7a33a"); dr.text((W-322, 90), f"Random + exit {_usd(end_c,0)}", fill="#e7ecf3", font=font_s)
    dr.text((8, pad-6), _usd(ymax, 0), fill="#8b98a5", font=font_s)
    dr.text((8, H-pad-6), _usd(ymin, 0), fill="#8b98a5", font=font_s)
    img.save(path)

def age_bucket_table(rows, field="net_ret"):
    """Descriptive counts and EV by age bucket. Caller must label exploratory vs pre-registered."""
    by = {}
    for r in rows:
        b = r.get("age_bucket") or "unknown"
        by.setdefault(b, []).append(r)
    order = ["<5", "5-15", "15-60", "60+", "unknown"]
    out = []
    for b in order:
        rs = by.get(b) or []
        if not rs and b == "unknown": continue
        st = profit_stats(_rets(rs, field))
        n = len(rs)
        hits = sum(1 for r in rs if r.get("outcome") == "hit_tp30" or r.get("outcome") == "hit_tp20_and_tp30")
        dead = sum(1 for r in rs if r.get("outcome") in ("dead", "hit_tp20_then_dead"))
        stopped = sum(1 for r in rs if r.get("outcome") in ("stopped_-30", "hit_tp20_then_stopped_-30"))
        opened = sum(1 for r in rs if r.get("outcome") in ("open", "hit_tp20_open"))
        out.append({"bucket": b, "n": n, "hit_tp30": hits, "stopped_-30": stopped, "dead": dead, "open": opened,
                    "ev": st["ev"], "win_rate": st["win_rate"], "median": st["median"], "avg_win": st["avg_win"], "avg_loss": st["avg_loss"]})
    return out

def ascii_sparkline(curve, width=40):
    if not curve: return "(no trades)"
    ys = [p["cum"] for p in curve]; lo, hi = min(ys), max(ys)
    glyphs = "▁▂▃▄▅▆▇█"
    if hi == lo: return glyphs[0] * min(width, len(ys))
    step = max(1, len(ys) // width); sampled = ys[::step][:width]
    return "".join(glyphs[min(len(glyphs)-1, int((y - lo) / (hi - lo) * (len(glyphs)-1)))] for y in sampled)


# ----------------------------------------------------------------------------- reporting-only outlier guard
# A return over +900% (net_ret > 9.0), or a price print that implies that, is excluded from
# headline / summary stats only. Raw ledger rows are never deleted or rewritten.
# Trading rules, frozen thresholds, and entry/exit logic are unchanged.
OUTLIER_NET = 9.0  # exclusive: over +900% net

def implied_price_ret(row):
    """Gross return implied by entry vs any positive sale-leg price print (no cost haircut)."""
    entry = row.get("entry_price_paper") or 0
    if not entry or entry <= 0:
        return None
    pxs = [l.get("px") for l in (row.get("legs") or []) if isinstance(l, dict) and l.get("px") is not None and l.get("px") > 0]
    if not pxs:
        return None
    return max(pxs) / entry - 1

def is_outlier_row(row):
    """True if this paper observation's recorded return or price print is over +900%."""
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

def collect_outliers(row_lists):
    """Deduped outlier rows from one or more iterables, stable by ref / rule / horizon."""
    seen, out = set(), []
    for rows in row_lists:
        for r in rows or []:
            if not is_outlier_row(r):
                continue
            k = (r.get("rule"), r.get("horizon_h"), r.get("ref"), r.get("of"))
            if k in seen:
                continue
            seen.add(k)
            out.append(r)
    out.sort(key=lambda r: (str(r.get("ref") or ""), str(r.get("rule") or ""), r.get("horizon_h") or 0))
    return out

def outlier_section(outliers, cfg=None):
    """Markdown section listing observations excluded from the headline. Empty string if none."""
    if not outliers:
        return ""
    cfg = cfg or ecfg()
    n_refs = len({r.get("ref") for r in outliers})
    s = "## Outliers (excluded from headline)\n"
    s += (f"Reporting only. **{len(outliers)}** paper observation(s) across **{n_refs}** unique "
          f"entr{'y' if n_refs == 1 else 'ies'} had a return over +900% (or a price print implying that) "
          "and were excluded from the headline win rate, average/median return, and P&L figures. "
          "Raw ledger rows were kept (append-only). No trading rule, frozen threshold, or entry/exit logic changed.\n\n")
    lines = []
    for r in outliers:
        last = (r.get("legs") or [{}])[-1] if r.get("legs") else {}
        if not isinstance(last, dict):
            last = {}
        lab = horizon_label(r.get("horizon_h"), cfg) if r.get("horizon_h") is not None else (r.get("horizon") or "?")
        implied = implied_price_ret(r)
        gross = r.get("gross_ret") if r.get("gross_ret") is not None else implied
        lines.append([
            r.get("rule") or "",
            lab,
            r.get("of") or "",
            r.get("source") or "",
            str(r.get("ref") or "").replace("|", " / "),
            r.get("entry_price_paper"),
            last.get("px"),
            last.get("ts_iso") or "",
            _pct(r.get("net_ret")),
            _pct(gross),
        ])
    s += _table(lines, ["Rule", "Checkpoint", "Arm", "Sample", "Entry", "Entry price", "Exit poll price", "Exit poll time (PT)", "Net", "Gross / implied"])
    s += "\n"
    return s

# ----------------------------------------------------------------------------- reporting
def _fmt_stats(st):
    if not st or not st["n"]: return "n=0"
    return (f"n={st['n']}; EV {_pct(st['ev'])}/trade; win rate {st['n_wins']}/{st['n']} = {_pct(st['win_rate'], 0)}; "
            f"avg win {_pct(st['avg_win'])}; avg loss {_pct(st['avg_loss'])}; median {_pct(st['median'])}; "
            f"cumulative paper P&L {_usd(st['cum_pnl'])} at ${st['stake']:.0f}/trade")

def profit_block(cfg=None, date=None):
    """Lead-in profit metrics for the scorecard. Returns markdown and a serialisable dict."""
    cfg = cfg or ecfg(); stake = cfg["stake_per_trade"]
    s = "## 0. Paper profit (the #1 goal)\n"
    s += ("PRIVATE, PAPER-ONLY. Not advice. Nothing was posted or traded. "
          "Expected value, win rate, average win, average loss and the cumulative P&L curve use a **3% each-way** "
          "cost assumption (entry at price×1.03, each sale at price×0.97) as a realistic flat guess for fees, priority "
          "and slippage on thin Solana memecoin pools. Cumulative P&L assumes a flat $100 notional per trade and no compounding. "
          f"The default paper exit is **exit-v1 / `tp30_s30`** (sell all at +30%, or a -30% stop, whichever is first). "
          f"A shadow rule **exit-v1b** (sell 50% at +20%, the rest at +30%, same stop) is tracked in parallel and is not the default. "
          f"Replay of flags whose +60 min snapshot was before {cfg['registered_at']} is labelled `backfill_system`; "
          "only later flags are `forward` evidence for the pre-registered fresh-only hypothesis. "
          "Headline win rate, average/median return and P&L exclude any trade or observation with a return over +900% "
          "(or a price print implying that); those rows stay in the ledger and are listed under Outliers (excluded from headline).\n\n")
    summary = {"rules": {}, "verdict": {}, "outliers": {}}
    # Lead with 6h (most power) then 24h, flags vs controls, all official live (replay+forward), then forward-only.
    lines = []
    excluded = []
    for h in (6, 24, 1, 168):
        lab = horizon_label(h, cfg)
        for rule, rlabel in (("exit-v1", "default exit-v1 (tp30_s30)"), ("exit-v1b", "shadow exit-v1b (50%@+20 / rest@+30 / -30 stop)")):
            for src_name, src in (("all official (replay + forward)", None), ("forward only", "forward")):
                frows, fbad = split_outliers(outcome_rows(rule, "flag", h, src))
                crows, cbad = split_outliers(outcome_rows(rule, "control", h, src))
                excluded.extend(fbad); excluded.extend(cbad)
                fs, cs = profit_stats(_rets(frows), stake), profit_stats(_rets(crows), stake)
                key = f"{rule}|{lab}|{src_name}"
                summary["rules"][key] = {"flags": fs, "controls": cs}
                if not frows and not fbad and src == "forward":
                    continue
                lines.append([rlabel, lab, src_name, _fmt_stats(fs), _fmt_stats(cs)])
    s += "**Flags + exit vs random (matched) controls + the same exit**\n\n"
    s += _table(lines, ["Rule", "Checkpoint", "Sample", "Flags + exit", "Random + exit"])
    # Plain verdict: default rule, 6h, all official flags (the honest current read), then 24h, then forward.
    f6_all = outcome_rows("exit-v1", "flag", 6, None)
    c6_all = outcome_rows("exit-v1", "control", 6, None)
    f24_all = outcome_rows("exit-v1", "flag", 24, None)
    f6f_all = outcome_rows("exit-v1", "flag", 6, "forward")
    f6_rows, f6_bad = split_outliers(f6_all)
    c6_rows, c6_bad = split_outliers(c6_all)
    f24_rows, f24_bad = split_outliers(f24_all)
    f6f_rows, f6f_bad = split_outliers(f6f_all)
    f6 = profit_stats(_rets(f6_rows), stake)
    c6 = profit_stats(_rets(c6_rows), stake)
    f24 = profit_stats(_rets(f24_rows), stake)
    f6f = profit_stats(_rets(f6f_rows), stake)
    code, vtext = verdict(f6, cfg)
    listed = collect_outliers([excluded, f6_bad, c6_bad, f24_bad, f6f_bad])
    summary["outliers"] = {
        "threshold_net": OUTLIER_NET, "threshold_label": "over +900%",
        "n_rows": len(listed), "n_entries": len({r.get("ref") for r in listed}),
        "refs": sorted({r.get("ref") for r in listed if r.get("ref")}),
        "flags_6h_unfiltered": profit_stats(_rets(f6_all), stake),
        "flags_6h_forward_unfiltered": profit_stats(_rets(f6f_all), stake),
    }
    summary["verdict"] = {"code": code, "text": vtext, "horizon": "6h", "rule": "exit-v1", "sample": "all official flags, outliers excluded",
                          "flags_6h": f6, "controls_6h": c6, "flags_24h": f24, "flags_6h_forward": f6f}
    s += f"\n**Is anything profitable yet?** {vtext}\n"
    if f24["n"]:
        _c, t24 = verdict(f24, cfg)
        s += f"- Same default exit at the 24h checkpoint: {t24}\n"
    if f6f["n"]:
        _c, tf = verdict(f6f, cfg)
        s += f"- Forward-only flags at 6h (the official test going forward): {tf}\n"
    else:
        s += "- Forward-only flags at 6h: none have a scored window yet (the official test starts with flags after 2026-11-10 8:05 PM PT).\n"
    if c6["n"] and f6["n"] and f6["ev"] is not None and c6["ev"] is not None:
        diff = f6["ev"] - c6["ev"]
        s += (f"- Flags + exit minus random + exit at 6h: EV difference {_pct(diff)} per trade "
              f"(flags {_pct(f6['ev'])} vs controls {_pct(c6['ev'])}). The flag itself is not a buy signal until this difference is clearly positive on a large forward sample.\n")
    # P&L curves (6h default rule, all official, outliers excluded from the curve)
    fcurve = pnl_curve(f6_rows, stake)
    ccurve = pnl_curve(c6_rows, stake)
    date = date or datetime.datetime.now(TZ).strftime("%Y-%m-%d")
    csvp = P.exports / f"exit_v1_pnl_curve_{date}.csv"
    svgp = P.reports / f"exit_v1_pnl_curve_{date}.svg"
    pngp = P.reports / f"exit_v1_pnl_curve_{date}.png"
    write_pnl_outputs(fcurve, ccurve, csvp, svgp, pngp, f"Cumulative paper P&L — exit-v1 at 6h — {date}", stake)
    s += (f"\n**Cumulative paper P&L curve** (default exit-v1, 6h checkpoint, $100/trade, 3% each way, outliers excluded): "
          f"flags end at {_usd(fcurve[-1]['cum'] if fcurve else 0)} after {len(fcurve)} trades "
          f"`{ascii_sparkline(fcurve)}`; random controls end at {_usd(ccurve[-1]['cum'] if ccurve else 0)} after {len(ccurve)} trades "
          f"`{ascii_sparkline(ccurve)}`. Files: `{csvp.name}`, `{svgp.name}`, `{pngp.name}`.\n")
    # append a snapshot of the curve (never delete prior snapshots)
    snap = P.reports / "exit_v1_pnl_snapshots.jsonl"
    with open(snap, "a") as f:
        f.write(json.dumps({"at": iso(), "date": date, "rule": "exit-v1", "horizon_h": 6, "stake": stake,
                            "flags_end": fcurve[-1]["cum"] if fcurve else None, "controls_end": ccurve[-1]["cum"] if ccurve else None,
                            "flags_n": len(fcurve), "controls_n": len(ccurve), "verdict": summary["verdict"]["code"],
                            "outliers_excluded": summary["outliers"]["n_rows"], "outlier_entries": summary["outliers"]["n_entries"]}, sort_keys=True) + "\n")
    s += "\n" + outlier_section(listed, cfg)
    return s, summary

def _table(rows, header):
    if not rows: return "_none yet_\n"
    s = "| " + " | ".join(header) + " |\n|" + "|".join("---" for _ in header) + "|\n"
    for r in rows: s += "| " + " | ".join(str(c) for c in r) + " |\n"
    return s

def md_section(date=None):
    cfg = ecfg(); led = LED(); date = date or datetime.datetime.now(TZ).strftime("%Y-%m-%d")
    ents = led.rows("entry"); outs = led.rows("outcome")
    n_f = sum(1 for e in ents if e["data"]["of"] == "flag"); n_c = sum(1 for e in ents if e["data"]["of"] == "control")
    n_fwd = sum(1 for e in ents if e["data"]["source"] == "forward")
    s = "## 18. Default paper exit (exit-v1) and shadow partial (exit-v1b)\n"
    try:
        import retired_variants as RV
        s += ("**" + RV.retired_label("exit-v1") + "** Entry ingest continues so t30m / dumpwarn-exit-v1 "
              "still get new coins. Reviews keep showing already-closed rows as the comparison.\n\n")
    except Exception:
        pass
    s += (f"Version `{cfg['version']}` pre-registered {cfg['registered_at']}. Paper only. "
          "Default rule **tp30_s30**: sell all at +30% or a -30% stop, whichever is first; dead pool (liq under $1,000 or pair gone) = 0. "
          "Shadow **exit-v1b**: sell 50% at +20%, rest at +30%, same stop. Outcomes are tagged at 1h / 6h / 24h / 7d. "
          "Profit metrics (EV after costs, win rate, average win and loss, cumulative P&L) lead the scorecard in section 0.\n\n")
    s += (f"- Entries: **{n_f}** flags and **{n_c}** matched controls ({n_fwd} forward, {len(ents) - n_fwd} replay/backfill_system). "
          f"Outcome rows: **{len(outs)}**. Ledger chain is append-only.\n")
    # outcome mix and profit (outliers excluded from these summary stats; raw rows kept)
    excluded = []
    rows = []
    for h in cfg["horizons_h"]:
        lab = horizon_label(h, cfg)
        for typ in ("flag", "control"):
            rs_all = outcome_rows("exit-v1", typ, h, None)
            rs, bad = split_outliers(rs_all)
            excluded.extend(bad)
            if not rs and not bad: continue
            mix = {"hit_tp30": 0, "stopped_-30": 0, "dead": 0, "open": 0}
            for r in rs: mix[r["outcome"]] = mix.get(r["outcome"], 0) + 1
            st = profit_stats(_rets(rs))
            rows.append([lab, typ, len(rs), mix.get("hit_tp30", 0), mix.get("stopped_-30", 0), mix.get("dead", 0), mix.get("open", 0),
                         _pct(st["ev"]), _pct(st["win_rate"], 0), _pct(st["avg_win"]), _pct(st["avg_loss"])])
    s += "\n**exit-v1 outcome mix and profit (3% each way, all official, outliers excluded)**\n\n"
    s += _table(rows, ["Checkpoint", "Arm", "n", "hit_tp30", "stopped_-30", "dead", "open", "EV/trade", "Win rate", "Avg win", "Avg loss"])
    rows_b = []
    for h in (6, 24):
        for typ in ("flag", "control"):
            rs_all = outcome_rows("exit-v1b", typ, h, None)
            rs, bad = split_outliers(rs_all)
            excluded.extend(bad)
            if not rs and not bad: continue
            st = profit_stats(_rets(rs))
            rows_b.append([horizon_label(h, cfg), typ, len(rs),
                           sum(1 for r in rs if r["outcome"] == "hit_tp20_and_tp30"),
                           sum(1 for r in rs if r["outcome"] == "hit_tp20_open"),
                           sum(1 for r in rs if r["outcome"] in ("stopped_-30", "hit_tp20_then_stopped_-30")),
                           sum(1 for r in rs if r["outcome"] in ("dead", "hit_tp20_then_dead")),
                           _pct(st["ev"]), _pct(st["win_rate"], 0)])
    if rows_b:
        s += "\n**exit-v1b shadow (6h / 24h, outliers excluded)**\n\n"
        s += _table(rows_b, ["Checkpoint", "Arm", "n", "hit +20 and +30", "hit +20 still open", "stopped", "dead", "EV/trade", "Win rate"])
    listed = collect_outliers([excluded])
    if listed:
        s += (f"\nSummary stats in this section exclude **{len(listed)}** observation(s) "
              f"across **{len({r.get('ref') for r in listed})}** unique entr"
              f"{'y' if len({r.get('ref') for r in listed}) == 1 else 'ies'} with a return over +900%; "
              "see **Outliers (excluded from headline)**. Raw rows kept.\n")
    # age buckets: exploratory on replay, pre-registered on forward
    s += "\n**Age at flag / control t0 (minutes since pool creation)**\n\n"
    s += (f"Pre-registered fresh-only hypothesis `fresh-only-h1` (written {cfg['fresh_only_hypothesis']['registered_at']}, "
          f"cutoff **{cfg['fresh_only_hypothesis']['cutoff_age_min']} min**, tested only on t0 after that stamp): "
          f"{cfg['fresh_only_hypothesis']['statement']}\n\n")
    fwd6, fwd6_bad = split_outliers(outcome_rows("exit-v1", None, 6, "forward"))
    if fwd6 or fwd6_bad:
        s += "Forward-only 6h age buckets (this is the pre-registered test; do not retune the cutoff; outliers excluded from EV / win rate):\n\n"
        s += _age_md(age_bucket_table(fwd6))
        fresh = [r for r in fwd6 if r.get("fresh_only_h1") and r.get("of") == "flag"]
        stale = [r for r in fwd6 if r.get("fresh_only_h1") is False and r.get("of") == "flag"]
        s += (f"- Pre-registered split, forward flags at 6h: fresh (age ≤ {cfg['fresh_only_hypothesis']['cutoff_age_min']} min) "
              f"{_fmt_stats(profit_stats(_rets(fresh)))}; older {_fmt_stats(profit_stats(_rets(stale)))}.\n")
    else:
        s += "_No forward 6h outcomes yet. The pre-registered fresh-only test has not started scoring._\n"
    replay6_f, _ = split_outliers(outcome_rows("exit-v1", "flag", 6, "backfill_system"))
    if replay6_f:
        s += "\nExploratory only (replay of flags already in the ledger before registration; **not** used to choose or change the 80-minute cutoff; outliers excluded from EV / win rate):\n\n"
        s += _age_md(age_bucket_table(replay6_f))
        ages = [r["age_at_flag_min"] for r in replay6_f if r.get("age_at_flag_min") is not None]
        delays = [r["eval_delay_min"] for r in replay6_f if r.get("eval_delay_min") is not None]
        if ages:
            s += (f"- Replay flag age at t0: n={len(ages)}, median {median(ages):.1f} min, min {min(ages):.1f}, max {max(ages):.1f}. "
                  f"Median delay past the +60 min check: {median(delays):.1f} min.\n")

    s += ("\nNothing here goes to the group without Mike's approval and a pinned how-to. If a group feature is ever approved, "
          "it would be an educational take-profit tip, not a buy alert.\n")
    return s

def _age_md(rows):
    return _table([[r["bucket"], r["n"], r["hit_tp30"], r["stopped_-30"], r["dead"], r["open"], _pct(r["ev"]), _pct(r["win_rate"], 0)]
                   for r in rows if r["n"]],
                  ["Age bucket (min)", "n", "hit_tp30", "stopped_-30", "dead", "open", "EV/trade (3%)", "Win rate"])

def export_csv():
    led = LED(); rows = led.rows()
    with open(P.exports / "exit_v1.csv", "w", newline="") as f:
        w = csv.writer(f); w.writerow(["seq", "ts", "type", "id", "config_version", "data_json", "hash"])
        for r in rows:
            w.writerow([r["seq"], r["ts"], r["type"], r["id"], r.get("config_version"), json.dumps(r["data"], sort_keys=True), r["hash"]])
    with open(P.exports / "exit_v1_entries.csv", "w", newline="") as f:
        cols = ["id", "of", "source", "mint", "pool", "t0", "t0_unix", "entry_price_paper", "age_at_flag_min", "eval_delay_min", "age_bucket", "fresh_only_h1"]
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore"); w.writeheader()
        for r in led.rows("entry"):
            w.writerow({"id": r["id"], **r["data"]})
    with open(P.exports / "exit_v1_outcomes.csv", "w", newline="") as f:
        cols = ["id", "of", "source", "rule", "horizon", "horizon_h", "mint", "t0", "outcome", "status", "time_to_outcome_min",
                "gross_ret", "net_ret", "net_ret_stress", "age_at_flag_min", "age_bucket", "fresh_only_h1", "legs_json"]
        w = csv.writer(f); w.writerow(cols)
        for r in led.rows("outcome"):
            d = r["data"]
            w.writerow([r["id"], d.get("of"), d.get("source"), d.get("rule"), d.get("horizon"), d.get("horizon_h"),
                        d.get("mint"), d.get("t0"), d.get("outcome"), d.get("status"), d.get("time_to_outcome_min"),
                        d.get("gross_ret"), d.get("net_ret"), d.get("net_ret_stress"), d.get("age_at_flag_min"),
                        d.get("age_bucket"), d.get("fresh_only_h1"), json.dumps(d.get("legs"))])
    return len(rows)

def exploratory_report():
    """Descriptive age-bucket findings on already-collected flags. Clearly labelled. Does not change the cutoff."""
    cfg = ecfg(); tick(force=True)
    date = datetime.datetime.now(TZ).strftime("%Y-%m-%d")
    flags = outcome_rows("exit-v1", "flag", 6, "backfill_system")
    ctrls = outcome_rows("exit-v1", "control", 6, "backfill_system")
    flags24 = outcome_rows("exit-v1", "flag", 24, "backfill_system")
    blob = {
        "generated": iso(), "label": "EXPLORATORY only. Not used to choose or change the pre-registered 80-minute fresh-only cutoff.",
        "hypothesis_restated": cfg["fresh_only_hypothesis"],
        "horizon_6h_flags": age_bucket_table(flags),
        "horizon_6h_controls": age_bucket_table(ctrls),
        "horizon_24h_flags": age_bucket_table(flags24),
        "age_summary_flags_6h": _age_summary(flags),
        "age_summary_controls_6h": _age_summary(ctrls),
        "profit_flags_6h": profit_stats(_rets(flags)),
        "profit_controls_6h": profit_stats(_rets(ctrls)),
        "profit_flags_24h": profit_stats(_rets(flags24)),
    }
    rawp = P.reports / "exit_v1_exploratory_age_2026-11-10.json"
    # append-only companion jsonl; also write/replace the dated summary file after saving a backup copy if it exists
    arch = P.reports / "exit_v1_exploratory_age_snapshots.jsonl"
    with open(arch, "a") as f: f.write(json.dumps(blob, sort_keys=True, default=str) + "\n")
    rawp.write_text(json.dumps(blob, indent=1, default=str))
    md = _exploratory_md(cfg, blob)
    mdp = P.reports / "exit_v1_exploratory_age_2026-11-10.md"
    mdp.write_text(md)
    return mdp, blob

def _age_summary(rows):
    ages = [r["age_at_flag_min"] for r in rows if r.get("age_at_flag_min") is not None]
    delays = [r["eval_delay_min"] for r in rows if r.get("eval_delay_min") is not None]
    tto_dead = [r["time_to_outcome_min"] for r in rows if r.get("outcome") == "dead" and r.get("time_to_outcome_min") is not None]
    return {"n": len(rows), "n_with_age": len(ages), "median_age_min": median(ages), "min_age_min": min(ages) if ages else None,
            "max_age_min": max(ages) if ages else None, "median_eval_delay_min": median(delays),
            "n_dead": len(tto_dead), "median_time_to_dead_min": median(tto_dead)}

def _exploratory_md(cfg, blob):
    s = "# Exploratory age-bucket findings for exit-v1 — 10 Nov 2026\n\n"
    s += f"Generated {blob['generated']} ({TZ_LABEL}). **EXPLORATORY ONLY.** PRIVATE, PAPER-ONLY. Not advice. Nothing posted.\n\n"
    s += ("These tables describe pool age at flag/control time on **already-collected** live official `prepump_watch` rows "
          "(labelled `backfill_system` because their t0 is at or before the 2026-11-10 8:05 PM PT registration). "
          "They were computed **after** the fresh-only hypothesis was written down. "
          "**They must not be used to change the 80-minute cutoff.** The official test of `fresh-only-h1` uses only flags and "
          "controls with t0 after registration.\n\n")
    s += "## Pre-registered hypothesis (unchanged)\n\n"
    h = cfg["fresh_only_hypothesis"]
    s += f"- id: `{h['id']}`\n- cutoff: **{h['cutoff_age_min']} minutes**\n- registered: {h['registered_at']}\n- statement: {h['statement']}\n\n"
    s += "## Replay flags, 6h, exit-v1\n\n"
    s += _age_md(blob["horizon_6h_flags"])
    a = blob["age_summary_flags_6h"]
    s += (f"\nAge at t0: n={a['n_with_age']}, median {a['median_age_min']}, min {a['min_age_min']}, max {a['max_age_min']}. "
          f"Median delay past the +60 min check: {a['median_eval_delay_min']} min. "
          f"Among dead outcomes, median time-to-dead: {a['median_time_to_dead_min']} min (n={a['n_dead']}).\n\n")
    s += "## Replay matched controls, 6h, exit-v1\n\n" + _age_md(blob["horizon_6h_controls"])
    s += "\n## Replay flags, 24h, exit-v1\n\n" + _age_md(blob["horizon_24h_flags"])
    pf, pc, p24 = blob["profit_flags_6h"], blob["profit_controls_6h"], blob["profit_flags_24h"]
    s += "\n## Profit on the same replay sample (still exploratory, still not a reason to retune)\n\n"
    s += f"- Flags 6h: {_fmt_stats(pf)}\n- Controls 6h: {_fmt_stats(pc)}\n- Flags 24h: {_fmt_stats(p24)}\n"
    code, text = verdict(pf, cfg)
    s += f"\nPlain read on this replay (not the forward test): {text}\n"
    s += "\nBecause official flags are evaluated at +60 min, almost all ages fall in the `60+` bucket or just under 60. The interesting split for the pre-registered test is on-time evaluation (age ≤ 80 min) versus delayed evaluation (age > 80 min), not the <5 / 5-15 buckets, which will usually be empty for this flag.\n"
    return s

def status():
    ok, n, head, err = LED().verify()
    ents = LED().rows("entry"); outs = LED().rows("outcome")
    last = meta_get("exit_v1_last_run")
    age = int(now() - float(last)) if last else None
    return {"ok": ok, "rows": n, "head": head, "err": err, "entries": len(ents),
            "flags": sum(1 for e in ents if e["data"]["of"] == "flag"),
            "controls": sum(1 for e in ents if e["data"]["of"] == "control"),
            "forward": sum(1 for e in ents if e["data"]["source"] == "forward"),
            "outcomes": len(outs), "last_run_s": age, "cfg_sha256": cfg_hash(),
            "last_result": meta_get("exit_v1_last_result")}

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("cmd", nargs="?", default="status")
    a = ap.parse_args(); cmd = a.cmd
    if cmd in ("tick", "tick_now"):
        res = tick(force=True); print(json.dumps(res, default=str))
    elif cmd == "status":
        print(json.dumps(status(), indent=1, default=str))
    elif cmd == "export":
        n = export_csv(); print(f"exported {n} ledger rows")
    elif cmd == "report":
        tick(force=True); s, _ = profit_block(); print(s); print(md_section())
    elif cmd == "exploratory":
        p, _ = exploratory_report(); print(f"wrote {p}")
    elif cmd == "pnl":
        tick(force=True); s, sm = profit_block(); print(s); print(json.dumps(sm["verdict"], indent=1, default=str))
    else:
        print("usage: exit_v1.py tick|tick_now|status|export|report|exploratory|pnl"); return 2
    return 0

if __name__ == "__main__":
    sys.exit(main())
