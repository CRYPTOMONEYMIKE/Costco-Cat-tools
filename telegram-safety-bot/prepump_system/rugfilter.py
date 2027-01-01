#!/usr/bin/env python3
"""Component 12: PRIVATE, PAPER-ONLY rug filter on the first-hour signal (rugfilter-v1). Nothing posts, nothing trades.
Every exitsim coin is classified ONCE at/after entry from entry-time data only (RugCheck at +60 min, first trade sample) into ledgers/rugfilter.jsonl (hash-chained). 
The report compares signal vs random, filtered and unfiltered, per exit rule, using the exitsim results (same coins, same rules, same haircut).
Commands: tick | classify | report | export"""
import sys, csv, argparse
from common import *
import exitsim as X

LED = lambda: Ledger("rugfilter")
def fcfg(): return json.loads((CODE / "rugfilter_config.json").read_text())

def creator_pct(enr):
    """(value_pct_or_upper_bound, kind) kind in exact|zero|upper_bound|unknown."""
    if not enr: return None, "unknown"
    th = json.loads(enr["toph"] or "[]"); cr = enr["creator"]
    own = [h["pct"] for h in th if h.get("owner") == cr and h.get("pct") is not None]
    if own: return own[0], "exact"
    if enr["creator_bal"] is not None and enr["creator_bal"] == 0: return 0.0, "zero"
    pcts = [h["pct"] for h in th if h.get("pct") is not None]
    if len(th) >= 20 and pcts: return min(pcts), "upper_bound"
    return None, "unknown"

def bot_share(pool):
    d = db()
    for st in ("E3", "S15", "S60"):
        r = d.execute("SELECT stage, bot_buyers, uniq_buyers, n, cov_min FROM trades_sum WHERE pool=? AND stage=?", (pool, st)).fetchone()
        if r and r["uniq_buyers"]: return r["bot_buyers"] / r["uniq_buyers"], st, r["uniq_buyers"]
    return None, None, 0

def classify_pass(f1, f2, f3, insider_pct, cfg):
    """f1/f2/f3: True/False/None(unknown). Returns variant dict."""
    strict = f1 is True and f2 is True and f3 is True
    lenient = f1 is True and f2 is True and f3 is not False
    ins = (strict and insider_pct is not None and insider_pct < cfg["insider"]["max_insider_pct"]) if insider_pct is not None else None
    return {"rf1_strict": strict, "rf1_lenient": lenient, "rf1_insider": ins}

def classify_system(row, cfg):
    d = db(); enr = d.execute("SELECT * FROM enrich WHERE pool=? AND stage='S60' AND holders IS NOT NULL", (row["pool"],)).fetchone()
    lp = enr["lp_locked_pct"] if enr else None
    f1 = None if lp is None else bool(lp >= cfg["F1_lp_locked_or_burned"]["min_lp_locked_pct"])
    cp, kind = creator_pct(enr); f2 = None if cp is None else bool(cp < cfg["F2_dev_small"]["max_creator_pct"])
    bs, stage, nb = bot_share(row["pool"]); f3 = None if bs is None else bool(bs < cfg["F3_not_sniper_bundled"]["max_bot_buyer_share"])
    ins_n = ins_p = None
    if enr is not None:
        try: ins_n, ins_p = enr["insiders_n"], enr["insider_pct"]
        except Exception: pass
    v = classify_pass(f1, f2, f3, ins_p, cfg)
    return {"basis": "system_entry_time", "lp_locked_pct": lp, "F1": f1, "creator_pct": cp, "creator_pct_kind": kind, "F2": f2, "bot_share": None if bs is None else round(bs, 3), "bot_share_stage": stage, "bot_share_n_buyers": nb, "F3": f3,
            "insiders_n": ins_n, "insider_pct": ins_p, "variants": v, "enrich_present": enr is not None}

def classify_study(pool_row, m2row, cfg):
    lp = m2row.get("lp_locked_pct"); lp = None if lp in (None, "None", "") else float(lp)
    if lp is None and m2row.get("lp_locked") not in (None, ""): lp = 100.0 if str(m2row["lp_locked"]) in ("1", "True", "true") else 0.0
    f1 = None if lp is None else bool(lp >= cfg["F1_lp_locked_or_burned"]["min_lp_locked_pct"])
    cb = m2row.get("creator_bal"); pf = str(m2row.get("is_pumpfun")) in ("1", "True", "true")
    try: cbn = float(cb)
    except Exception: cbn = None
    cp = None if cbn is None else (0.0 if cbn == 0 else (cbn / 1e9 * 100 if pf else None))
    f2 = None if cp is None else bool(cp < cfg["F2_dev_small"]["max_creator_pct"])
    v = classify_pass(f1, f2, None, None, cfg); v["rf1_strict"] = False; v["rf1_insider"] = None
    return {"basis": "study_scan_time_proxy", "lp_locked_pct": lp, "F1": f1, "creator_pct": cp, "creator_pct_kind": "creator_bal/1e9 (pump.fun supply) at scan time", "F2": f2, "bot_share": None, "F3": None, "variants": v}

def classify_all(budget_n=2000):
    cfg = fcfg(); led = LED(); d = X.edb(); n = 0; study = None
    have = {r["id"] for r in led.rows("class")}
    for r in d.execute("SELECT pool, mint, source, t0, cohorts, status FROM exitsim_coin WHERE status!='skip'").fetchall():
        if r["pool"] in have: continue
        if n >= budget_n: break
        if r["source"] == "backfill_study":
            if study is None:
                study = {x["pool"]: x for x in json.loads((X.STUDY / "master2.json").read_text()) if x.get("pool")}
            m = study.get(r["pool"])
            if not m: continue
            c = classify_study(r, m, cfg)
        else:
            c = classify_system(r, cfg)
        c.update({"rugfilter_version": cfg["version"], "pool": r["pool"], "mint": r["mint"], "source": r["source"], "t0_unix": r["t0"], "classified_at": iso(), "classified_before_24h_outcome": bool(now() < r["t0"] + 24 * 3600),
                  "outcome_blind": True, "note": "classification uses entry-time (or labelled scan-time proxy) data only; no return/price outcome is read"})
        led.append("class", r["pool"], c, ts=now()); n += 1
    return n

def tick(score=True):
    if not score: return 0
    return classify_all()

# ------------------------------------------------------------------ report
def classes():
    return {r["id"]: r["data"] for r in LED().rows("class")}

RULE_SHOW_ORDER = None
def md_section(date=None):
    cfg = fcfg(); xc = X.xcfg(); ent, results, metrics = X.entries_and_results(); cl = classes()
    s = "## 12. Rug filter on the first-hour signal (rugfilter-v1) - PAPER ONLY\n"
    s += (f"Filter (pre-registered, `rugfilter_config.json`): F1 LP locked/burned (RugCheck lp locked >= {cfg['F1_lp_locked_or_burned']['min_lp_locked_pct']}%), F2 creator holds < {cfg['F2_dev_small']['max_creator_pct']}% of supply, "
          f"F3 not sniper/bundle-heavy (bot-like buyers < {cfg['F3_not_sniper_bundled']['max_bot_buyer_share']*100:.0f}% of unique buyers in the earliest trade sample). Variants: `rf1_strict` (all three known+passed), `rf1_lenient` (F3 may be unknown), `rf1_insider` (forward only, adds RugCheck insider-network holding < {cfg['insider']['max_insider_pct']:.0f}%). "
          "Classified once per coin, outcome-blind, into the `rugfilter` ledger. `signal` = first-hour up-candle share >= 0.6 (>= 3 candles); `random` = seeded 25% draw. Same coins, same exit rules, same 3% haircut each way as section 10. "
          f"**n < {xc['min_closed_for_result']} closed trades = insufficient data (marked `*`).** "
          "Averages and flag-vs-random differences **exclude trades with a return over +900%** (net, gross, or official fill), "
          "the same reporting-only likely-price-glitch rule as section 10 (Mike approved 2026-11-15 10:20 PM Pacific). "
          "Raw ledger rows are not deleted or edited. Those trades are listed under **Excluded as likely price glitch (>+900%)**.\n\n")
    if not cl: return s + "No classified coins yet.\n"
    rules = X.active_rules(xc); keys = [(r["name"], X.spec_hash(r)) for r in rules]
    done24 = {p for p, m in metrics.items() if m.get("path_complete")}
    cohort_of = lambda e: set(e["cohorts"]) | ({"random_nonsignal"} if "random" in e["cohorts"] and "signal_up60" not in e["cohorts"] else set())
    def passes(p, var):
        c = cl.get(p); return bool(c and c["variants"].get(var))
    srcs = [("forward", "FORWARD"), ("backfill_system", "BACKFILL - our own coins (entry-time RugCheck data)"), ("backfill_study", "BACKFILL - research-study coins (SCAN-TIME proxy for RugCheck values, no F3; selection-biased)")]
    # coverage counts
    rows = []
    for src, title in srcs:
        pools = [p for p, e in ent.items() if e["source"] == src]
        if not pools: continue
        for co in ("signal_up60", "flag", "random"):
            ps = [p for p in pools if co in cohort_of(ent[p])]
            if not ps: continue
            ps24 = [p for p in ps if p in done24]
            rows.append([src, co, len(ps), len(ps24), sum(passes(p, 'rf1_lenient') for p in ps), sum(passes(p, 'rf1_strict') for p in ps), sum(passes(p, 'rf1_insider') for p in ps),
                         sum(1 for p in ps if p in cl and cl[p]["F1"] is True), sum(1 for p in ps if p in cl and cl[p]["F2"] is True), sum(1 for p in ps if p in cl and cl[p]["F3"] is True), sum(1 for p in ps if p in cl and cl[p]["F3"] is None)])
    s += "**Coverage: how many coins pass** (24h = complete 24h path)\n\n" + X._mdtable(rows, ["Source", "Cohort", "Coins", "with 24h path", "pass rf1_lenient", "pass rf1_strict", "pass rf1_insider", "F1 ok", "F2 ok", "F3 ok", "F3 unknown"]) + "\n"
    def stat(rule_key, pools, src, only_done=None):
        name, h = rule_key
        rs = [r for r in results if (r["rule"], r["spec_hash"]) == (name, h) and r["pool"] in pools and r["status"] == "closed" and r["_src"] == src]
        return X._stats(rs, xc)
    def cell(x):
        return "-" if not x else f"{x['avg']*100:+.1f}% (n={x['n']}{'*' if x['n'] < xc['min_closed_for_result'] else ''})"
    for src, title in srcs:
        pools = {p for p, e in ent.items() if e["source"] == src}
        if not pools: continue
        variants = ["rf1_lenient"] if src == "backfill_study" else ["rf1_strict", "rf1_lenient"] + (["rf1_insider"] if src == "forward" else [])
        for var in variants:
            if var == "rf1_insider" and not any(passes(p, var) for p in pools): s += f"_{title} - variant `rf1_insider`: no coin has passed yet (insider data is captured from Nov 9 22:56 PT onward)._\n\n"; continue
            for block, only24 in (("complete-24h coins (every rule judged on the same coins)", True), ("early read: time-stop rules on every coin old enough (no 24h requirement)", False)):
                body = []
                for key in keys:
                    spec = next(r for r in rules if (r["name"], X.spec_hash(r)) == key)
                    if not only24 and not (spec["kind"] == "time" and spec["hours"] < xc["horizon_h"]): continue
                    base = pools & done24 if only24 else pools
                    sets = {}
                    for co in ("signal_up60", "random"):
                        ps = {p for p in base if co in cohort_of(ent[p])}
                        sets[co + "_all"] = ps; sets[co + "_f"] = {p for p in ps if passes(p, var)}; sets[co + "_nf"] = {p for p in ps if not passes(p, var)}
                    st = {k: stat(key, v, src) for k, v in sets.items()}
                    diff_f = "-" if not (st["signal_up60_f"] and st["random_f"]) else f"{(st['signal_up60_f']['avg'] - st['random_f']['avg'])*100:+.1f} pts"
                    diff_u = "-" if not (st["signal_up60_all"] and st["random_all"]) else f"{(st['signal_up60_all']['avg'] - st['random_all']['avg'])*100:+.1f} pts"
                    body.append([key[0], cell(st["signal_up60_all"]), cell(st["random_all"]), diff_u, cell(st["signal_up60_f"]), cell(st["random_f"]), diff_f, cell(st["signal_up60_nf"])])
                body = [r for r in body if any(c != "-" for c in r[1:])]
                if not body and src == "forward": continue
                if body:
                    s += f"### {title} - variant `{var}` - {block}\n\n" + X._mdtable(body, ["Rule", "signal UNFILTERED", "random UNFILTERED", "signal - random (unfiltered)", "signal FILTERED", "random FILTERED", "signal - random (filtered)", "signal that FAILED filter"]) + "\n"
    # drain share
    rows = []; raw = X.load_raw()
    def drain_info(p):
        c = raw.get(p)
        if not c or not c["obs"]: return None
        t0 = c["entry"]["t0_unix"]; obs = c["obs"]
        if obs[-1]["ts"] < t0 + 7200: return None                       # path must cover the 2h window
        d2 = any(X.val(o, xc) == 0.0 for o in obs if t0 < o["ts"] <= t0 + 7200)
        return d2, any(X.val(o, xc) == 0.0 for o in obs if o["ts"] > t0)
    for src, title in srcs:
        if src == "backfill_study": continue          # candle paths carry no liquidity, so drained pools cannot be seen there
        pools = {p for p, e in ent.items() if e["source"] == src}
        for var in ["rf1_strict", "rf1_lenient"]:
            for co in ("signal_up60", "random"):
                for lab, pred in (("unfiltered", lambda p: True), ("passed", lambda p, var=var: passes(p, var)), ("failed", lambda p, var=var: not passes(p, var))):
                    ps = [p for p in pools if co in cohort_of(ent[p]) and pred(p) and drain_info(p) is not None]
                    if not ps: continue
                    dead = sum(1 for p in ps if drain_info(p)[0]); ever = sum(1 for p in ps if drain_info(p)[1])
                    rows.append([src, var, co, lab, len(ps) if len(ps) >= 30 else f"{len(ps)}*", f"{dead} ({dead/len(ps)*100:.0f}%)", f"{ever} ({ever/len(ps)*100:.0f}%)"])
    if rows: s += "### Does the filter remove the drained pools? (our own coins only; study candles carry no liquidity)\nShare of coins whose pool was drained/vanished within 2h of entry (and at any time in the observed window).\n\n" + X._mdtable(rows, ["Source", "Variant", "Cohort", "Group", "Coins with >=2h path (`*` n<30)", "Drained/vanished <=2h of entry", "Drained/vanished at any observed time"]) + "\n"
    s += X.glitch_exclusion_md(results, ent, active_names={r["name"] for r in rules})
    s += "**Honest limits:** filtering is applied to the same sample that produced the signal idea (backfill is not out-of-sample); small n after filtering; cohorts overlap and coins within an evening are correlated; the study-coin proxy uses scan-time RugCheck values, not entry-time ones; the F3 sniper/bundle test is a proxy from bot-like buyer share, not a true bundle detector (RugCheck insider-network data is only being captured from Nov 9 22:56 PT, so `rf1_insider` is forward-only). Only FORWARD rows count as evidence. Averages in this section leave out trades over +900% as noted above; those raw rows remain in the ledger.\n"
    return s

def export_csv():
    cl = classes()
    with open(P.exports / "rugfilter_classes.csv", "w", newline="") as f:
        w = csv.writer(f); cols = ["pool", "mint", "source", "basis", "lp_locked_pct", "F1", "creator_pct", "creator_pct_kind", "F2", "bot_share", "bot_share_stage", "F3", "insiders_n", "insider_pct", "rf1_strict", "rf1_lenient", "rf1_insider"]
        w.writerow(cols)
        for p, c in cl.items(): w.writerow([p, c["mint"], c["source"], c["basis"], c.get("lp_locked_pct"), c.get("F1"), c.get("creator_pct"), c.get("creator_pct_kind"), c.get("F2"), c.get("bot_share"), c.get("bot_share_stage"), c.get("F3"),
                                            c.get("insiders_n"), c.get("insider_pct"), c["variants"].get("rf1_strict"), c["variants"].get("rf1_lenient"), c["variants"].get("rf1_insider")])
    return len(cl)

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("cmd", choices=["tick", "classify", "report", "export"]); a = ap.parse_args()
    if a.cmd in ("tick", "classify"): print("classified:", classify_all())
    elif a.cmd == "report": print(md_section())
    elif a.cmd == "export": print(export_csv())
