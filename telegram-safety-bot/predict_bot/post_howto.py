#!/usr/bin/env python3
"""Post + pin the TEST pinned how-to for the prediction game in the CCAT Telegram group (Announcements topic).
Uses the group bot's own send/act path (token stays in the bot env, never printed). Logs the result to howto_pin.json.
  python3 post_howto.py --dry     log only (WOULD_sendMessage)
  python3 post_howto.py           send for real and pin silently
Refuses to post twice (checks howto_pin.json)."""
import json, os, sys
sys.path.insert(0, "/workspace/telegram")
os.environ.setdefault("DRY_RUN", os.environ.get("DRY_RUN", "0"))
import bot

HERE = os.path.dirname(os.path.abspath(__file__))
REC = os.path.join(HERE, "howto_pin.json")
ANNOUNCEMENTS = 2171
text = open(os.path.join(HERE, "PINNED_HOWTO_TEST.md"), encoding="utf-8").read().strip()
if os.path.exists(REC) and json.load(open(REC)).get("message_id"):
    print("already posted:", open(REC).read()); sys.exit(0)
res = bot.send(text, "predict_howto_post", thread=ANNOUNCEMENTS)
mid = (res.get("result") or {}).get("message_id")
print("send ok:", res.get("ok"), "message_id:", mid, "error:", res.get("description"))
rec = {"message_id": mid, "thread_id": ANNOUNCEMENTS, "dry_run": bot.DRY_RUN if hasattr(bot, "DRY_RUN") else None}
if mid:
    p = bot.act("pinChatMessage", "predict_howto_pin", chat_id=bot.CHAT_ID, message_id=mid, disable_notification=True)
    rec["pinned_ok"] = p.get("ok"); rec["pin_error"] = None if p.get("ok") else p.get("description")
    print("pin ok:", p.get("ok"), p.get("description"))
if not os.environ.get("DRY_RUN") == "1":
    import time
    rec["posted_at"] = time.strftime("%Y-%m-%d %H:%M:%S %Z")
    json.dump(rec, open(REC, "w"), indent=1)
