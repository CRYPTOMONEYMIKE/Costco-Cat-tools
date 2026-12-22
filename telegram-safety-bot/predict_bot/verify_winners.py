#!/usr/bin/env python3
"""Winner verification report for the CCAT points-only prediction game.  DRAFT TOOL, read-only everywhere.

Produces a per-winner report for one contest week (Monday 00:00 -> next Monday 00:00 Pacific):
  1. Weekly board (points earned from markets resolved that week; ties -> earliest prediction) + all-time board.
  2. +10% holder bonus on the weekly score if the linked wallet held >= minimum CCAT for the whole week.
  3. Holding check: CCAT balance at payout time AND at a random earlier snapshot that week (reconstructed from
     on-chain token-balance history). Under the minimum at either = skipped, prize passes to the next person.
  4. Anti multi-account: distinct wallet per winner; direct funding links between candidate wallets (SOL or CCAT);
     wallet-ownership proof (tiny self-transfer carrying a code, or the code posted) -- checked, never requested as keys;
     Telegram: in the group 7+ days, has a username, real chat history (messages that are not prediction commands);
     near-identical prediction timing between accounts.
  5. Status per candidate: ELIGIBLE (pending Mike's approval) / FLAGGED (Mike reviews) / SKIPPED / UNKNOWN (missing data).
Nothing is paid out here. Mike approves every payout and sends every prize himself.

SAFETY: read-only. Opens the prediction DB read-only, reads local bot logs, and calls only Solana READ RPC methods
(getTokenAccountsByOwner, getSignaturesForAddress, getTransaction). Never signs, never sends, never reads private
keys or seed phrases, never posts to Telegram.

Usage (from /workspace/telegram):
  python3 -m predict_bot.verify_winners                         # last completed week, top 3 + next 5 backups
  python3 -m predict_bot.verify_winners --week 2026-11-30        # the week starting that Monday
  python3 -m predict_bot.verify_winners --current                # the week in progress (preview)
  python3 -m predict_bot.verify_winners --min-ccat 100000        # override minimum (default: config prize_min_ccat, TBD)
  python3 -m predict_bot.verify_winners --offline                # skip all chain lookups
  python3 -m predict_bot.verify_winners --tg-live                # also read-only getChatMember for username/status
Inputs (optional, maintained by hand):
  predict_bot/prize_wallets.json   {"123456789": {"wallet": "<solana address>", "proof": "pending|ok|failed", "note": ""}}
  predict_bot/config.json          "prize_min_ccat": null (TBD by Mike)
Outputs:
  predict_bot/reports/winners_<monday>.md and .json ; random snapshot times in predict_bot/reports/snapshots.json
"""
import argparse, datetime, hashlib, json, os, re, sqlite3, sys, time, urllib.request
from zoneinfo import ZoneInfo

HERE = os.path.dirname(os.path.abspath(__file__))
PT = ZoneInfo("America/Vancouver")
DB = os.path.join(HERE, "data", "predict.db")
CFG = os.path.join(HERE, "config.json")
WALLETS = os.path.join(HERE, "prize_wallets.json")
REPORTS = os.path.join(HERE, "reports")
SNAPSHOTS = os.path.join(REPORTS, "snapshots.json")
TG_DIR = os.path.dirname(HERE)
ACTIONS = os.path.join(TG_DIR, "actions.log")
RECENT = os.path.join(TG_DIR, "recent.jsonl")
CCAT_MINT = "EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH"
RPCS = ["https://api.mainnet-beta.solana.com", "https://solana-rpc.publicnode.com"]
READ_METHODS = {"getTokenAccountsByOwner", "getSignaturesForAddress", "getTransaction", "getAccountInfo"}
PREDICT_CMDS = re.compile(r"(?i)^/(predicthelp|markets|market|predict|mypoints|dailypoints|predictors|predictweek|predictall)\b")
HOLDER_BONUS = 0.10
MIN_GROUP_DAYS = 7
TIMING_WINDOW_S = 120          # two accounts predicting the same market within this many seconds...
TIMING_MIN_MATCHES = 3         # ...this many times (same option) = flag
TOP_N = 3
BACKUPS = 5

def fmt(ts): return datetime.datetime.fromtimestamp(ts, PT).strftime("%a %b %-d, %-I:%M %p PT")
def day(ts): return datetime.datetime.fromtimestamp(ts, PT).strftime("%b %-d")

def week_bounds(ts, weeks_back=0):
    d = datetime.datetime.fromtimestamp(ts, PT)
    mon = (d - datetime.timedelta(days=d.weekday())).replace(hour=0, minute=0, second=0, microsecond=0) - datetime.timedelta(weeks=weeks_back)
    return int(mon.timestamp()), int((mon + datetime.timedelta(weeks=1)).timestamp())

# ---------------- prediction DB (read-only) ----------------
def db_open():
    return sqlite3.connect(f"file:{DB}?mode=ro", uri=True)

def period_board(db, s, e):
    rows = db.execute("""
      SELECT b.uid, u.name, SUM(COALESCE(b.payout,0) - b.amount) pts, MIN(b.ts) first_ts,
             COUNT(DISTINCT b.market_id) settled,
             COUNT(DISTINCT CASE WHEN b.payout > b.amount THEN b.market_id END) wins
      FROM bets b JOIN markets m ON m.id=b.market_id JOIN users u ON u.uid=b.uid
      WHERE m.status='resolved' AND m.resolved_at>=? AND m.resolved_at<? GROUP BY b.uid""", (s, e)).fetchall()
    out = [dict(uid=r[0], name=r[1], pts=r[2], first_ts=r[3], settled=r[4], wins=r[5]) for r in rows]
    out.sort(key=lambda r: (-r["pts"], r["first_ts"] or 0, r["uid"]))
    return out

def alltime_board(db):
    rows = db.execute("""
      SELECT u.uid, u.name,
        u.balance + COALESCE((SELECT SUM(b.amount) FROM bets b JOIN markets m ON m.id=b.market_id WHERE b.uid=u.uid AND m.status='open'),0)
          - COALESCE((SELECT SUM(delta) FROM ledger l WHERE l.uid=u.uid AND l.reason IN ('start_grant','daily_topup')),0) net,
        (SELECT MIN(ts) FROM bets b WHERE b.uid=u.uid) first_ts,
        (SELECT COUNT(DISTINCT b.market_id) FROM bets b JOIN markets m ON m.id=b.market_id WHERE b.uid=u.uid AND m.status='resolved') settled
      FROM users u""").fetchall()
    out = [dict(uid=r[0], name=r[1], pts=r[2], first_ts=r[3]) for r in rows if r[4] > 0]
    out.sort(key=lambda r: (-r["pts"], r["first_ts"] or 0, r["uid"]))
    return out

def week_predictions(db, s, e):
    """Every prediction placed in the week (for timing-similarity), and predictions on markets resolved in the week."""
    return [dict(uid=r[0], market=r[1], option=r[2], ts=r[3]) for r in
            db.execute("SELECT uid, market_id, option, ts FROM bets WHERE ts>=? AND ts<? ORDER BY ts", (s, e))]

# ---------------- random snapshot (chosen once per week, stored) ----------------
def snapshot_for(s, e):
    os.makedirs(REPORTS, exist_ok=True)
    snaps = json.load(open(SNAPSHOTS)) if os.path.exists(SNAPSHOTS) else {}
    key = datetime.datetime.fromtimestamp(s, PT).strftime("%Y-%m-%d")
    if key not in snaps:
        h = int(hashlib.sha256(f"ccat-predict-snapshot-{key}".encode()).hexdigest(), 16)
        snaps[key] = s + h % int((e - s) * 0.9)   # first 90% of the week, before Monday payout checks
        json.dump(snaps, open(SNAPSHOTS, "w"), indent=1)
    return snaps[key]

# ---------------- Telegram side (local logs, optional read-only getChatMember) ----------------
def tg_join_times():
    joins = {}
    if not os.path.exists(ACTIONS): return joins
    for l in open(ACTIONS, errors="replace"):
        if '"new_member"' not in l: continue
        try: r = json.loads(l)
        except Exception: continue
        ids = r.get("user_ids") or ([r["user_id"]] if r.get("user_id") else [])
        try: ts = int(datetime.datetime.strptime(r["ts"][:19], "%Y-%m-%d %H:%M:%S").replace(tzinfo=ZoneInfo("America/Dawson_Creek")).timestamp())
        except Exception: continue
        for i in ids: joins[i] = min(joins.get(i, ts), ts)
    return joins

def tg_messages():
    msgs = {}
    if not os.path.exists(RECENT): return msgs
    for l in open(RECENT, errors="replace"):
        try: r = json.loads(l)
        except Exception: continue
        msgs.setdefault(r.get("user_id"), []).append(r)
    return msgs

def tg_live(uid):
    """Optional read-only Bot API getChatMember (username + membership status). Token read from env, never printed."""
    tok = os.environ.get("TELEGRAM_BOT_TOKEN")
    if not tok: return None
    try:
        chat = json.load(open(os.path.join(TG_DIR, "config.json")))["chat_id"]
        req = urllib.request.Request(f"https://api.telegram.org/bot{tok}/getChatMember",
                                     data=json.dumps({"chat_id": chat, "user_id": uid}).encode(), headers={"content-type": "application/json"})
        r = json.load(urllib.request.urlopen(req, timeout=20))
        if not r.get("ok"): return {"error": r.get("description")}
        u = r["result"].get("user", {})
        return {"status": r["result"].get("status"), "username": u.get("username")}
    except Exception as ex:
        return {"error": type(ex).__name__}

# ---------------- Solana read-only ----------------
_rpc_i = 0
def rpc(method, params, tries=5):
    global _rpc_i
    assert method in READ_METHODS, "read-only RPC methods only"
    for t in range(tries):
        url = RPCS[_rpc_i % len(RPCS)]
        try:
            req = urllib.request.Request(url, data=json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode(),
                                         headers={"content-type": "application/json", "User-Agent": "ccat-verify-readonly/1.0"})
            d = json.load(urllib.request.urlopen(req, timeout=40))
            if "error" in d:
                _rpc_i += 1; time.sleep(2 + 2 * t); continue
            return d["result"]
        except Exception:
            _rpc_i += 1; time.sleep(2 + 2 * t)
    return None

def ccat_accounts(wallet):
    r = rpc("getTokenAccountsByOwner", [wallet, {"mint": CCAT_MINT}, {"encoding": "jsonParsed"}])
    if r is None: return None
    out = []
    for a in r.get("value", []):
        info = a["account"]["data"]["parsed"]["info"]
        out.append((a["pubkey"], float(info["tokenAmount"]["uiAmount"] or 0)))
    return out

def signatures_between(addr, start, end, max_pages=10):
    """Signatures for addr with blockTime in [start, end], newest first. Returns (list, complete)."""
    sigs, before = [], None
    for _ in range(max_pages):
        p = {"limit": 1000}
        if before: p["before"] = before
        r = rpc("getSignaturesForAddress", [addr, p])
        if r is None: return sigs, False
        for s in r:
            bt = s.get("blockTime") or 0
            if s.get("err"): continue
            if start <= bt <= end: sigs.append(s)
        if not r or (r[-1].get("blockTime") or 0) < start: return sigs, True
        before = r[-1]["signature"]
    return sigs, False

def tx(sig):
    return rpc("getTransaction", [sig, {"encoding": "jsonParsed", "maxSupportedTransactionVersion": 0}])

def balance_history(wallet, week_start, payout_ts):
    """Reconstruct CCAT balance timeline from week_start to payout_ts.
    Walk backwards from the current balance using post-pre deltas of this owner's CCAT token accounts."""
    accs = ccat_accounts(wallet)
    if accs is None: return {"ok": False, "why": "RPC failed (token accounts)"}
    now_bal = sum(b for _, b in accs)
    events = []          # (blockTime, delta, sig)
    complete = True
    for acct, _ in accs:
        sigs, comp = signatures_between(acct, week_start, int(time.time()))
        complete &= comp
        for s in sigs:
            t = tx(s["signature"])
            if not t: complete = False; continue
            meta = t.get("meta") or {}
            def own(lst):
                return sum(float(x["uiTokenAmount"]["uiAmount"] or 0) for x in (lst or [])
                           if x.get("mint") == CCAT_MINT and x.get("owner") == wallet)
            delta = own(meta.get("postTokenBalances")) - own(meta.get("preTokenBalances"))
            if abs(delta) > 0: events.append((t.get("blockTime") or s.get("blockTime"), delta, s["signature"]))
    events.sort()
    # balance just after time t = now_bal - sum(deltas of events after t)
    def bal_at(t):
        return now_bal - sum(d for (bt, d, _) in events if bt > t)
    # minimum balance held across the week: check at week_start and right after each event in the week
    pts = [week_start] + [bt for (bt, _, _) in events if week_start <= bt <= payout_ts]
    min_week = min(bal_at(t) for t in pts)
    return {"ok": True, "complete": complete, "now": now_bal, "events": events, "bal_at": bal_at, "min_in_week": min_week}

def direct_funding_links(a, b, lookback_start):
    """Direct SOL or CCAT transfers between wallets a and b since lookback_start (either direction)."""
    links = []
    sigs, comp = signatures_between(a, lookback_start, int(time.time()), max_pages=5)
    for s in sigs:
        t = tx(s["signature"])
        if not t: continue
        keys = [k["pubkey"] if isinstance(k, dict) else k for k in t["transaction"]["message"]["accountKeys"]]
        meta = t.get("meta") or {}
        if a in keys and b in keys:
            ia, ib = keys.index(a), keys.index(b)
            pre, post = meta.get("preBalances", []), meta.get("postBalances", [])
            if ia < len(pre) and ib < len(pre):
                da, dbv = post[ia] - pre[ia], post[ib] - pre[ib]
                if (da < 0 < dbv) or (dbv < 0 < da):
                    links.append({"kind": "SOL", "sig": s["signature"], "time": fmt(t.get("blockTime") or 0)})
        def owner_delta(owner):
            f = lambda lst: sum(float(x["uiTokenAmount"]["uiAmount"] or 0) for x in (lst or []) if x.get("mint") == CCAT_MINT and x.get("owner") == owner)
            return f(meta.get("postTokenBalances")) - f(meta.get("preTokenBalances"))
        da, dbv = owner_delta(a), owner_delta(b)
        if (da < 0 < dbv) or (dbv < 0 < da):
            links.append({"kind": "CCAT", "sig": s["signature"], "time": fmt(t.get("blockTime") or 0)})
    return links, comp

def find_proof_self_transfer(wallet, code, since):
    """Look for a tiny self-transfer (wallet -> own CCAT/SOL account) whose memo contains the issued code."""
    sigs, _ = signatures_between(wallet, since, int(time.time()), max_pages=3)
    for s in sigs:
        t = tx(s["signature"])
        if not t: continue
        logs = " ".join((t.get("meta") or {}).get("logMessages") or [])
        if code and code.lower() in logs.lower():
            return {"found": True, "sig": s["signature"], "time": fmt(t.get("blockTime") or 0)}
    return {"found": False}

# ---------------- timing similarity ----------------
def timing_flags(preds, uids):
    flags = {}
    by_m = {}
    for p in preds: by_m.setdefault(p["market"], []).append(p)
    for i, a in enumerate(uids):
        for b in uids[i + 1:]:
            matches = 0; same_opt = 0
            for m, ps in by_m.items():
                pa = [p for p in ps if p["uid"] == a]; pb = [p for p in ps if p["uid"] == b]
                for x in pa:
                    for y in pb:
                        if abs(x["ts"] - y["ts"]) <= TIMING_WINDOW_S:
                            matches += 1
                            if x["option"] == y["option"]: same_opt += 1
            if matches >= TIMING_MIN_MATCHES and same_opt >= TIMING_MIN_MATCHES:
                flags.setdefault(a, []).append(b); flags.setdefault(b, []).append(a)
    return flags

# ---------------- main ----------------
def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--week", help="Monday date YYYY-MM-DD of the contest week")
    ap.add_argument("--current", action="store_true", help="week in progress (preview)")
    ap.add_argument("--min-ccat", type=float, default=None)
    ap.add_argument("--offline", action="store_true")
    ap.add_argument("--tg-live", action="store_true")
    ap.add_argument("--top", type=int, default=TOP_N)
    a = ap.parse_args(argv)

    now = int(time.time())
    if a.week:
        s, e = week_bounds(int(datetime.datetime.strptime(a.week, "%Y-%m-%d").replace(hour=12, tzinfo=PT).timestamp()))
    elif a.current:
        s, e = week_bounds(now)
    else:
        s, e = week_bounds(now, weeks_back=1)
    payout_ts = min(now, e + 2 * 86400)       # checks are run on Monday; payout happens after Mike approves
    snap = snapshot_for(s, e)

    cfg = json.load(open(CFG)) if os.path.exists(CFG) else {}
    min_ccat = a.min_ccat if a.min_ccat is not None else cfg.get("prize_min_ccat")
    wallets = json.load(open(WALLETS)) if os.path.exists(WALLETS) else {}

    if not os.path.exists(DB):
        print("no prediction data yet"); return 1
    db = db_open()
    weekly = period_board(db, s, e)
    alltime = alltime_board(db)
    preds = week_predictions(db, s, e)
    joins = tg_join_times(); msgs = tg_messages()

    cands = weekly[: a.top + BACKUPS]
    uids = [c["uid"] for c in cands]
    tflags = timing_flags(preds, uids)
    wallet_owner = {}
    for c in cands:
        w = (wallets.get(str(c["uid"])) or {}).get("wallet")
        if w: wallet_owner.setdefault(w, []).append(c["uid"])

    reports = []
    for rank, c in enumerate(cands, 1):
        uid = c["uid"]; winfo = wallets.get(str(uid)) or {}; w = winfo.get("wallet")
        r = {"rank_weekly": rank, "uid": uid, "name": c["name"], "weekly_pts": c["pts"], "wins": f"{c['wins']}/{c['settled']}",
             "first_prediction": fmt(c["first_ts"]) if c["first_ts"] else None, "wallet": w, "checks": {}, "flags": [], "status": None}
        ch = r["checks"]
        # Telegram account checks
        j = joins.get(uid)
        if j is None:
            ch["tg_in_group_7d"] = "UNKNOWN (no join event logged; either joined before the bot logs began on Nov 1, 2026, so likely 7+ days, or the join was missed) -> confirm by hand"
        else:
            ch["tg_in_group_7d"] = ("PASS" if e - j >= MIN_GROUP_DAYS * 86400 else "FAIL") + f" (joined {fmt(j)})"
        um = [m.get("username") for m in msgs.get(uid, []) if m.get("username")]
        live = tg_live(uid) if a.tg_live else None
        username = (live or {}).get("username") or (um[-1] if um else None)
        ch["tg_username"] = f"PASS (@{username})" if username else "UNKNOWN/FAIL (no username seen)"
        mm = msgs.get(uid, [])
        chat = [m for m in mm if not PREDICT_CMDS.match((m.get("text") or "").strip())]
        ch["tg_chat_history"] = (f"PASS ({len(chat)} non-prediction messages in the bot's last-200 log)" if chat
                                 else f"UNKNOWN/FAIL (0 non-prediction messages in last-200 log; {len(mm)} messages total)")
        if live: ch["tg_live_status"] = live.get("status") or live.get("error")
        # timing similarity
        if uid in tflags:
            r["flags"].append("near-identical prediction timing with uid(s) " + ", ".join(map(str, tflags[uid])))
        # wallet checks
        held_all_week = None
        if not w:
            ch["wallet_linked"] = "MISSING (winner must link a CCAT wallet in prize_wallets.json)"
        else:
            ch["wallet_linked"] = "yes"
            dup = [u for u in wallet_owner.get(w, []) if u != uid]
            if dup: r["flags"].append(f"wallet also linked to uid(s) {dup} -> both out if confirmed")
            proof = (winfo.get("proof") or "pending").lower()
            ch["wallet_ownership_proof"] = {"ok": "PASS", "failed": "FAIL"}.get(proof, "PENDING (code issued; self-transfer memo or posted code)")
            if not a.offline:
                bh = balance_history(w, s, payout_ts)
                if not bh["ok"]:
                    ch["holding_payout"] = ch["holding_snapshot"] = "UNKNOWN (" + bh["why"] + ")"
                else:
                    at_pay, at_snap, mn = bh["bal_at"](payout_ts), bh["bal_at"](snap), bh["min_in_week"]
                    note = "" if bh["complete"] else " (history incomplete: treat as UNKNOWN)"
                    if min_ccat is None:
                        ch["holding_payout"] = f"{at_pay:,.2f} CCAT at {fmt(payout_ts)}; minimum TBD by Mike{note}"
                        ch["holding_snapshot"] = f"{at_snap:,.2f} CCAT at random snapshot {fmt(snap)}{note}"
                        ch["held_all_week_min"] = f"lowest balance in week {mn:,.2f} CCAT{note}"
                    else:
                        ok = lambda v: "PASS" if (v >= min_ccat and bh["complete"]) else ("UNKNOWN" if not bh["complete"] else "FAIL")
                        ch["holding_payout"] = f"{ok(at_pay)} ({at_pay:,.2f} CCAT at {fmt(payout_ts)}; min {min_ccat:,.0f})"
                        ch["holding_snapshot"] = f"{ok(at_snap)} ({at_snap:,.2f} CCAT at random snapshot {fmt(snap)})"
                        ch["held_all_week_min"] = f"{ok(mn)} (lowest in week {mn:,.2f} CCAT)"
                        held_all_week = bh["complete"] and mn >= min_ccat
                # funding links to other candidates
                for o in cands:
                    ow = (wallets.get(str(o["uid"])) or {}).get("wallet")
                    if o["uid"] == uid or not ow or ow == w: continue
                    links, comp = direct_funding_links(w, ow, s - 30 * 86400)
                    if links: r["flags"].append(f"direct funding link with uid {o['uid']}: " + "; ".join(f"{l['kind']} {l['time']}" for l in links[:3]))
        bonus = HOLDER_BONUS if held_all_week else 0.0
        r["holder_bonus_pct"] = int(bonus * 100)
        r["prize_score"] = round(c["pts"] * (1 + bonus), 2)
        # status
        vals = " | ".join(str(v) for v in ch.values())
        if "FAIL" in vals and "holding" in " ".join(k for k, v in ch.items() if "FAIL" in str(v)):
            r["status"] = "SKIPPED (under minimum CCAT) -> prize passes to next"
        elif any("wallet also linked" in f or "direct funding" in f for f in r["flags"]):
            r["status"] = "FLAGGED (possible multi-account) -> Mike reviews"
        elif r["flags"] or "MISSING" in vals or "UNKNOWN" in vals or "PENDING" in vals or min_ccat is None:
            r["status"] = "PENDING CHECKS -> Mike reviews"
        else:
            r["status"] = "ELIGIBLE (pending Mike's approval)"
        reports.append(r)

    # prize order: re-sort by prize score (with holder bonus), tie -> earliest prediction
    order = sorted(reports, key=lambda r: (-r["prize_score"], cands[r["rank_weekly"] - 1]["first_ts"] or 0))
    out = {"week": f"{fmt(s)} -> {fmt(e)}", "random_snapshot": fmt(snap), "payout_check_time": fmt(payout_ts),
           "min_ccat": min_ccat if min_ccat is not None else "TBD by Mike", "offline": a.offline,
           "weekly_board": weekly[:10], "alltime_board": alltime[:10], "candidates": reports,
           "prize_order_with_holder_bonus": [r["uid"] for r in order],
           "note": "Nothing is paid out by this tool. Mike approves every payout and sends every prize himself."}
    os.makedirs(REPORTS, exist_ok=True)
    base = os.path.join(REPORTS, "winners_" + datetime.datetime.fromtimestamp(s, PT).strftime("%Y-%m-%d"))
    json.dump(out, open(base + ".json", "w"), indent=1, default=str)
    md = [f"# Winner verification: week {day(s)} to {day(e - 1)} (Pacific)", "",
          f"- Random earlier snapshot: {fmt(snap)}" + (" (not reached yet: week still in progress)" if snap > now else ""),
          f"- Payout-time check: {fmt(payout_ts)}",
          f"- Minimum CCAT to win: {out['min_ccat']}", f"- Chain lookups: {'skipped (offline)' if a.offline else 'read-only public Solana RPC'}", "",
          "## Weekly board (prizes come from this)"]
    md += [f"{i}. {x['name']} (uid {x['uid']}): {x['pts']:+,} ({x['wins']}/{x['settled']} right)" for i, x in enumerate(weekly[:10], 1)] or ["(no settled predictions)"]
    md += ["", "## All-time board (never resets)"]
    md += [f"{i}. {x['name']} (uid {x['uid']}): {x['pts']:+,}" for i, x in enumerate(alltime[:10], 1)] or ["(no settled predictions)"]
    md += ["", "## Per-winner checks"]
    for r in reports:
        md += [f"### #{r['rank_weekly']} {r['name']} (uid {r['uid']}): weekly {r['weekly_pts']:+,}, prize score {r['prize_score']:+,} (holder bonus {r['holder_bonus_pct']}%)",
               f"- Wallet: {r['wallet'] or 'not linked'}"]
        md += [f"- {k}: {v}" for k, v in r["checks"].items()]
        md += [f"- FLAG: {f}" for f in r["flags"]]
        md += [f"- **Status: {r['status']}**", ""]
    md += ["Nothing is paid out by this tool. Mike approves every payout and sends every prize himself."]
    open(base + ".md", "w").write("\n".join(md) + "\n")
    print("\n".join(md)); print("\nsaved:", base + ".md")
    return 0

if __name__ == "__main__":
    sys.exit(main())
