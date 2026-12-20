#!/usr/bin/env python3
"""Post the Cat Predictions group announcement in Announcements (topic 2171). Does not pin
(the how-to is the pinned message). Refuses to post twice (checks announce_post.json).
Mike approved posting on Dec 4, 2026 (t3180u item 5, t3181u Yes)."""
import json, os, sys, time
sys.path.insert(0, "/workspace/telegram")
import bot

HERE = os.path.dirname(os.path.abspath(__file__))
REC = os.path.join(HERE, "announce_post.json")
ANNOUNCEMENTS = 2171
# Extract section (a) from ANNOUNCE_DRAFTS.md
raw = open(os.path.join(HERE, "ANNOUNCE_DRAFTS.md"), encoding="utf-8").read()
start = raw.split("## (a) Telegram group announcement\n", 1)[1]
text = start.split("\n---\n", 1)[0].strip()
if os.path.exists(REC) and json.load(open(REC)).get("message_id"):
    print("already posted:", open(REC).read()); sys.exit(0)
res = bot.send(text, "predict_announce_post", thread=ANNOUNCEMENTS)
mid = (res.get("result") or {}).get("message_id")
print("send ok:", res.get("ok"), "message_id:", mid, "error:", res.get("description"))
rec = {"message_id": mid, "thread_id": ANNOUNCEMENTS, "ok": res.get("ok"), "error": res.get("description"),
       "posted_at": time.strftime("%Y-%m-%d %H:%M:%S %Z")}
json.dump(rec, open(REC, "w"), indent=1)
if not res.get("ok") or not mid:
    sys.exit(1)
