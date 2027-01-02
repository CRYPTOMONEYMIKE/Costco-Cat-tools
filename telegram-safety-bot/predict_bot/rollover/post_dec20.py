#!/usr/bin/env python3
"""Post the Dec 20 prediction rollover announcement + 1-tap BTC poll in Announcements (2171).
DRY-RUN by default; --live to send. Refuses to post twice (rollover_dec20.json). Mike approved Dec 13 (t3940u)."""
import json, os, sys, time
HERE = "/workspace/telegram"; os.chdir(HERE); sys.path.insert(0, HERE)
live = "--live" in sys.argv
os.environ["DRY_RUN"] = "0" if live else "1"
import bot
D = HERE + "/predict_bot/rollover/"; REC = D + "rollover_dec20.json"; THREAD = 2171
if os.path.exists(REC) and live: sys.exit("already posted: " + open(REC).read())
text = open(D + "announce_dec20.txt", encoding="utf-8").read().strip()
assert "**" not in text and len(text) < 4000
q = "Quick 1-tap vote: Where does BTC close next Sunday (Dec 20)?"
opts = ["Above $47,500", "$47,500 or below"]
r1 = bot.send(text, "predict_rollover_dec20", thread=THREAD)
m1 = (r1.get("result") or {}).get("message_id")
print("announce ok", r1.get("ok"), m1, r1.get("description"))
if not r1.get("ok"): sys.exit(1)
r2 = bot.act("sendPoll", "predict_rollover_dec20_poll", chat_id=bot.CHAT_ID, message_thread_id=THREAD, question=q,
             options=[{"text": o} for o in opts], is_anonymous=False, allows_multiple_answers=False)
m2 = (r2.get("result") or {}).get("message_id")
print("poll ok", r2.get("ok"), m2, r2.get("description"))
if live:
    json.dump({"announce_message_id": m1, "poll_message_id": m2, "thread_id": THREAD, "poll_id": ((r2.get("result") or {}).get("poll") or {}).get("id"),
               "posted_at": time.strftime("%Y-%m-%d %H:%M:%S %Z")}, open(REC, "w"), indent=1)
