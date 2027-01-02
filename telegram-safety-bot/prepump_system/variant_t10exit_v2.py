#!/usr/bin/env python3
"""PAPER-ONLY parallel variant pack t10exit-v2 (Mike approved Dec 12 2026, t3908u; from RETEST_LIVE_2026-12-10.md).

Runs NEXT TO the unchanged main paper strategy (t10exit-v1 / t30m default). It never edits or reads-for-write any
existing ledger or config; it only READS exit_v1 entries and the t10exit-v1 ledger, and appends to its own ledger
ledgers/variant_t10exit_v2.jsonl (one small row per entry, 6h checkpoint).

  1. New exit  half30_s15_t30m: sell half at +30% (raw price), -15% stop, remainder at 30 minutes.
  2. Top-10 lane: every row carries top10_ex_pool and A_low_top10 (<= 18.6%); the report shows lanes side by side.
  3. Dead-pool tagging (deadpool.py): rows tagged glitch_zero_liq / unknown_liq are excluded from headline P&L
     and dead counts, and reported separately; dead_real vs glitch_peak tags ride on every row.

Nothing posts, alerts, connects a wallet or trades.
Commands: tick | dryrun [N] | report | status
"""
import sys, argparse, hashlib, fcntl, json
from common import *
import deadpool as DP

NAME = "variant_t10exit_v2"
LED = lambda: Ledger(NAME)
CFG_PATH = CODE / "variant_t10exit_v2_config.json"
FROZEN_PATH = CODE / "frozen_hashes_t10exit_v2.json"
RULE = "half30_s15_t30m"

def vcfg(): return json.loads(CFG_PATH.read_text())
def cfg_hash(): return hashlib.sha256(CFG_PATH.read_bytes()).hexdigest()
def registered_ts(cfg=None): return parse_iso((cfg or vcfg())["registered_at"])

def sample_label(t0, cfg=None):
    cfg = cfg or vcfg(); reg = registered_ts(cfg)
    return "forward" if (t0 is not None and reg is not None and t0 > reg) else "replay"

def top10_pass(v, cfg=None):
    cut = (cfg or vcfg())["filter"]["max_top10_ex_pool_pct"]
    return None if v is None else bool(float(v) <= cut)

def _ecfg_for_pack(cfg):
    return {"haircut_each_way": cfg["haircut_each_way"], "stress_haircut_each_way": cfg["stress_haircut_each_way"]}

# ------------------------------------------------------------------ pure simulation
def sim_half30_s15_t30m(entry, t0, hist, as_of, cfg=None):
    """Pure. Half off at >= entry*1.30 (liq >= min), stop <= entry*0.85 on the whole/remaining position, rest at the first poll
    at/after 30 min (15 min late at most). Same-poll order: dead/GONE, stop, TP, time. Returns None until decidable."""
    import exit_v1 as EV
    cfg = cfg or vcfg()
    if not entry or entry <= 0: return None
    rule = cfg["rule"]; dead = cfg["dead_liq_usd"]; pack = _ecfg_for_pack(cfg)
    t_exit = t0 + rule["hours"] * 3600; t_late = t_exit + rule["tolerance_min"] * 60
    stop_px = entry * (1 - rule["stop"]); target = entry * rule["tp_mult"]
    rem, legs, sold1 = 1.0, [], False

    def close(kind, o, px):
        if sold1:
            kind = {"dead": "hit_30_then_dead", "stopped_-15": "hit_30_then_stopped_-15",
                    "time_exit_30m": "hit_30_then_time_exit_30m"}.get(kind, kind)
        L = legs + [{"frac": rem, "ts": o["ts"], "px": px, "reason": kind}]
        return EV._pack("closed", kind, L, t0, entry, pack, time_to=round((o["ts"] - t0) / 60.0, 2))

    for o in [o for o in hist if t0 < o["ts"] <= t_late]:
        if (o.get("pair") or "") == "GONE" or EV.is_dead_obs(o, dead):
            return close("dead", o, 0.0)
        px = o.get("price")
        if px is None or px <= 0: continue
        if px <= stop_px: return close("stopped_-15", o, px)
        if (not sold1) and px >= target and (o.get("liq") is None or o["liq"] >= rule["min_liq_for_tp"]):
            frac = rule["sell_frac_at_tp"]
            legs.append({"frac": frac, "ts": o["ts"], "px": px, "reason": "hit_30"})
            rem = round(1 - frac, 6); sold1 = True
            if o["ts"] >= t_exit: return close("time_exit_30m", o, px)
            continue
        if o["ts"] >= t_exit: return close("time_exit_30m", o, px)
    return None

# ------------------------------------------------------------------ entry-time data (read-only)
def _entry_liq(pool):
    r = db().execute("SELECT liq FROM snapshots WHERE pool=? AND stage='S60' AND missed=0 ORDER BY ts LIMIT 1", (pool,)).fetchone()
    return None if r is None else r["liq"]

def _top10(pool):
    r = db().execute("SELECT top10_ex_pool FROM enrich WHERE pool=? AND stage='S60'", (pool,)).fetchone()
    return None if r is None else r["top10_ex_pool"]

def build_row(e, hist, cfg, as_of):
    """Pure given hist + db lookups. Returns outcome-row dict or None if not decidable yet."""
    import exit_v1 as EV
    d = e["data"]; t0 = d.get("t0_unix"); entry = d.get("entry_price_paper"); pool = d.get("pool")
    res = sim_half30_s15_t30m(entry, t0, hist, as_of, cfg)
    if res is None: return None
    t10 = _top10(pool); elq = _entry_liq(pool)
    tag = DP.tag_path(entry, elq, [o for o in hist if o["ts"] <= t0 + 24 * 3600], min_liq=cfg["dead_pool_tagging"]["min_liq_usd"], t0=t0,
                      dead_until=t0 + (cfg["rule"]["hours"] * 3600) + cfg["rule"]["tolerance_min"] * 60)
    row = dict(res)
    row.update({"of": d["of"], "ref": e["id"], "mint": d.get("mint"), "pool": pool, "t0": d["t0"], "t0_unix": t0,
                "entry_price_paper": entry, "rule": RULE, "variant_version": cfg["version"],
                "top10_ex_pool": t10, "A_low_top10": top10_pass(t10, cfg) is True, "entry_liq": elq,
                "pool_tag": tag["tag"], "pool_dead": tag["dead"], "pool_glitch_peak": tag["glitch_peak"],
                "peak_x_raw": None if tag["peak_x_raw"] is None else round(tag["peak_x_raw"], 4),
                "peak_x_valid": None if tag["peak_x_valid"] is None else round(tag["peak_x_valid"], 4),
                "sample": sample_label(t0, cfg), "paper_only": True})
    return row

def score_outcomes(cfg=None, as_of=None, budget_s=90, sink=None, limit=None):
    """Appends one row per entry (6h checkpoint). sink=None -> ledger; sink=list -> dry run (nothing written)."""
    import exit_v1 as EV
    cfg = cfg or vcfg(); led = LED(); as_of = as_of or now(); t_start = now(); n = 0
    slack = cfg["rule"]["tolerance_min"] * 60 + 60
    horizon_h = cfg["horizons_h"][0]
    cutoff = as_of - cfg["replay_days"] * 86400
    reg = registered_ts(cfg)
    ents = sorted(EV.entries(), key=lambda e: -(e["data"].get("t0_unix") or 0))
    for e in ents:
        if now() - t_start > budget_s or (limit and n >= limit): break
        d = e["data"]; t0 = d.get("t0_unix"); entry = d.get("entry_price_paper"); mint = d.get("mint")
        if not t0 or not entry or not mint: continue
        if t0 < cutoff and t0 <= reg: continue                    # old replay beyond replay_days: skip (disk + time)
        if as_of < t0 + cfg["rule"]["hours"] * 3600 + slack: continue  # not mature yet
        oid = f"{e['id']}|{RULE}|{EV.horizon_label(horizon_h, EV.ecfg())}"
        if led.has("outcome", oid): continue
        import retired_variants as RV
        if RV.is_retired("t30m", t0): continue                     # follow the baseline: if t30m is retired, stop with it
        hist = EV.load_hist(mint, t0, t0 + 24 * 3600)
        row = build_row(e, hist, cfg, as_of)
        if row is None: continue
        row["horizon_h"] = horizon_h; row["horizon"] = EV.horizon_label(horizon_h, EV.ecfg())
        if sink is None: led.append("outcome", oid, row, ts=now())
        else: sink.append(row)
        n += 1
    return n

def ensure_snapshot(cfg=None):
    cfg = cfg or vcfg(); led = LED()
    if led.has("config_snapshot", cfg["version"]): return None
    return led.append("config_snapshot", cfg["version"], {"config": cfg, "sha256": cfg_hash(), "registered_at": cfg["registered_at"],
        "note": "Immutable copy of variant_t10exit_v2_config.json at first run. Append-only; a change needs t10exit-v3 side by side."})

def tick(force=False, budget_s=90):
    if not force and now() - float(meta_get("variant_t10exit_v2_last_run", 0)) < 240: return None
    P.data.mkdir(parents=True, exist_ok=True)
    lk = open(P.data / ".variant_t10exit_v2.lock", "a")
    try: fcntl.flock(lk, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError: return None
    try:
        cfg = vcfg(); ensure_snapshot(cfg)
        res = {"outcomes_new": score_outcomes(cfg, budget_s=budget_s)}
        meta_set("variant_t10exit_v2_last_run", now()); meta_set("variant_t10exit_v2_last_result", json.dumps(res))
        return res
    finally:
        fcntl.flock(lk, fcntl.LOCK_UN); lk.close()

# ------------------------------------------------------------------ report (reads v1 ledger read-only for the paired baseline)
def _v1_rows(rule, horizon_h=6):
    p = P.ledgers / "variant_t10exit.jsonl"
    out = {}
    if not p.exists(): return out
    needle_rule = f'"rule": "{rule}"'.encode()
    with open(p, "rb") as f:
        for line in f:
            if b'"type": "outcome"' not in line or needle_rule not in line: continue
            try: r = json.loads(line)
            except Exception: continue
            d = r["data"]
            if d.get("horizon_h") == horizon_h: out[d.get("ref")] = d
    return out

LANES = [
    ("flags_all", "All flags", lambda r: r["of"] == "flag"),
    ("flags_top10", "**Flags, top-10 <= 18.6% (lane)**", lambda r: r["of"] == "flag" and r.get("A_low_top10")),
    ("flags_not_top10", "diag: flags failing top-10", lambda r: r["of"] == "flag" and not r.get("A_low_top10")),
    ("controls_all", "Random controls", lambda r: r["of"] == "control"),
    ("controls_top10", "Controls, top-10 <= 18.6%", lambda r: r["of"] == "control" and r.get("A_low_top10")),
]

def lane_report(rows, base_t30m, base_half2x, cfg=None):
    """Pure. rows = v2 outcome data dicts. Headline excludes glitch_zero_liq / unknown_liq tags and >+900% outliers."""
    import exit_v1 as EV
    cfg = cfg or vcfg(); stake = cfg["stake_per_trade"]
    excl = set(DP.EXCLUDED_FROM_WINS)
    kept = [r for r in rows if r.get("pool_tag") not in excl]
    clean, outl = EV.split_outliers(kept)
    out = {"n_rows": len(rows), "excluded_tags": {t: sum(1 for r in rows if r.get("pool_tag") == t) for t in excl},
           "outliers": len(outl), "tags": DP.summarize([{"tag": r.get("pool_tag")} for r in rows]), "lanes": {}}
    for key, label, pred in LANES:
        rs = [r for r in clean if pred(r)]
        st = EV.profit_stats(EV._rets(rs), stake)
        refs = {r["ref"] for r in rs}
        b1 = [base_t30m[x] for x in refs if x in base_t30m]
        b2 = [base_half2x[x] for x in refs if x in base_half2x]
        # paired: only entries that have BOTH the v2 result and the baseline result
        pr = [r for r in rs if r["ref"] in base_t30m]
        st_v2p = EV.profit_stats(EV._rets(pr), stake)
        st_b = EV.profit_stats(EV._rets([base_t30m[r["ref"]] for r in pr]), stake)
        out["lanes"][key] = {"label": label, "v2": st, "paired_n": len(pr), "paired_v2": st_v2p, "paired_t30m": st_b,
                             "dead_real": sum(1 for r in rs if r.get("pool_tag") == "dead_real"),
                             "glitch_peak": sum(1 for r in rs if r.get("pool_glitch_peak"))}
    return out

def md_report(sample="forward"):
    import exit_v1 as EV
    cfg = vcfg(); rows = [r["data"] for r in LED().rows("outcome")]
    b1 = _v1_rows("t30m"); b2 = _v1_rows("half2x_t30m")
    s = f"## t10exit-v2 parallel paper variant (PAPER ONLY): half @+30%, -15% stop, rest @30m, with top-10 <= 18.6% lane\n"
    s += f"Config sha256 {cfg_hash()[:16]}; registered {cfg['registered_at']}. Main strategy (t10exit-v1 t30m) unchanged and read-only here.\n\n"
    for samp in ("forward", "replay"):
        sub = [r for r in rows if r.get("sample") == samp]
        s += f"### {samp.upper()} ({len(sub)} rows)\n"
        if not sub: s += "_none yet_\n\n"; continue
        rep = lane_report(sub, b1, b2, cfg)
        body = []
        for key, label, _p in LANES:
            L = rep["lanes"][key]
            f = lambda st: "n=0" if not st["n"] else f"{EV._pct(st['ev'])} (n={st['n']}; win {EV._pct(st['win_rate'], 0)})"
            body.append([label, f(L["v2"]), f"{L['paired_n']}", f(L["paired_v2"]), f(L["paired_t30m"]), L["dead_real"], L["glitch_peak"]])
        s += EV._table(body, ["Lane", "v2 half30/s15/t30m EV", "paired n", "v2 (paired)", "baseline t30m (same entries)", "dead_real", "glitch_peak tags"]) + "\n"
        s += f"Pool tags: {rep['tags']}; excluded from P&L (never tradeable / unverifiable): {rep['excluded_tags']}; >+900% outliers excluded: {rep['outliers']}.\n\n"
    s += "Caveat: poll-price simulation (about 5-minute polls), coarser than the 1-minute candles in RETEST_LIVE_2026-12-10.md; EV after 3% each way; sizing stays fixed.\n"
    return s

def frozen_check():
    try:
        fz = json.loads(FROZEN_PATH.read_text())
        bad = [f for f, h in fz["files"].items() if hashlib.sha256((CODE / f).read_bytes()).hexdigest() != h]
        return (not bad), ("OK" if not bad else f"CHANGED {bad}")
    except Exception as e:
        return False, f"could not check: {e}"

def status():
    ok, n, head, err = LED().verify()
    fok, fdet = frozen_check(); last = meta_get("variant_t10exit_v2_last_run")
    rows = [r["data"] for r in LED().rows("outcome")]
    return {"ok": ok, "rows": n, "err": err, "outcomes": len(rows), "forward": sum(1 for r in rows if r.get("sample") == "forward"),
            "last_run_s": int(now() - float(last)) if last else None, "config_frozen": fdet, "cfg_sha256": cfg_hash()}

def main(argv=None):
    ap = argparse.ArgumentParser(); ap.add_argument("cmd", choices=["tick", "dryrun", "report", "status"]); ap.add_argument("n", nargs="?", type=int, default=200)
    a = ap.parse_args(argv)
    if a.cmd == "tick": print(json.dumps(tick(force=True)))
    elif a.cmd == "status": print(json.dumps(status(), indent=1))
    elif a.cmd == "report":
        md = md_report(); print(md)
    elif a.cmd == "dryrun":
        sink = []; n = score_outcomes(sink=sink, limit=a.n, budget_s=200)
        cfg = vcfg(); rep = lane_report(sink, _v1_rows("t30m"), _v1_rows("half2x_t30m"), cfg)
        print(json.dumps({"scored_in_memory": n, "tags": rep["tags"], "excluded": rep["excluded_tags"], "outliers": rep["outliers"],
                          "lanes": {k: {"v2_n": v["v2"]["n"], "v2_ev": v["v2"]["ev"], "paired_n": v["paired_n"], "paired_v2_ev": v["paired_v2"]["ev"], "paired_t30m_ev": v["paired_t30m"]["ev"]} for k, v in rep["lanes"].items()}}, indent=1, default=str))
if __name__ == "__main__":
    main()
