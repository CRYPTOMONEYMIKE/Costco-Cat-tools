#!/usr/bin/env python3
"""Suggestions 6, 8, 9, 12 (v13): group-alert ENGINE, DRY-RUN ONLY. PRIVATE, PAPER-ONLY.
 - Late-to-the-Party alert and Take-profit nudge alert: pick triggers from the existing ledgers, apply the pre-registered limits (v13_config.json `alerts`),
   render the group text, lint it, and log a `would_send` row in the append-only ledger `alerts`. NOTHING IS EVER SENT: there is no Telegram/X/Binance code in this module.
   Going live needs (1) Mike's approval of the draft + the pinned how-to, (2) `alerts.live=true` and `approved_by_mike_at` in v13_config.json (a NEW pre-registered version), (3) a delivery step that does not exist yet.
 - No trading-style alerts 12-6 AM PT: held, and expired if still stale at 6 AM (max_age_min_after_quiet).
 - Suggestion 9: the liquidity-drop warning (dumpwatch / rugwarn) stays PRIVATE. `GROUP_ALERT_KINDS` is the closed list of things that may ever be drafted for the group; test_v13 asserts the private kinds are not in it and that no module of this system can post.
 - Suggestion 12: weekly scorecard group post text is generated from the ledgers (wins, misses, sample sizes).
Group text rules: includes NFA + 'not affiliated with Costco'; the only links are costcocat.com and t.me/costcopussycat; factual wording, never calls anyone paid or a scammer."""
import sys, re
from common import *
from v13util import *

LED = lambda: Ledger("alerts")
GROUP_ALERT_KINDS = ("late_party", "takeprofit_nudge", "weekly_scorecard")
FOOTER = "Costco Cat ($CCAT) is not affiliated with Costco. NFA, not financial advice. Do your own research.\ncostcocat.com | t.me/costcopussycat"
BANNED = re.compile(r"(?i)\b(scam\w*|scammer\w*|paid|fraud\w*|stole\w*|steal\w*|pump and dump|pump-and-dump|rug ?pull\w*|guarantee\w*|sell now|buy now|safe|100x|financial advice:? (?:yes|buy))\b")
URL_RE = re.compile(r"(?i)\b(?:https?://\S+|(?:[a-z0-9-]+\.)+(?:com|net|org|io|xyz|app|fun|me|gg|co|so|ai|to)\b(?:/\S*)?|t\.me/\S+)")

def lint_group_text(text):
    """Returns list of problems ([] = ok)."""
    bad = []
    if "NFA" not in text: bad.append("missing NFA")
    if "not affiliated with Costco" not in text: bad.append("missing 'not affiliated with Costco'")
    for m in BANNED.finditer(text): bad.append(f"banned wording: {m.group(0)}")
    allowed = set(v13cfg()["alerts"]["group_links"])
    for m in URL_RE.finditer(text):
        u = m.group(0).rstrip(".,)").lower()
        if u not in allowed: bad.append(f"link not allowed: {u}")
    return bad

# ------------------------------------------------------------------ evidence (computed from the ledgers, liquidity-verified only)
def _verified(rows, need_liq=True):
    return [x for x in rows if x.get("coverage_ok") and (x.get("last_liq") is not None or not need_liq)]

def late_party_stats():
    """Late-to-party outcomes for flags that meet the ALERT criteria (gain >= min_gain, liquidity >= min_liq at first sight) AND where pool liquidity was actually observed at the end of the window
    (price-only rows can be frozen prices of pools DexScreener could not measure, so they are excluded)."""
    c = v13cfg()["alerts"]["late_party"]; ok_ref = set()
    for r in Ledger("late_party").rows("flag"):
        f = r["data"].get("facts") or {}; g = f.get("pc_since_launch_pct", f.get("gain_pct")); lq = f.get("liq")
        if g is not None and g >= c["min_gain_pct"] and lq is not None and lq >= c["min_liq_usd"]: ok_ref.add(r["id"])
    oc = [r["data"] for r in Ledger("late_party").rows("outcome") if r["data"].get("ref") in ok_ref]; out = {}
    for h in (1, 6):
        allr = [x for x in oc if x["horizon_h"] == h and x.get("coverage_ok")]; v = _verified(allr)
        out[f"{h}h"] = {"n_all_covered": len(allr), "n": len(v), "fell50": sum(x["fell_50pct"] for x in v), "ended_lower": sum(x["ended_below_flag_price"] for x in v),
                        "median_ret_end_pct": None if not v else round(median([x["ret_end"] for x in v]) * 100, 1)}
    flags = Ledger("late_party").rows("flag"); out["flags_total"] = len(flags); out["flags_unique_coins"] = len({r["data"]["mint"] for r in flags}); return out

def takeprofit_stats(mult=3):
    oc = [r["data"] for r in Ledger("takeprofit").rows("outcome") if r["data"]["multiple"] == mult]; out = {}
    for h in (1, 6):
        v = _verified([x for x in oc if x["horizon_h"] == h])
        out[f"{h}h"] = {"n": len(v), "lower": sum(x["lower_at_end_than_nudge"] for x in v), "median_ret_end_pct": None if not v else round(median([x["ret_end"] for x in v]) * 100, 1),
                        "further_2x_vs_nudge": sum(1 for x in v if (x.get("peak_x") or 1) >= 2)}
    out["nudges_total"] = len([1 for r in Ledger("takeprofit").rows("nudge") if r["data"]["multiple"] == mult]); return out

# ------------------------------------------------------------------ rendering
def short(m): return m[:4] + "..." + m[-4:]
def late_party_text(c, stats=None):
    s = (stats or late_party_stats())["6h"]; f = c["facts"]
    ev = (f"Our tracking so far: {s['fell50']} of {s['n']} coins that were already up 100%+ when we first saw them, with pool liquidity still reported afterwards, "
          f"dropped 50% or more at some point within 6 hours (median 6h move {s['median_ret_end_pct']:+.0f}%). " if s["n"] and s["median_ret_end_pct"] is not None else "We do not have enough verified results yet. ")
    t = (f"⏰ Late to the Party check: {('$' + c['symbol'] + ' ') if c['symbol'] else ''}({short(c['mint'])})\n"
         f"It was already up {f['gain_pct']:.0f}% from launch when we first saw it, {f['age_min']:.0f} min after launch. Pool liquidity then: {money(f['liq'])}.\n"
         f"{ev}Small sample, and past results don't predict the next coin.\n"
         "This is a timing heads-up only. Some members prefer to wait for a reset or skip chasing a coin that has already run. Always check the exact CA yourself.\n"
         f"CA: {c['mint']}\n\n{FOOTER}")
    return t

def takeprofit_text(n, stats=None):
    s = (stats or takeprofit_stats(3))["1h"]; s6 = (stats or takeprofit_stats(3))["6h"]
    ev = (f"Our tracking so far: after a 3x milestone the price was lower one hour later in {s['lower']} of {s['n']} cases and lower six hours later in {s6['lower']} of {s6['n']}. " if s["n"] else "We do not have enough verified results yet. ")
    return (f"🎯 Milestone check: {('$' + n['symbol'] + ' ') if n['symbol'] else ''}({short(n['mint'])}) is {n['multiple']}x from the price we first logged ({n['first_seen_price']:.3g} → {n['entry_price_paper']:.3g}, {n['hours_since_first_seen']:.1f}h later). Liquidity {money(n['liq'])}.\n"
            f"{ev}Small sample, so treat it as context, not a rule.\n"
            "Some members consider taking their initial amount back out at milestones like this so the rest is a free roll. That is your call: this is education, not a signal.\n"
            f"CA: {n['mint']}\n\n{FOOTER}")

# ------------------------------------------------------------------ candidates + dry-run decisions
def _symbol(mint):
    try:
        r = db().execute("SELECT symbol FROM watch WHERE mint=?", (mint,)).fetchone(); return r["symbol"] if r and r["symbol"] else None
    except Exception: return None
def late_party_candidates(t=None):
    c = v13cfg()["alerts"]["late_party"]; t = t or now(); out = []
    for r in Ledger("late_party").rows("flag"):
        d = r["data"]; trig = d["trigger"].split("|")[0]; f = d.get("facts") or {}
        if trig not in c["triggers"] or t - d["t0_unix"] > 6 * 3600: continue
        gain = f.get("pc_since_launch_pct", f.get("gain_pct")); liq = f.get("liq")
        if gain is None or gain < c["min_gain_pct"] or (c["require_liquidity_data"] and liq is None) or (liq or 0) < c["min_liq_usd"]: continue
        out.append({"kind": "late_party", "id": r["id"], "mint": d["mint"], "symbol": d.get("symbol") or f.get("symbol") or _symbol(d["mint"]), "t0_unix": d["t0_unix"],
                    "facts": {"gain_pct": gain, "age_min": f.get("age_min") or f.get("pair_age_h", 0) * 60 or 0, "liq": liq}})
    return out

def takeprofit_candidates(t=None):
    c = v13cfg()["alerts"]["takeprofit"]; out = []; t_ref = t or now()
    for r in Ledger("takeprofit").rows("nudge"):
        d = r["data"]
        if d["multiple"] not in c["multiples"] or (d.get("liq") or 0) < c["min_liq_usd"] or t_ref - d["t0_unix"] > 6 * 3600: continue
        out.append({"kind": "takeprofit_nudge", "id": r["id"], "mint": d["mint"], "symbol": d.get("symbol"), "t0_unix": d["t0_unix"], "n": d})
    return out

def decide(cand, state, t=None):
    """Pure decision. state = {'sent_today': {kind: n}, 'last_sent': {kind: ts}} for would-send rows. Returns (status, reason)."""
    cfg = v13cfg(); a = cfg["alerts"]; t = t or now(); kcfg = a["late_party" if cand["kind"] == "late_party" else "takeprofit"]
    age_min = (t - cand["t0_unix"]) / 60
    max_age = kcfg.get("max_flag_age_min") or kcfg.get("max_nudge_age_min")
    if in_quiet(t, cfg):
        return "held_quiet_hours", "12-6 AM PT: no trading alerts; re-checked after 6 AM"
    if in_quiet(cand["t0_unix"], cfg):                   # triggered during quiet hours: only valid for max_age_min_after_quiet after 6 AM, else expired
        six = datetime.datetime.fromtimestamp(t, TZ).replace(hour=a["quiet_hours_pt"][1], minute=0, second=0, microsecond=0).timestamp()
        if t - six > a["max_age_min_after_quiet"] * 60: return "expired", "triggered in quiet hours and stale after 6 AM"
    elif age_min > max_age: return "expired", f"older than {max_age} min"
    if state["sent_today"].get(cand["kind"], 0) >= kcfg["max_per_day"]: return "rate_limited", "daily cap"
    if t - state["last_sent"].get(cand["kind"], 0) < kcfg["min_gap_min"] * 60: return "rate_limited", "minimum gap"
    return "would_send", "ok"

def _state(led, t):
    day0 = datetime.datetime.fromtimestamp(t, TZ).replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
    st = {"sent_today": {}, "last_sent": {}}
    for r in led.rows("would_send"):
        k = r["data"]["kind"]
        if r["ts_unix"] >= day0: st["sent_today"][k] = st["sent_today"].get(k, 0) + 1
        st["last_sent"][k] = max(st["last_sent"].get(k, 0), r["ts_unix"])
    return st

def process(t=None):
    """One dry-run pass. Appends `would_send` (text + lint) or one `skipped` row per candidate. Returns counts. Never sends anything."""
    t = t or now(); led = LED(); cfg = v13cfg(); counts = {}
    ls = late_party_stats(); ts = takeprofit_stats(3); st = _state(led, t)
    cands = sorted(late_party_candidates(t) + takeprofit_candidates(t), key=lambda c: c["t0_unix"])
    for c in cands:
        rid = f"{c['kind']}|{c['id']}"
        if led.has("would_send", rid) or led.has("skipped", rid): continue
        status, why = decide(c, st, t)
        if status == "held_quiet_hours": counts[status] = counts.get(status, 0) + 1; continue          # not final: re-evaluated after 6 AM
        if status == "would_send":
            text = late_party_text(c, ls) if c["kind"] == "late_party" else takeprofit_text(c["n"], ts); problems = lint_group_text(text)
            if problems: led.append("skipped", rid, {"kind": c["kind"], "mint": c["mint"], "status": "lint_failed", "problems": problems}, ts=t); counts["lint_failed"] = counts.get("lint_failed", 0) + 1; continue
            led.append("would_send", rid, {"kind": c["kind"], "mint": c["mint"], "trigger_ts": iso(c["t0_unix"]), "text": text, "dry_run": True, "live": cfg["alerts"]["live"],
                                         "note": "DRY RUN. Never sent: no delivery transport exists and live=false."}, ts=t)
            st["sent_today"][c["kind"]] = st["sent_today"].get(c["kind"], 0) + 1; st["last_sent"][c["kind"]] = t
        else:
            led.append("skipped", rid, {"kind": c["kind"], "mint": c["mint"], "status": status, "why": why}, ts=t)
        counts[status] = counts.get(status, 0) + 1
    return counts

def deliver(*_a, **_k):
    """There is deliberately no sender. Live delivery is a separate, approved step (Mike approves draft + pinned how-to first)."""
    raise RuntimeError("alerts are dry-run only; live delivery is not built and not approved")

# ------------------------------------------------------------------ weekly scorecard group post (suggestion 12)
def takeprofit_example_nudge():
    """A typical real 3x nudge for draft examples: liquidity-verified, in the usual memecoin pool range (not a $1M+ outlier)."""
    rows = [r["data"] for r in Ledger("takeprofit").rows("nudge")
            if r["data"].get("multiple") == 3 and r["data"].get("liq") is not None and r["data"]["liq"] >= 5000]
    typ = [r for r in rows if 5000 <= r["liq"] <= 150000] or rows
    if not typ:
        return {"symbol": "SYMBOL", "mint": "<MINT>", "multiple": 3, "first_seen_price": 1e-5, "entry_price_paper": 3e-5, "hours_since_first_seen": 1.5, "liq": 9000}
    typ = sorted(typ, key=lambda r: r["liq"])
    return typ[len(typ) // 2]

def weekly_scorecard_text(t=None):
    """Group-facing weekly post. The early-momentum / Possible-Mooner test stays out of this text until the Nov 14 report."""
    t = t or now(); wk = wk_label(t)
    ls = late_party_stats(); tp = takeprofit_stats(3)
    import caller_early; ce = caller_early.report()
    text = (f"📊 Weekly scorecard, {wk} (paper tracking, nothing traded)\n"
            "We publish what we tested, the wins AND the misses, and how few cases each number rests on.\n\n"
            f"❌ Missed / not good enough:\n• Late-to-the-Party: of {ls['6h']['n']} coins already up 100%+ at first sight (pool liquidity still reported afterwards), {ls['6h']['fell50']} dropped 50%+ within 6h. That is context, not a promise, and {ls['6h']['n'] - ls['6h']['fell50']} did not drop that far.\n"
            f"• Take-profit milestones (3x): lower after 1h in {tp['1h']['lower']} of {tp['1h']['n']}; the other {tp['1h']['n'] - tp['1h']['lower']} kept going or held.\n"
            f"• Early callers: {ce['callers_positive']} of {ce['callers_scored']} tracked callers have the 10+ early calls we need before calling anyone an early caller (early calls found so far: {ce['early_calls_total']} of {ce['posts_scored']} posts).\n\n"
            "⏳ Too early to say: anything with fewer than 50 cases. Every row is timestamped and append-only, so past results can't be edited.\n\n"
            f"{FOOTER}")
    return text

def md_section():
    ls = late_party_stats(); tp = takeprofit_stats(3); log = LED(); ws = log.rows("would_send"); sk = log.rows("skipped")
    return ("## 17. Group-alert dry run (v13) - NOTHING SENT\n"
            f"Would-send rows (dry run): {len(ws)} ({collections_count(ws)}), skipped: {len(sk)}. Live: {v13cfg()['alerts']['live']}. Late-to-the-Party evidence (liquidity-verified outcomes only): 1h {ls['1h']}, 6h {ls['6h']}. "
            f"Take-profit 3x evidence: 1h {tp['1h']}, 6h {tp['6h']}.\n")
def collections_count(rows):
    c = {}
    for r in rows: c[r["data"]["kind"]] = c.get(r["data"]["kind"], 0) + 1
    return c

def tick(score=True):
    return process() if score else {}

if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "stats"
    if cmd == "process": print(process())
    elif cmd == "weekly": print(weekly_scorecard_text())
    else: print(json.dumps({"late_party": late_party_stats(), "takeprofit3x": takeprofit_stats(3), "candidates": {"late_party": len(late_party_candidates()), "takeprofit": len(takeprofit_candidates())}}, indent=1))
