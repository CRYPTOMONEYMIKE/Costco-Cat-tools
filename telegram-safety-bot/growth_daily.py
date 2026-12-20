#!/usr/bin/env python3
"""Daily growth cost check (read-only). Prints member count vs baseline, referral verdict, and each idea's review status.
  python3 growth_daily.py     (needs TELEGRAM_BOT_TOKEN only for the member count; skipped if unset)"""
import json, os, subprocess, sys, time, datetime
HERE = os.path.dirname(os.path.abspath(__file__)); os.chdir(HERE)
g = json.load(open("growth_ideas.json")); today = datetime.date.today()
members = None
try:
    out = subprocess.run([sys.executable, "tg.py", "members"], capture_output=True, text=True, timeout=30).stdout.strip().split()
    members = int(out[-1])
except Exception: pass
base = g["baseline"]["members"]
print(f"Members: {members} (baseline {base}, change {None if members is None else members - base:+})")
r = subprocess.run([sys.executable, "-m", "predict_bot.verify_referrals", "--daily"], capture_output=True, text=True, timeout=900)
print("Referral:", (r.stdout or r.stderr).strip().replace("\n", " | "))
for i in g["ideas"]:
    due = [d for d in i["review"] if datetime.date.fromisoformat(d) <= today]
    print(f"- {i['id']}: cost ${i['cost_cash_usd']} cash" + (f"; REVIEW DUE ({due[-1]}): {i['stop_rule']}" if due else "; next review " + i["review"][0]))
if os.path.exists("growth_log.jsonl"):
    for l in open("growth_log.jsonl"):
        x = json.loads(l); print(f"  posted {x['idea']} msg {x['message_id']} members then {x['members_at_post']}")
