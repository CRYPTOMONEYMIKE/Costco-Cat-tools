#!/usr/bin/env python3
"""'Bring a Cat' referral verification + cost tracking.  READ-ONLY everywhere. Sibling of verify_winners.py (reuses its read-only Solana RPC helpers).

For every join recorded by the group bot (referrals.json) it decides, from public on-chain history only:
  REFERRER  holds >= min_referrer_ccat now (rule 2).
  REFERRED  wallet linked + proof ok (prize_wallets.json), held <= dust CCAT when they joined (new to CCAT), then held >= min_referred_ccat
            continuously for hold_days (rule 1; any dip under the minimum restarts the clock, rebuilt from full balance history).
  CAP       at most monthly_cap_per_referrer credited referrals per referrer per calendar month (PT) (rule 3).
  DIRECT    only the person whose link was used is credited, never anyone above them (rule 4).
  FLAGS     same wallet, direct SOL/CCAT funding between referrer and referred wallets, returning member, self-referral -> never auto-credited.
Statuses: CREDITED (ready for Mike's approval) | PENDING (hold clock running / wallet or proof missing) | OVER_CAP | FLAGGED | REJECTED | UNKNOWN (RPC failed).
Nothing is paid or sent here. Mike approves every reward and sends it himself. Never signs, never reads keys or seed phrases.

Usage (from /workspace/telegram):
  python3 -m predict_bot.verify_referrals               full report (chain lookups for joins that need them), appends an ROI snapshot
  python3 -m predict_bot.verify_referrals --offline     skip chain lookups (statuses UNKNOWN where chain data is needed)
  python3 -m predict_bot.verify_referrals --daily       short one-screen status + review verdict (gate: prints EMPTY when nothing to do)
  python3 -m predict_bot.verify_referrals issue <referrer_uid> <title|allowlist|nft|rare_nft> <YYYY-MM> [note]   log a reward Mike approved and sent
Files: referrals.json (bot), referral_config.json, prize_wallets.json (wallet per TG id), referral_rewards.jsonl (issued rewards),
       referral_roi.jsonl (snapshots for the daily check), predict_bot/reports/referrals_<YYYY-MM>.md
"""
import datetime, json, os, sys, time
from zoneinfo import ZoneInfo
try:
    from . import verify_winners as vw
except ImportError:
    import verify_winners as vw

TG = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CFG = os.path.join(TG, "referral_config.json")
DATA = os.path.join(TG, "referrals.json")
REWARDS = os.path.join(TG, "referral_rewards.jsonl")
ROI = os.path.join(TG, "referral_roi.jsonl")
REPORTS = os.path.join(TG, "predict_bot", "reports")
PT = ZoneInfo("America/Vancouver")
DAY = 86400

def month_key(ts): return datetime.datetime.fromtimestamp(ts, PT).strftime("%Y-%m")
def fmt(ts): return datetime.datetime.fromtimestamp(ts, PT).strftime("%a %b %-d, %-I:%M %p PT")
def jload(p, default):
    try: return json.load(open(p))
    except Exception: return default
def jlines(p):
    out = []
    if os.path.exists(p):
        for l in open(p):
            try: out.append(json.loads(l))
            except Exception: pass
    return out

# ---------------- chain access (replaceable in tests) ----------------
class Chain:
    """Read-only on-chain lookups. Tests pass a fake with the same three methods."""
    def balance_now(self, wallet):
        accs = vw.ccat_accounts(wallet)
        return None if accs is None else sum(b for _, b in accs)
    def history(self, wallet, since_ts, now):
        """Returns (events [(blockTime, delta)], balance_now, complete) for CCAT in this wallet since since_ts, or None on RPC failure."""
        h = vw.balance_history(wallet, since_ts, now)
        if not h.get("ok"): return None
        return [(bt, d) for bt, d, _ in h["events"] if bt >= since_ts], h["now"], h["complete"]
    def funding_links(self, a, b, since_ts):
        links, comp = vw.direct_funding_links(a, b, since_ts)
        return links

def hold_analysis(events, bal_now, join_ts, now, min_ccat, dust):
    """From CCAT balance deltas after join_ts and today's balance, rebuild the balance timeline.
    Returns dict: bal_at_join, first_qualifying_ts, streak_start (start of the current unbroken >= min stretch, or None), held_days."""
    ev = sorted(events)
    bal_at_join = bal_now - sum(d for _, d in ev)
    bal = bal_at_join
    first_q = None; streak = None
    if bal >= min_ccat: streak = join_ts; first_q = join_ts
    for t, d in ev:
        was = bal >= min_ccat
        bal += d
        now_ok = bal >= min_ccat
        if now_ok and not was: streak = t; first_q = first_q or t
        if was and not now_ok: streak = None
    held = (now - streak) / DAY if streak else 0.0
    return {"bal_at_join": bal_at_join, "first_qualifying_ts": first_q, "streak_start": streak, "held_days": held, "bal_now": bal}

def evaluate(uid, j, cfg, wallets, chain, now, offline=False, joined_by_wallet=None):
    """One referral (joiner uid -> record j). Returns a report dict with status + reasons."""
    min_r, min_n, hold = cfg["min_referrer_ccat"], cfg["min_referred_ccat"], cfg["hold_days"]
    ref = str(j["referrer"]); r = {"referred": uid, "referrer": ref, "joined": j["ts"], "joined_pt": fmt(j["ts"]), "checks": {}, "flags": [], "status": None}
    if j.get("rejected"):
        r["status"] = "REJECTED"; r["checks"]["join"] = j["rejected"]; return r
    rw, nw = wallets.get(ref) or {}, wallets.get(str(uid)) or {}
    rwallet, nwallet = rw.get("wallet"), nw.get("wallet")
    r["referrer_wallet"], r["referred_wallet"] = rwallet, nwallet
    if not nwallet or not rwallet:
        r["status"] = "PENDING"
        r["checks"]["wallets"] = "MISSING: " + ", ".join(n for n, w in (("referrer", rwallet), ("referred", nwallet)) if not w) + " wallet not linked yet"
        return r
    if nwallet == rwallet:
        r["status"] = "FLAGGED"; r["flags"].append("referrer and referred use the same wallet"); return r
    if joined_by_wallet and len(joined_by_wallet.get(nwallet, [])) > 1:
        r["status"] = "FLAGGED"; r["flags"].append("same wallet linked by another Telegram account"); return r
    proofs_ok = rw.get("proof") == "ok" and nw.get("proof") == "ok"
    r["checks"]["wallet proof"] = "ok" if proofs_ok else "PENDING (needs ownership proof on both wallets)"
    if offline:
        r["status"] = "UNKNOWN"; r["checks"]["chain"] = "skipped (offline)"; return r
    rb = chain.balance_now(rwallet)
    if rb is None: r["status"] = "UNKNOWN"; r["checks"]["referrer holding"] = "RPC failed"; return r
    r["checks"]["referrer holding"] = f"{rb:,.0f} CCAT now (needs {min_r:,})" + ("" if rb >= min_r else "  FAIL")
    h = chain.history(nwallet, j["ts"], now)
    if h is None: r["status"] = "UNKNOWN"; r["checks"]["referred history"] = "RPC failed"; return r
    events, bal_now, complete = h
    a = hold_analysis(events, bal_now, j["ts"], now, min_n, cfg.get("dust_ccat", 1000))
    r["bal_at_join"], r["held_days"] = a["bal_at_join"], round(a["held_days"], 2)
    r["checks"]["new to CCAT"] = f"{a['bal_at_join']:,.0f} CCAT when they joined" + ("" if a["bal_at_join"] <= cfg.get("dust_ccat", 1000) else "  FAIL (already held CCAT)")
    r["checks"]["hold"] = (f"{a['held_days']:.1f} of {hold} days at >= {min_n:,} CCAT" if a["streak_start"] else "not at the minimum right now (clock not running or was reset)")
    if not complete: r["flags"].append("on-chain history incomplete, recheck")
    links = chain.funding_links(rwallet, nwallet, j["ts"] - 30 * DAY)
    if links: r["flags"].append("direct SOL/CCAT transfer between referrer and referred wallets")
    if rb < min_r: r["status"] = "REJECTED"; r["reason"] = "referrer under the minimum CCAT"
    elif a["bal_at_join"] > cfg.get("dust_ccat", 1000): r["status"] = "REJECTED"; r["reason"] = "referred wallet already held CCAT before joining"
    elif links: r["status"] = "FLAGGED"
    elif not a["streak_start"] or a["held_days"] < hold: r["status"] = "PENDING"
    elif not complete or not proofs_ok: r["status"] = "PENDING"
    else:
        r["status"] = "CREDITED"; r["qualified_ts"] = a["streak_start"] + hold * DAY
    if r["status"] == "PENDING" and a["streak_start"]: r["qualifies_at"] = fmt(a["streak_start"] + hold * DAY)
    if r["status"] == "PENDING" and a["streak_start"] and a["held_days"] >= hold: r.setdefault("qualified_ts", a["streak_start"] + hold * DAY)
    return r

def apply_cap(reports, cap):
    """Per referrer, per calendar month of qualification: first `cap` credited, the rest OVER_CAP."""
    seen = {}
    for r in sorted([x for x in reports if x["status"] == "CREDITED"], key=lambda x: (x["qualified_ts"], x["referred"])):
        k = (r["referrer"], month_key(r["qualified_ts"])); seen[k] = seen.get(k, 0) + 1
        r["month"] = k[1]
        if seen[k] > cap: r["status"] = "OVER_CAP"
    return reports

def tier_for(cfg, n):
    best = None
    for t in cfg["tiers"]:
        if n >= t["min_credited"]: best = t
    return best

def plan_rewards(cfg, reports, issued):
    """Proposed reward per referrer per month (highest tier reached, one per month) under the hard monthly budget.
    issued = list of reward records already given. Returns (plan, deferred)."""
    b = cfg["budget"]
    by = {}
    for r in reports:
        if r["status"] == "CREDITED": by.setdefault(r["month"], {}).setdefault(r["referrer"], []).append(r)
    plan, deferred = [], []
    for month in sorted(by):
        used = {"nft": 0, "rare_nft": 0, "allowlist": 0}
        for i in issued:
            if i.get("month") == month and i.get("reward") in used: used[i["reward"]] += 1
        have = {(i["referrer"], i["month"]) for i in issued}
        counts = {u: len(v) for u, v in by[month].items()}
        ranked = sorted(counts, key=lambda u: (-counts[u], min(x["qualified_ts"] for x in by[month][u])))
        for u in ranked:
            if (str(u), month) in have: continue
            t = tier_for(cfg, counts[u])
            if not t: continue
            item = {"referrer": u, "month": month, "credited": counts[u], "reward": t["reward"], "label": t["label"]}
            caps = {"nft": b["max_nft_per_month"], "allowlist": b["max_allowlist_spots_per_month"]}
            if t["reward"] in caps and used[t["reward"]] >= caps[t["reward"]]:
                item["why_deferred"] = f"monthly cap of {caps[t['reward']]} {t['reward']} reached"; deferred.append(item); continue
            if t["reward"] in used: used[t["reward"]] += 1
            plan.append(item)
        tr = cfg.get("top_referrer")
        if tr and ranked and counts[ranked[0]] >= tr["min_credited"] and (str(ranked[0]), month) not in {(i["referrer"], i["month"]) for i in issued if i["reward"] == "rare_nft"}:
            if used["rare_nft"] < b["max_rare_nft_per_month"]:
                plan.append({"referrer": ranked[0], "month": month, "credited": counts[ranked[0]], "reward": "rare_nft", "label": tr["label"]}); used["rare_nft"] += 1
            else:
                deferred.append({"referrer": ranked[0], "month": month, "reward": "rare_nft", "why_deferred": "monthly rare NFT cap reached"})
    return plan, deferred

def snapshot(cfg, joins, reports, issued, now):
    b = cfg["budget"]; roi = cfg["roi"]
    nft = sum(1 for i in issued if i["reward"] == "nft"); rare = sum(1 for i in issued if i["reward"] == "rare_nft")
    allow = sum(1 for i in issued if i["reward"] == "allowlist"); title = sum(1 for i in issued if i["reward"] == "title")
    retained = sum(1 for r in reports if r["status"] in ("CREDITED", "OVER_CAP"))
    nv, rv = b.get("nft_value_usd"), b.get("rare_nft_value_usd") if b.get("rare_nft_value_usd") is not None else b.get("nft_value_usd")
    cost = None if nv is None else round(nft * nv + rare * (rv or 0), 2)
    equiv = nft + rare
    s = {"ts": int(now), "ts_pt": fmt(now), "launched_at": cfg.get("launched_at"),
         "link_joins": len([j for j in joins.values() if not j.get("rejected")]), "rejected_joins": len([j for j in joins.values() if j.get("rejected")]),
         "wallets_linked_referred": len([r for r in reports if r.get("referred_wallet")]),
         "pending": sum(1 for r in reports if r["status"] == "PENDING"), "flagged": sum(1 for r in reports if r["status"] == "FLAGGED"),
         "retained_holders": retained, "credited_ready": sum(1 for r in reports if r["status"] == "CREDITED"), "over_cap": sum(1 for r in reports if r["status"] == "OVER_CAP"),
         "rewards_issued": {"title": title, "allowlist": allow, "nft": nft, "rare_nft": rare},
         "nft_equiv_issued": equiv, "est_reward_cost_usd": cost,
         "cost_per_retained_usd": (None if cost is None or not retained else round(cost / retained, 2)),
         "nft_equiv_per_retained": (None if not retained else round(equiv / retained, 3))}
    s["verdict"], s["verdict_why"] = review(cfg, s, now)
    return s

def review(cfg, s, now):
    """KEEP / ADJUST / STOP rule. Hard stops can fire any day; the day-14 and day-30 reviews are the planned checkpoints."""
    roi, b = cfg["roi"], cfg["budget"]
    la = cfg.get("launched_at")
    if not la: return "NOT LAUNCHED", "no launch time set"
    day = (now - la) / DAY
    if s["nft_equiv_issued"] > (b["max_nft_per_month"] + b["max_rare_nft_per_month"]) * max(1, int(day // 30) + 1):
        return "STOP", "NFT rewards issued above the hard monthly budget"
    if s["rewards_issued"]["nft"] + s["rewards_issued"]["rare_nft"] and s["retained_holders"] == 0:
        return "STOP", "NFT rewards issued with no retained holders"
    if s["cost_per_retained_usd"] is not None and s["cost_per_retained_usd"] > roi["max_cost_per_retained_usd"]:
        return "STOP", f"cost per retained holder ${s['cost_per_retained_usd']} is above the ${roi['max_cost_per_retained_usd']} limit"
    if s["nft_equiv_per_retained"] is not None and s["nft_equiv_per_retained"] > roi["max_nft_equiv_per_retained"]:
        return "STOP", f"{s['nft_equiv_per_retained']} NFTs per retained holder is above the {roi['max_nft_equiv_per_retained']} limit"
    d1, d2 = roi["review_day_1"], roi["review_day_2"]
    if day < d1: return "TOO EARLY", f"day {day:.0f}; first review at day {d1}"
    if day < d2:
        if s["link_joins"] < roi["min_link_joins_by_day_1"]: return "STOP", f"day {day:.0f}: only {s['link_joins']} joins through links (needs {roi['min_link_joins_by_day_1']}); end the promotion, no rewards owed"
        if s["retained_holders"] >= 1: return "KEEP", f"day {day:.0f}: {s['retained_holders']} retained holder(s), cost within limits"
        return "ADJUST", f"day {day:.0f}: {s['link_joins']} joins but no one has completed the hold yet; promote the link harder and recheck at day {d2}"
    if s["retained_holders"] >= roi["min_retained_for_keep_by_day_2"]: return "KEEP", f"day {day:.0f}: {s['retained_holders']} retained holders, cost within limits"
    if s["retained_holders"] >= 1: return "ADJUST", f"day {day:.0f}: only {s['retained_holders']} retained; change the pitch or rewards, don't scale up"
    return "STOP", f"day {day:.0f}: no retained holders after {d2} days; end the program"

def run(now=None, offline=False, chain=None, cfg=None, data_d=None, wallets=None, issued=None, write=True):
    now = now or time.time(); chain = chain or Chain()
    cfg = cfg or jload(CFG, {}); data_d = data_d if data_d is not None else jload(DATA, {"joins": {}})
    wallets = wallets if wallets is not None else {k: v for k, v in jload(vw.WALLETS, {}).items() if not k.startswith("_")}
    issued = issued if issued is not None else jlines(REWARDS)
    joins = data_d.get("joins", {})
    by_wallet = {}
    for u, w in wallets.items():
        if w.get("wallet"): by_wallet.setdefault(w["wallet"], []).append(u)
    reports = [evaluate(u, j, cfg, wallets, chain, now, offline, by_wallet) for u, j in sorted(joins.items(), key=lambda x: x[1]["ts"])]
    apply_cap(reports, cfg["monthly_cap_per_referrer"])
    plan, deferred = plan_rewards(cfg, reports, issued)
    snap = snapshot(cfg, joins, reports, issued, now)
    if write:
        os.makedirs(REPORTS, exist_ok=True)
        with open(ROI, "a") as f: f.write(json.dumps(snap) + "\n")
    return reports, plan, deferred, snap

def render(reports, plan, deferred, snap):
    L = ["# Bring a Cat referral report", f"Run: {snap['ts_pt']}  |  verdict: **{snap['verdict']}** ({snap['verdict_why']})", "",
         f"- Joins through links: {snap['link_joins']} (rejected: {snap['rejected_joins']})",
         f"- Retained holders (held the full period): {snap['retained_holders']}  |  pending: {snap['pending']}  |  flagged: {snap['flagged']}  |  over cap: {snap['over_cap']}",
         f"- Rewards issued: {snap['rewards_issued']}  |  NFT equivalents: {snap['nft_equiv_issued']}  |  est. cost: {snap['est_reward_cost_usd']}  |  cost per retained holder: {snap['cost_per_retained_usd']}", "", "## Referrals"]
    for r in reports:
        L.append(f"### referred {r['referred']} via {r['referrer']} (joined {r['joined_pt']}): **{r['status']}**")
        L += [f"- {k}: {v}" for k, v in r["checks"].items()] + [f"- FLAG: {f}" for f in r["flags"]]
        if r.get("qualifies_at"): L.append(f"- qualifies at: {r['qualifies_at']}")
    L += ["", "## Proposed rewards (Mike approves and sends; nothing is automatic)"]
    L += [f"- referrer {p['referrer']} {p['month']}: {p['label']} ({p['credited']} credited)" for p in plan] or ["- none due"]
    if deferred: L += ["", "## Deferred by the monthly budget"] + [f"- referrer {p['referrer']} {p['month']}: {p['reward']} ({p['why_deferred']})" for p in deferred]
    return "\n".join(L) + "\n"

def main(argv):
    if argv and argv[0] == "issue":
        if len(argv) < 4: print(__doc__); return 2
        cfg = jload(CFG, {}); reward = argv[2]
        if reward not in ("title", "allowlist", "nft", "rare_nft"): print("reward must be title|allowlist|nft|rare_nft"); return 2
        b = cfg["budget"]; month = argv[3]; iss = jlines(REWARDS)
        caps = {"nft": b["max_nft_per_month"], "rare_nft": b["max_rare_nft_per_month"], "allowlist": b["max_allowlist_spots_per_month"]}
        if reward in caps and sum(1 for i in iss if i["month"] == month and i["reward"] == reward) >= caps[reward]:
            print(f"REFUSED: monthly cap of {caps[reward]} {reward} already issued for {month}"); return 1
        rec = {"ts": int(time.time()), "referrer": argv[1], "reward": reward, "month": month, "note": " ".join(argv[4:])}
        open(REWARDS, "a").write(json.dumps(rec) + "\n"); print("logged:", rec); return 0
    offline = "--offline" in argv
    data_d = jload(DATA, {"joins": {}})
    if "--daily" in argv and not data_d.get("joins"):
        cfg = jload(CFG, {}); la = cfg.get("launched_at"); run()      # still writes a zero snapshot for the daily check
        print("EMPTY" + (f" (no joins yet; day {(time.time()-la)/DAY:.0f})" if la else " (not launched)")); return 0
    reports, plan, deferred, snap = run(offline=offline)
    txt = render(reports, plan, deferred, snap)
    if "--daily" in argv:
        print(f"{snap['verdict']}: {snap['verdict_why']} | joins {snap['link_joins']}, retained {snap['retained_holders']}, pending {snap['pending']}, flagged {snap['flagged']}, "
              f"rewards {snap['rewards_issued']}, cost/retained {snap['cost_per_retained_usd']}")
        if plan: print("DUE for Mike's approval:", "; ".join(f"{p['referrer']}:{p['reward']}" for p in plan))
        return 0
    os.makedirs(REPORTS, exist_ok=True)
    path = os.path.join(REPORTS, f"referrals_{month_key(time.time())}.md"); open(path, "w").write(txt)
    print(txt); print("saved:", path); return 0

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
