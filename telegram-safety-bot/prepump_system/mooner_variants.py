#!/usr/bin/env python3
"""Suggestions 2 + 3 (v13): Possible-Mooner candidate arms. PRIVATE, PAPER-ONLY. Nothing here feeds the Telegram Possible Mooner section (that stays draft-blocked in tg.py).
Every hidden prepump_watch flag (first-hour momentum) becomes ONE candidate row per arm in the append-only ledger `mooner_variants`:
  current          = the flag as before (no rug filter)
  filtered         = flag AND rugfilter-v1 `rf1_strict` passed (HARD requirement: LP locked/burned, creator small, not sniper-heavy - all known and passed)
  filtered_lenient = flag AND `rf1_lenient` (third check may be unknown)   [reported for comparison]
The rug-filter class is read from the existing outcome-blind `rugfilter` ledger (same machinery as section 12); nothing is re-judged here.
Demotion (suggestion 3): momentum-only picks are TRACKING-ONLY (`feeds_possible_mooner` = false) until the Nov 14 report decides; outcomes keep being logged for both arms
with the SAME scorer as every other component (outcomes.score_window, 6h/24h, same coverage rule). Matched controls come from the existing prepump_watch ledger."""
import sys
from pathlib import Path
from common import *
from v13util import *
import outcomes

LED = lambda: Ledger("mooner_variants")
ARMS = ("current", "filtered", "filtered_lenient")
MOMENTUM_RULES = {"A_ret60", "B_upfrac", "A+B"}
# Launch / group-posting gate (Mike approved 2026-11-10 10:15 PM PT). Analysis CIs stay at n>=20.
# See observations/EVALUATION_PROTOCOL.md amendment A2. Draft-only until n=90 and beats matched random after costs, plus Mike's yes.
LAUNCH_MIN_PICKS = 90
LAUNCH_PREREG = "EVALUATION_PROTOCOL.md amendment A2 (2026-11-10 22:15 PT)"
OBS = Path(__file__).resolve().parents[1] / "observations"

def launch_gate_progress():
    """Unique tiered-v1 ranked Possible Mooner picks in the accrual window. Never posts."""
    mints = []
    seen = set()
    batches = 0
    try:
        for b in sorted(OBS.glob("r*/baseline.json")):
            import json
            d = json.loads(b.read_text())
            sel = d.get("selection") or {}
            if sel.get("version") != "tiered-v1":
                continue
            batches += 1
            for item in sel.get("ranked") or []:
                mint = item.get("mint") if isinstance(item, dict) else item
                if mint and mint not in seen:
                    seen.add(mint)
                    mints.append(mint)
    except Exception as e:
        return {"unique_ranked_picks": 0, "tiered_batches": 0, "need": LAUNCH_MIN_PICKS, "error": str(e),
                "code": "draft_only_insufficient_n", "live": False, "posting_enabled": False}
    n = len(seen)
    return {"unique_ranked_picks": n, "tiered_batches": batches, "need": LAUNCH_MIN_PICKS,
            "remaining": max(0, LAUNCH_MIN_PICKS - n),
            "code": "draft_only_insufficient_n" if n < LAUNCH_MIN_PICKS else "draft_only_awaiting_beats_and_mike_approval",
            "live": False, "posting_enabled": False}


def is_momentum_only(flag_data):
    """True when the flag rests on first-hour momentum alone (every prepump-v1 flag today: momentum + bot-volume discount + organic-volume floor, no independent corroboration)."""
    return (flag_data.get("rule") in MOMENTUM_RULES)

def feeds_possible_mooner(cand, cfg=None):
    """Gate used by anything that wants to promote a candidate towards Possible Mooners. Momentum-only candidates never pass while the config says so."""
    cfg = cfg or v13cfg()
    if cand.get("momentum_only") and not cfg["mooner"]["momentum_only_feeds_possible_mooner"]: return False
    return bool(cand.get("tier") == "candidate")

def arm_pass(arm, variants):
    if arm == "current": return True
    v = (variants or {})
    return bool(v.get("rf1_strict")) if arm == "filtered" else bool(v.get("rf1_lenient"))

def build(now_ts=None):
    """Append candidate rows for flags that now have a rugfilter class (or are older than classify_wait_h, then marked unclassified)."""
    import rugfilter
    cfg = v13cfg()["mooner"]; led = LED(); t = now_ts or now(); n = 0
    classes = rugfilter.classes(); flags = Ledger("prepump_watch").rows("flag")
    for fl in flags:
        pool = fl["id"]; d = fl["data"]; cl = classes.get(pool)
        if cl is None and t < d["t0_unix"] + cfg["classify_wait_h"] * 3600: continue
        variants = (cl or {}).get("variants") or {}
        mo = is_momentum_only(d)
        for arm in ARMS:
            if led.has("candidate", f"{pool}|{arm}"): continue
            passed = arm_pass(arm, variants) if cl is not None else (arm == "current")
            status = "included" if passed else ("excluded_by_rug_filter" if cl is not None else "excluded_unclassified")
            led.append("candidate", f"{pool}|{arm}", {"arm": arm, "pool": pool, "mint": d["mint"], "t0": d["t0"], "t0_unix": d["t0_unix"], "entry_price_paper": d["entry_price_paper"],
                       "flag_rule": d.get("rule"), "momentum_only": mo, "rugfilter_variants": variants if cl is not None else None, "arm_status": status,
                       "tier": "tracking_only" if mo else "candidate", "feeds_possible_mooner": False if mo else bool(passed and status == "included"),
                       "demotion_note": "momentum-only picks are tracking-only until the Nov 14 report decides; outcomes are still logged" if mo else None,
                       "paper_only": True}, ts=d["t0_unix"])
            n += 1
    return n

def score(now_ts=None):
    """Same outcome machinery as prepump_watch.score_outcomes (outcomes.series + score_window, same horizons/coverage). Only `included` candidates are scored."""
    led = LED(); t = now_ts or now(); cfg = load_config(); n = 0
    for r in led.rows("candidate"):
        d = r["data"]
        if d["arm_status"] != "included": continue
        for h in v13cfg()["mooner"]["horizons_h"]:
            oid = f"{r['id']}|{h}h"
            if led.has("outcome", oid) or t < d["t0_unix"] + h * 3600 + 900: continue
            pts = outcomes.series(d["mint"], d["t0_unix"], d["t0_unix"] + h * 3600 + 1800)
            res = outcomes.score_window(pts, d["t0_unix"], d["entry_price_paper"], h, cfg["outcome"])
            drained = 1 if any((p[2] is not None and p[2] < 1000) for p in pts) else 0
            res.update({"arm": d["arm"], "ref": r["id"], "mint": d["mint"], "pool": d["pool"], "t0": d["t0"], "drained_or_dead_pool_seen": drained, "base_source": "S60 snapshot price"})
            led.append("outcome", oid, res); n += 1
    return n

def summary(forward_only=False):
    """forward_only=True counts only flags raised after v13 was registered (earlier flags were classified retrospectively from the outcome-blind rugfilter ledger = backfill)."""
    led = LED(); cands = led.rows("candidate"); outs = [r["data"] for r in led.rows("outcome")]; res = {}
    cut = parse_iso(v13cfg()["registered_at"]) if forward_only else 0
    keep = {r["id"] for r in cands if r["data"]["t0_unix"] >= cut}; cands = [r for r in cands if r["id"] in keep]; outs = [o for o in outs if o["ref"] in keep]
    for arm in ARMS:
        cs = [r["data"] for r in cands if r["data"]["arm"] == arm]
        inc = [c for c in cs if c["arm_status"] == "included"]
        row = {"candidates": len(cs), "included": len(inc), "excluded_by_filter": sum(1 for c in cs if c["arm_status"] == "excluded_by_rug_filter"),
               "excluded_unclassified": sum(1 for c in cs if c["arm_status"] == "excluded_unclassified"), "feeding_possible_mooner": sum(1 for c in cs if c["feeds_possible_mooner"])}
        for h in v13cfg()["mooner"]["horizons_h"]:
            o = [x for x in outs if x["arm"] == arm and x["horizon_h"] == h and x.get("coverage_ok")]
            k = sum(x["hit_2x"] for x in o); lo, hi = wilson(k, len(o))
            row[f"{h}h"] = {"n": len(o), "hit_2x": k, "rate": round(k / len(o), 3) if o else None, "ci95": [None if lo is None else round(lo, 3), None if hi is None else round(hi, 3)],
                            "median_ret_end": median([x["ret_end"] for x in o]), "drained_seen": sum(x.get("drained_or_dead_pool_seen", 0) for x in o)}
        res[arm] = row
    ctrl = {}
    pw = Ledger("prepump_watch")
    for h in v13cfg()["mooner"]["horizons_h"]:
        o = [r["data"] for r in pw.rows("outcome") if r["data"].get("of") == "control" and r["data"]["horizon_h"] == h and r["data"].get("coverage_ok")]
        k = sum(x["hit_2x"] for x in o); ctrl[f"{h}h"] = {"n": len(o), "hit_2x": k, "rate": round(k / len(o), 3) if o else None}
    res["controls_matched_existing"] = ctrl; return res

def md_section():
    s = summary(); sf = summary(True); rows = []
    for arm in ARMS:
        a = s[arm]; rows.append([arm, a["candidates"], a["included"], a["excluded_by_filter"], a["excluded_unclassified"], a["feeding_possible_mooner"], f"{a['6h']['hit_2x']}/{a['6h']['n']}", f"{a['24h']['hit_2x']}/{a['24h']['n']}", a["24h"]["median_ret_end"]])
    import scorecard as S
    try:
        g = launch_gate_progress()
        gate_line = (f"Launch gate (amendment A2, Mike approved 2026-11-10 10:15 PM PT): DRAFT-ONLY. "
                     f"Unique tiered-v1 ranked Possible Mooner picks in the accrual window: "
                     f"{g['unique_ranked_picks']} / {g['need']}"
                     + (f" ({g['remaining']} to go)" if g.get("remaining") else "")
                     + ". Goes live only if n reaches 90, the picks beat matched random after 3% each-way costs at 24h "
                       "(bootstrap 95% CI lower bounds > 0 on mean and median difference), AND Mike approves. "
                       "This section cannot post to the group.")
    except Exception as e:
        gate_line = f"Launch gate: DRAFT-ONLY (progress unavailable: {e}). Need 90 forward picks that beat matched random after costs, plus Mike's approval."
    return ("## 15. Possible-Mooner candidate arms: current vs rug-filtered (v13, paper-only)\n"
            "Momentum-only picks are TRACKING-ONLY (feed Possible Mooner: 0) until the Nov 14 report decides. Filtered = rf1_strict passed (hard requirement). n < 50 per arm = directional only for these arm tables.\n"
            + gate_line + "\n\n"
            + S.table(rows, ["Arm", "Candidates", "Included", "Excluded by filter", "Unclassified", "Feeding Possible Mooner", "2x in 6h (hit/n)", "2x in 24h (hit/n)", "Median 24h return"])
            + "\nFORWARD ONLY (flags after v13 registration): " + "; ".join(f"{arm}: included {sf[arm]['included']}, 6h 2x {sf[arm]['6h']['hit_2x']}/{sf[arm]['6h']['n']}" for arm in ARMS)
            + "\nFlags before registration are BACKFILL arms (the rug-filter class was recorded outcome-blind earlier; same outcome scorer).\n" + f"\nMatched controls (existing ledger): 6h {s['controls_matched_existing']['6h']}, 24h {s['controls_matched_existing']['24h']}\n")

def tick(score_now=True):
    n = build()
    return {"candidates_added": n, "outcomes_added": score() if score_now else 0}

if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "summary"
    if cmd == "tick": print(tick())
    else: print(json.dumps(summary(), indent=1, default=str))
