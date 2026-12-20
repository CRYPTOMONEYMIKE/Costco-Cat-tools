#!/usr/bin/env python3
"""One-off growth posts (Dec 9 2026 growth plan). DRY-RUN BY DEFAULT: add --live to really send. Refuses to post twice.
  python3 growth_post.py start_here [--live]       Start Here graphic+text in General, then pins it (Mike approved Dec 9 6:26 PM PT)
  python3 growth_post.py captions_week2 [--live]   Cat Captions (Cat of the Week, Week 2) in the Content topic; not before Sun Dec 13, 1:00 PM PT unless --force
"""
import json, os, sys, time, datetime, zoneinfo
HERE = "/workspace/telegram"; os.chdir(HERE); sys.path.insert(0, HERE)
args = sys.argv[1:]; live = "--live" in args; force = "--force" in args
os.environ["DRY_RUN"] = "0" if live else "1"
import bot
which = next((x for x in args if not x.startswith("--")), None)
POSTS = {"start_here": dict(text="growth_posts/START_HERE.txt", img="growth_posts/start_here.png", thread=None, pin=True, not_before=None),
         "captions_week2": dict(text="growth_posts/CAPTIONS_WEEK2.txt", img="growth_posts/captions_week2.png", thread=bot.topic_id("content"), pin=False, not_before="2026-12-13 13:00")}
if which not in POSTS: sys.exit(__doc__)
cfg = POSTS[which]; REC = f"{HERE}/growth_posted.json"
rec = json.load(open(REC)) if os.path.exists(REC) else {}
if which in rec and live: print("already posted:", rec[which]); sys.exit(0)
if cfg["not_before"] and live and not force and datetime.datetime.now(zoneinfo.ZoneInfo("America/Los_Angeles")).strftime("%Y-%m-%d %H:%M") < cfg["not_before"]:
    sys.exit(f"too early: not before {cfg['not_before']} PT (use --force to override)")
txt = open(f"{HERE}/{cfg['text']}", encoding="utf-8").read().strip()
assert len(txt) <= 1024, len(txt)
members = bot.api("getChatMemberCount", chat_id=bot.CHAT_ID).get("result") if live else None
res = bot.send_photos([f"{HERE}/{cfg['img']}"], f"growth_{which}", caption=txt, thread=cfg["thread"])
r = res.get("result"); mid = (r[0] if isinstance(r, list) else r or {}).get("message_id")
print("ok:", res.get("ok"), "message_id:", mid, res.get("description") or ("(dry-run, nothing sent)" if not live else ""))
if not res.get("ok"): sys.exit(1)
pin_ok = None
if cfg["pin"]:
    p = bot.act("pinChatMessage", "growth_pin_" + which, chat_id=bot.CHAT_ID, message_id=mid or 0, disable_notification=True) if (mid or not live) else {"ok": False}
    pin_ok = p.get("ok"); print("pinned:", pin_ok, p.get("description") or "")
if live and mid:
    rec[which] = {"message_id": mid, "thread_id": cfg["thread"], "pinned": pin_ok, "posted_at": time.strftime("%Y-%m-%d %H:%M:%S %Z")}
    json.dump(rec, open(REC, "w"), indent=1)
    open(f"{HERE}/growth_log.jsonl", "a").write(json.dumps({"ts": int(time.time()), "idea": which, "message_id": mid, "members_at_post": members, "cost_usd": 0}) + "\n")
