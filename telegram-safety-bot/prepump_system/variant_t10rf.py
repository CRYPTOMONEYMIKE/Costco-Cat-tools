#!/usr/bin/env python3
"""PAPER-ONLY side-by-side variant track t10rf-v1 (Mike approved Nov 11 2026 ~10:25 PM PT).

Variant = existing prepump_watch flags (frozen prepump-v1) that ALSO pass
  (A) low top-10 holder concentration: enrich.top10_ex_pool at S60 <= 18.6% (frozen; see variant_t10rf_config.json), and
  (B) the existing rug filter rugfilter-v1 `rf1_strict`, reused from the rugfilter ledger (not reinvented).

Same universe, same measuring stick: this module never simulates exits. It classifies every exit_v1 entry
(flags and matched random controls) ONCE, outcome-blind, from entry-time data only, into its own hash-chained
ledger `ledgers/variant_t10rf.jsonl`, and the report reads the existing exit_v1 outcome rows (exit-v1 tp30_s30 default,
exit-v1b shadow, 3% each way, 1h/6h/24h/7d). The existing flags track and random controls keep running unchanged.

Nothing posts, alerts, connects a wallet or trades. Frozen configs are not touched.
Commands: tick | report | historical | export | status
"""
import sys, csv, argparse, hashlib, fcntl
from common import *

NAME = "variant_t10rf"
LED = lambda: Ledger(NAME)
CFG_PATH = CODE / "variant_t10rf_config.json"
FROZEN_PATH = CODE / "frozen_hashes_t10rf.json"

def vcfg(): return json.loads(CFG_PATH.read_text())
def cfg_hash(): return hashlib.sha256(CFG_PATH.read_bytes()).hexdigest()
def registered_ts(cfg=None): return parse_iso((cfg or vcfg())["registered_at"])

_DISC = None
def discovery_pools(cfg=None):
    """Pools in the Nov 11 discovery feature table (the sample that produced the 13.9% vs 23.3% finding)."""
    global _DISC
    if _DISC is None:
        p = (CODE / (cfg or vcfg())["discovery_table"]).resolve(); s = set()
        try:
            with open(p) as f:
                for r in csv.DictReader(f): s.add(r["pool"])
        except Exception: pass
        _DISC = s
    return _DISC

def sample_label(t0, pool, cfg=None):
    cfg = cfg or vcfg(); reg = registered_ts(cfg)
    if t0 is not None and reg is not None and t0 > reg: return "forward"
    return "replay_discovery" if pool in discovery_pools(cfg) else "replay_pre_registration"

def top10_pass(v, cfg=None):
    cut = (cfg or vcfg())["rule"]["A_low_top10"]["max_top10_ex_pool_pct"]
    return None if v is None else bool(float(v) <= cut)

def decide(top10, rf_strict, cfg=None):
    """Pure. Returns (A, B, variant_pass). Unknown top10 or rug-filter = not passed."""
    a = top10_pass(top10, cfg); b = rf_strict is True
    return (a is True), b, bool(a is True and b)

def _top10(pool):
    r = db().execute("SELECT top10_ex_pool FROM enrich WHERE pool=? AND stage='S60'", (pool,)).fetchone()
    return None if r is None else r["top10_ex_pool"]

def _rug_class(pool, rf_rows):
    """Reuse the existing rugfilter-v1 classification. Fallback: the same frozen classify_system()."""
    r = rf_rows.get(pool)
    if r is not None:
        return r["data"]["variants"].get("rf1_strict"), {"basis": "rugfilter_ledger", "rugfilter_seq": r["seq"], "rugfilter_hash": r["hash"], "rugfilter_version": r["data"].get("rugfilter_version")}
    import rugfilter as RF
    c = RF.classify_system({"pool": pool}, RF.fcfg())
    return c["variants"].get("rf1_strict"), {"basis": "rugfilter.classify_system (frozen rugfilter_config.json; pool not yet in rugfilter ledger)", "rugfilter_version": RF.fcfg()["version"], "F1": c["F1"], "F2": c["F2"], "F3": c["F3"]}

def ensure_snapshot(cfg=None):
    cfg = cfg or vcfg(); led = LED()
    if led.has("config_snapshot", cfg["version"]): return None
    return led.append("config_snapshot", cfg["version"], {"config": cfg, "sha256": cfg_hash(), "registered_at": cfg["registered_at"],
                      "note": "Immutable copy of variant_t10rf_config.json at first run. Append-only; a change needs t10rf-v2 side by side."})

def classify_all(cfg=None):
    cfg = cfg or vcfg(); led = LED(); n = 0
    import exit_v1 as EV
    rf_rows = {r["id"]: r for r in Ledger("rugfilter").rows("class")}
    for e in EV.entries():
        eid = e["id"]
        if led.has("class", eid): continue
        d = e["data"]; pool = d.get("pool"); t0 = d.get("t0_unix")
        if not pool or t0 is None: continue
        t10 = _top10(pool); rf, rfmeta = _rug_class(pool, rf_rows)
        a, b, vp = decide(t10, rf, cfg)
        led.append("class", eid, {
            "variant_version": cfg["version"], "of": d["of"], "ref": eid, "pool": pool, "mint": d.get("mint"), "for_flag": d.get("for_flag"),
            "t0": d.get("t0"), "t0_unix": t0, "sample": sample_label(t0, pool, cfg), "exit_v1_source": d.get("source"),
            "top10_ex_pool": t10, "top10_cutoff_pct": cfg["rule"]["A_low_top10"]["max_top10_ex_pool_pct"], "A_low_top10": a,
            "rf1_strict": rf, "B_rug_filter": b, "rug_filter_ref": rfmeta, "variant_pass": vp,
            "fresh_only_h1": d.get("fresh_only_h1"), "classified_at": iso(), "classified_before_6h_checkpoint": bool(now() < t0 + 6 * 3600),
            "outcome_blind": True, "paper_only": True,
            "note": "Entry-time data only (S60 RugCheck top-10 ex-pool; rugfilter-v1 rf1_strict). No price or outcome is read."}, ts=now())
        n += 1
    return n

def tick(score=True, force=False):
    if not score and not force: return None
    if not force and now() - float(meta_get("variant_t10rf_last_run", 0)) < 240: return None
    lk = open(P.data / ".variant_t10rf.lock", "a")
    try: fcntl.flock(lk, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError: return None
    try:
        cfg = vcfg(); ensure_snapshot(cfg); res = {"classified_new": classify_all(cfg)}
        meta_set("variant_t10rf_last_run", now()); meta_set("variant_t10rf_last_result", json.dumps(res)); return res
    finally:
        fcntl.flock(lk, fcntl.LOCK_UN); lk.close()

# ------------------------------------------------------------------ report
def classes(): return {r["id"]: r["data"] for r in LED().rows("class")}

ARMS = [  # (key, label, of, predicate on class)
    ("flags_all", "All flags (existing track, unchanged)", "flag", lambda c: True),
    ("flags_variant", "**Variant: flags + low top-10 + rug filter**", "flag", lambda c: c["variant_pass"]),
    ("controls_all", "Random matched controls (existing, unchanged)", "control", lambda c: True),
    ("controls_variant", "Random controls passing the same filter", "control", lambda c: c["variant_pass"]),
    ("flags_top10_only", "diag: flags + low top-10 only", "flag", lambda c: c["A_low_top10"]),
    ("flags_rug_only", "diag: flags + rug filter only", "flag", lambda c: c["B_rug_filter"]),
    ("flags_failed", "diag: flags that FAIL the variant", "flag", lambda c: not c["variant_pass"]),
]
SAMPLES = [("forward", "FORWARD (t0 after registration — the only evidence)"),
           ("replay_discovery", "REPLAY — DISCOVERY SAMPLE (in-sample: these coins produced the 13.9% vs 23.3% finding; NOT out-of-sample)"),
           ("replay_pre_registration", "REPLAY — pre-registration coins not in the Nov 11 discovery table (exploratory only, not forward)")]

def arm_stats(rule="exit-v1", horizon_h=6, sample=None, cl=None, exclude_outliers=True):
    import exit_v1 as EV
    cl = cl if cl is not None else classes(); cfg = EV.ecfg(); out = {}
    rows = EV.outcome_rows(rule, None, horizon_h, None)
    if exclude_outliers:
        rows, _ = EV.split_outliers(rows)  # reporting only; raw ledger rows are kept
    for key, _lab, of, pred in ARMS:
        rs = [r for r in rows if r.get("of") == of and r.get("ref") in cl and (sample is None or cl[r["ref"]]["sample"] == sample) and pred(cl[r["ref"]])]
        st = EV.profit_stats(EV._rets(rs), cfg["stake_per_trade"])
        st["n_hit_tp30"] = sum(1 for r in rs if r.get("outcome") in ("hit_tp30", "hit_tp20_and_tp30"))
        st["n_dead"] = sum(1 for r in rs if r.get("outcome") in ("dead", "hit_tp20_then_dead"))
        out[key] = st
    return out

def _cell(st, vc):
    import exit_v1 as EV
    if not st or not st["n"]: return "n=0"
    star = "*" if st["n"] < vc["min_closed_directional"] else ("†" if st["n"] < vc["min_closed_for_result"] else "")
    return f"{EV._pct(st['ev'])} (n={st['n']}{star}; win {EV._pct(st['win_rate'], 0)}; dead {st['n_dead']}; P&L {EV._usd(st['cum_pnl'], 0)})"

def _diff(a, b):
    if not a or not b or not a["n"] or not b["n"] or a["ev"] is None or b["ev"] is None: return "-"
    return f"{(a['ev'] - b['ev']) * 100:+.1f} pts"

def md_section(date=None, number="0b"):
    import exit_v1 as EV
    vc = vcfg(); cl = classes(); rule = vc["rule"]
    s = f"## {number}. Side-by-side variant `{vc['version']}`: low top-10 concentration + rug filter (PAPER ONLY)\n"
    s += (f"Mike approved {vc['approved_by_mike_at']} ({TZ_LABEL}); pre-registered {vc['registered_at']}. Config `variant_t10rf_config.json` (separate from every frozen config; "
          f"sha256 `{cfg_hash()[:16]}…`). **Rule:** prepump-v1 flag AND RugCheck top-10 holders ex-pool at +60 min ≤ **{rule['A_low_top10']['max_top10_ex_pool_pct']}%** "
          "AND rugfilter-v1 `rf1_strict` (reused from the rugfilter ledger). Same coins, entry price, check times, 3% each-way costs and exit rules as section 0 "
          "(this track reads the exit_v1 outcome rows; it does not re-simulate). The existing flags track and random controls are unchanged. "
          "No extra non-bot-buying filter is stacked; fresh-only-h1 is unchanged; watch-list wallets are not used. "
          f"`*` n<{vc['min_closed_directional']} = insufficient, `†` n<{vc['min_closed_for_result']} = preliminary.\n\n")
    if not cl: return s + "_No entries classified yet._\n"
    nf = {lab: sum(1 for c in cl.values() if c["sample"] == lab) for lab, _ in SAMPLES}
    npass = {lab: sum(1 for c in cl.values() if c["sample"] == lab and c["of"] == "flag" and c["variant_pass"]) for lab, _ in SAMPLES}
    nflag = {lab: sum(1 for c in cl.values() if c["sample"] == lab and c["of"] == "flag") for lab, _ in SAMPLES}
    s += "Classified entries: " + "; ".join(f"{lab} {nf[lab]} (flags {nflag[lab]}, flags passing variant {npass[lab]})" for lab, _ in SAMPLES) + ".\n\n"
    summary = {}
    for samp, title in SAMPLES:
        if not nf[samp]: 
            if samp == "forward": s += f"### {title}\n_No forward entries yet: forward evidence starts with flags whose +60 min snapshot is after {vc['registered_at']}._\n\n"
            continue
        body = []
        for h in (6, 24, 1, 168):
            for rname in ("exit-v1", "exit-v1b"):
                st = arm_stats(rname, h, samp, cl); summary[f"{samp}|{rname}|{h}h"] = st
                if not st["flags_all"]["n"]: continue
                body.append([rname, EV.horizon_label(h), _cell(st["flags_variant"], vc), _cell(st["flags_all"], vc), _cell(st["controls_all"], vc),
                             _cell(st["controls_variant"], vc), _diff(st["flags_variant"], st["flags_all"]), _diff(st["flags_variant"], st["controls_all"]), _diff(st["flags_variant"], st["controls_variant"])])
        s += f"### {title}\n"
        if not body: s += "_No scored checkpoints yet._\n\n"; continue
        s += EV._table(body, ["Rule", "Checkpoint", "Variant flags", "All flags", "Random controls", "Random passing filter", "Variant − all flags", "Variant − random", "Variant − filtered random"]) + "\n"
        st6 = summary.get(f"{samp}|exit-v1|6h")
        if st6:
            dg = [[lab, _cell(st6[key], vc)] for key, lab, _o, _p in ARMS if key.startswith("flags_") and key not in ("flags_all", "flags_variant")]
            s += "Which part does the work (exit-v1, 6h, same sample; diagnostics only, not separate tests):\n\n" + EV._table(dg, ["Arm", "EV after 3% each way"]) + "\n"
        if samp == "forward" and st6 and st6["flags_variant"]["n"]:
            _c, txt = EV.verdict(st6["flags_variant"], EV.ecfg()); s += f"**Forward read (variant, exit-v1, 6h):** {txt}\n\n"
        if samp == "replay_discovery":
            s += ("_Honest limit: the 18.6% cutoff came from these coins' medians, so this replay is in-sample and optimistic by construction. "
                  "It is shown only to confirm the plumbing; it is not evidence that the variant makes money._\n\n")
    s += glitch_note(cl)
    s += "Nothing here goes to the group, and nothing is traded, without Mike's approval. Profitability needs forward n ≥ 50, EV after costs > 0, and the variant beating random after costs on forward rows.\n"
    return s

def glitch_note(cl):
    """Point at the shared section-0 outlier list. Tables in this section already exclude those rows."""
    import exit_v1 as EV
    rows = [r for r in EV.outcome_rows("exit-v1", None, 6, None) if EV.is_outlier_row(r)]
    if not rows:
        return ""
    n_refs = len({r.get("ref") for r in rows})
    return (f"Summary stats in this section exclude **{len(rows)}** exit-v1 6h observation(s) "
            f"across **{n_refs}** unique entr{'y' if n_refs == 1 else 'ies'} with a return over +900% "
            "(or a price print implying that). See **Outliers (excluded from headline)**. "
            "Raw ledger rows were kept; no trading rule changed.\n\n")

def md_and_summary(date=None):
    return md_section(date)

def historical(date=None):
    tick(force=True); date = date or datetime.datetime.now(TZ).strftime("%Y-%m-%d")
    md = f"# t10rf-v1 historical paper pass — {date}\nGenerated {iso()} ({TZ_LABEL}). PRIVATE, PAPER-ONLY. Not advice. Nothing posted or traded.\n\n" + md_section(date, "1")
    cl = classes(); blob = {"generated": iso(), "config_sha256": cfg_hash(), "by_sample": {}}
    for samp, _t in SAMPLES:
        for h in (6, 24):
            for rname in ("exit-v1", "exit-v1b"):
                blob["by_sample"][f"{samp}|{rname}|{h}h"] = arm_stats(rname, h, samp, cl)
    p = P.reports / f"t10rf_historical_{date}.md"; p.write_text(md)
    (P.reports / f"t10rf_historical_{date}.json").write_text(json.dumps(blob, indent=1, default=str))
    return p, blob

def export_csv():
    cl = classes(); cols = ["ref", "of", "sample", "exit_v1_source", "pool", "mint", "t0", "top10_ex_pool", "top10_cutoff_pct", "A_low_top10", "rf1_strict", "B_rug_filter", "variant_pass", "fresh_only_h1", "classified_at", "classified_before_6h_checkpoint"]
    with open(P.exports / "variant_t10rf_classes.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore"); w.writeheader()
        for c in cl.values(): w.writerow(c)
    return len(cl)

def frozen_check():
    """(ok, detail). The variant config must match its pre-registration hash."""
    try:
        fz = json.loads(FROZEN_PATH.read_text()); bad = [f for f, h in fz["files"].items() if hashlib.sha256((CODE / f).read_bytes()).hexdigest() != h]
        return (not bad), ("OK" if not bad else f"CHANGED {bad}")
    except Exception as e:
        return False, f"could not check: {e}"

def status():
    ok, n, head, err = LED().verify(); cl = classes()
    import exit_v1 as EV
    n_ent = len(EV.entries()); last = meta_get("variant_t10rf_last_run")
    fok, fdet = frozen_check()
    return {"ok": ok, "rows": n, "head": head, "err": err, "classified": len(cl), "exit_v1_entries": n_ent,
            "flags_pass": sum(1 for c in cl.values() if c["of"] == "flag" and c["variant_pass"]),
            "forward": sum(1 for c in cl.values() if c["sample"] == "forward"),
            "last_run_s": int(now() - float(last)) if last else None, "cfg_sha256": cfg_hash(), "config_frozen": fdet, "config_ok": fok,
            "last_result": meta_get("variant_t10rf_last_result")}

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("cmd", nargs="?", default="status", choices=["tick", "report", "historical", "export", "status"]); a = ap.parse_args()
    if a.cmd == "tick": print(json.dumps(tick(force=True)))
    elif a.cmd == "report": tick(force=True); print(md_section())
    elif a.cmd == "historical": p, _ = historical(); print(f"wrote {p}")
    elif a.cmd == "export": print(export_csv())
    else: print(json.dumps(status(), indent=1, default=str))
