#!/usr/bin/env python3
"""Sunday bear-market litmus test for the Costco Cat Telegram group (read-only on all bot data; never posts).

Prints and appends 3 numbers to growth_plan_2026-12-09/baseline_metrics.md:
  (a) live member count + net change vs the previous snapshot
  (b) unique poll/quiz voters + contest entries in the last 7 days
  (c) non-bot human messages in the last 7 days (from recent.jsonl, the bot's log of member messages)

  python3 weekly_growth_check.py             print only
  python3 weekly_growth_check.py --append    print and append a row (skips if today is already logged)
"""
import json, os, sys, time, sqlite3, subprocess, datetime
from zoneinfo import ZoneInfo

HERE = os.path.dirname(os.path.abspath(__file__)); os.chdir(HERE)
PT = ZoneInfo("America/Vancouver")
OUT = os.path.join(HERE, "growth_plan_2026-12-09", "baseline_metrics.md")
STATE = os.path.join(HERE, "growth_plan_2026-12-09", "weekly_growth_snapshots.jsonl")
NOW = time.time(); SINCE = NOW - 7 * 86400
HEADER = ("| Date (PT) | Members | Net change | Unique poll/quiz voters (7d) | Contest entries (7d) | Human msgs (7d) | Unique human chatters (7d) | Notes |\n"
          "|---|---|---|---|---|---|---|---|\n")

def jload(p, d):
    try:
        with open(p) as f: return json.load(f)
    except Exception: return d

def members():
    try:
        out = subprocess.run([sys.executable, "tg.py", "members"], capture_output=True, text=True, timeout=30).stdout.strip().split()
        return int(out[-1])
    except Exception: return None

def prev_members():
    rows = []
    if os.path.exists(STATE):
        rows = [json.loads(l) for l in open(STATE) if l.strip()]
    return rows[-1]["members"] if rows else None

def voters():
    """points.json records every non-anonymous poll/quiz answer the bot receives (polls list per user, per ISO week)."""
    pts = jload("points.json", {}).get("weeks", {})
    ids = set()
    wk_now = datetime.datetime.now(PT).isocalendar()
    keys = {f"{wk_now[0]}-W{wk_now[1]:02d}"}
    prev = (datetime.datetime.now(PT) - datetime.timedelta(days=7)).isocalendar()
    keys.add(f"{prev[0]}-W{prev[1]:02d}")
    since_day = datetime.datetime.fromtimestamp(SINCE, PT).strftime("%Y-%m-%d")
    for k in keys:
        for uid, u in pts.get(k, {}).items():
            # points.json keeps no per-vote time; u["day"] is the user's last active day that week (approx.)
            if (u.get("polls") or u.get("poll") or u.get("quiz")) and (u.get("day") or "") >= since_day: ids.add(uid)
    return ids

def contest_entries():
    n = {"predictions": 0, "referral_joins": 0, "paper_users": 0}
    try:
        db = sqlite3.connect("file:predict_bot/data/predict.db?mode=ro", uri=True)
        n["predictions"] = db.execute("select count(distinct uid) from bets where ts>=?", (SINCE,)).fetchone()[0]
        db.close()
    except Exception: pass
    ref = jload("referrals.json", {})
    n["referral_joins"] = sum(1 for j in (ref.get("joins") or {}).values() if (j.get("ts") or 0) >= SINCE)
    pj = jload("paper.json", {})
    n["paper_users"] = len(pj.get("users") or {})
    return n

def human_msgs():
    total, users, oldest = 0, set(), None
    if os.path.exists("recent.jsonl"):
        for l in open("recent.jsonl"):
            try: x = json.loads(l)
            except Exception: continue
            oldest = x["date"] if oldest is None else min(oldest, x["date"])
            if (x.get("date") or 0) < SINCE or x.get("edited"): continue
            if (x.get("user_id") or 0) < 0: continue          # anonymous channel senders
            total += 1; users.add(x.get("user_id"))
    covered = oldest is not None and oldest <= SINCE
    return total, len(users), covered

def main():
    m = members(); pm = prev_members()
    net = None if (m is None or pm is None) else m - pm
    v = voters(); c = contest_entries(); hm, hu, covered = human_msgs()
    entries = c["predictions"] + c["referral_joins"] + c["paper_users"]
    today = datetime.datetime.now(PT).strftime("%Y-%m-%d")
    notes = f"pred {c['predictions']}, referral joins {c['referral_joins']}, paper users {c['paper_users']}" + ("" if covered else "; recent.jsonl may not cover full 7d")
    print(f"Sunday growth check {today} (PT)")
    print(f"(a) Members: {m}  net change vs previous snapshot: {'n/a' if net is None else f'{net:+}'}")
    print(f"(b) Unique poll/quiz voters (7d): {len(v)}   contest entries (7d): {entries} ({notes})")
    print(f"(c) Non-bot human messages (7d): {hm} from {hu} unique chatters")
    if "--append" in sys.argv:
        os.makedirs(os.path.dirname(OUT), exist_ok=True)
        existing = open(OUT).read() if os.path.exists(OUT) else ""
        if f"| {today} |" in existing:
            print("already logged today; not appending"); return
        with open(OUT, "a") as f:
            if "| Date (PT) |" not in existing:
                f.write(("\n" if existing else "") + "## Sunday 3-number litmus test\n\n" + HEADER)
            f.write(f"| {today} | {m} | {'n/a' if net is None else f'{net:+}'} | {len(v)} | {entries} | {hm} | {hu} | {notes} |\n")
        with open(STATE, "a") as f:
            f.write(json.dumps({"date": today, "ts": int(NOW), "members": m}) + "\n")
        print("appended to", OUT)

if __name__ == "__main__":
    main()
