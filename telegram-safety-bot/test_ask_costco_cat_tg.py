#!/usr/bin/env python3
"""Offline checks for /ask /askccat (Ask Costco Cat) inside bot.py.
Telegram API mocked, DRY_RUN forced, temp state files. Nothing is posted."""
import os
import re
import shutil
import sys
import tempfile
import time

os.environ["DRY_RUN"] = "1"
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
tmp = tempfile.mkdtemp(prefix="ask_tg_test_")

import bot  # noqa: E402
for k in ("LOG_PATH", "STATE_PATH", "MOD_PATH", "QUEUE_PATH", "RECENT_PATH", "LOCK_PATH", "LADDER_PATH", "TOPICS_PATH"):
    if hasattr(bot, k):
        src = getattr(bot, k)
        setattr(bot, k, os.path.join(tmp, os.path.basename(src)))
        if k == "TOPICS_PATH" and os.path.exists(src):
            shutil.copy(src, getattr(bot, k))
import features as F  # noqa: E402
for k in ("CHECK_CACHE", "CHECK_STATE", "EXEMPT_PATH", "PAPER_PATH", "PAPER_HIST", "POINTS_PATH", "WATCH_PATH"):
    if hasattr(F, k):
        setattr(F, k, os.path.join(tmp, os.path.basename(getattr(F, k))))
F.SYNC = True
bot.DRY_RUN = True
import ask_costco_cat_tg as ASK  # noqa: E402
import lend_health_tg as LH  # noqa: E402
import receipts_ledger_tg as RL  # noqa: E402

ASK.SYNC = True
LH.SYNC = True
RL.SYNC = True
MODE = {"mode": "public", "user_cooldown_seconds": 0}
ASK.cfg = lambda: dict(MODE)
SENT = []


def fake_act(method, why, **params):
    SENT.append({"method": method, "why": why, "params": params})
    return {"ok": True, "dry_run": True, "result": {"message_id": 1}}


bot.act = fake_act
bot.api = lambda method, **p: {"ok": True, "result": []}
ADMIN = 424242
bot.admin_ids = lambda: {ADMIN}
mid = [700]
uid = [970000]
fails = []
checks = [0]


def gmsg(text, user, thread=None):
    mid[0] += 1
    m = {"message_id": mid[0], "date": int(time.time()), "chat": {"id": bot.CHAT_ID, "type": "supergroup"},
         "from": {"id": user, "first_name": "Tester", "is_bot": False}, "text": text}
    if thread:
        m["message_thread_id"] = thread
        m["is_topic_message"] = True
    return m


def chk(name, cond, detail=""):
    checks[0] += 1
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else "  %s" % (detail,)))
    if not cond:
        fails.append(name)


def run(text, user=None, thread=None):
    if user is None:
        uid[0] += 1
        user = uid[0]
    SENT.clear()
    bot.process(bot.load_state(), {"message": gmsg(text, user, thread)})
    return list(SENT)


def reply(sent):
    s = [c for c in sent if c["method"] == "sendMessage" and str(c["why"]).startswith("command:/")]
    return s[-1]["params"] if s else {}


def moderated(sent):
    return any(c["method"] in ("deleteMessage", "banChatMember") for c in sent)


def label_safe(t):
    return not re.search(r"@[A-Za-z0-9_]", t) and "http" not in t and "NFA" in t


p = reply(run("/ask is belemradio reliable?", thread=55))
t = p.get("text", "")
chk("/ask caller question -> caller ledger", "CALLER LEDGER: belemradio" in t, t[:300])
chk("/ask label-safe", label_safe(t), t[:300])
chk("/ask replies in same topic", p.get("message_thread_id") == 55, p)
chk("/ask replies to the asker", (p.get("reply_parameters") or {}).get("message_id") == mid[0], p)

t = reply(run("/ask what happened to $PQC")).get("text", "")
chk("/ask token question -> receipts", "RECEIPTS: $PQC" in t, t[:300])

t = reply(run("/askccat who are the riskiest callers?")).get("text", "")
chk("/askccat alias -> leaderboard", "Highest-risk callers" in t, t[:200])

t = reply(run("/ask")).get("text", "")
chk("/ask alone -> usage", "Ask a plain question" in t, t[:200])

t = reply(run("/ask@" + str(getattr(bot, "BOT_USER", "bot")) + " receipts of the day")).get("text", "")
chk("/ask@bot works", "RECEIPTS OF THE DAY" in t, t[:200])

sent = run("/ask is @belemradio legit")
t = reply(sent).get("text", "")
chk("/ask with @handle not moderated", not moderated(sent), [c["method"] for c in sent])
chk("/ask strips @ from answer", "@" not in t and "belemradio" in t, t[:200])

seed = " ".join(["abandon"] * 11 + ["about"])
sent = run("/ask " + seed)
t = reply(sent).get("text", "")
# KEP-591b (Dec 30 2026): in the group, Group Scam Guard now deletes a seed/key paste first and warns the
# poster by private DM (gsg_seed_notice_dm); no STOP / refusal reply is posted in the group.
chk("seed phrase refused", any(c["method"] == "deleteMessage" and "gsg_seed" in str(c["why"]) for c in sent)
    and any(c["method"] == "sendMessage" and "gsg_seed_notice" in str(c["why"]) for c in sent)
    and not any(c["method"] == "sendMessage" and str(c["why"]).startswith("command:") for c in sent), [(c["method"], c["why"]) for c in sent])
chk("seed phrase not echoed", "abandon" not in t, t[:250])

# existing commands stay intact
t = reply(run("/ledger belemradio")).get("text", "")
chk("/ledger still replies", "CALLER LEDGER: belemradio" in t, t[:200])
t = reply(run("/receipts $PQC")).get("text", "")
chk("/receipts still replies", "RECEIPTS: $PQC" in t, t[:200])
t = reply(run("/lendhealth")).get("text", "")
chk("/lendhealth still replies", "LEND HEALTH" in t or "lend health" in t.lower(), t[:200])
t = reply(run("/help")).get("text", "")
chk("/help still replies", bool(t))
chk("/asking is not /ask", not ASK.handles("asking"))

p = reply(run("/tools"))
t = p.get("text", "")
cbs = [b.get("callback_data") for row in __import__("tools_menu_testutil").expand((p.get("reply_markup") or {}).get("inline_keyboard", [])) for b in row]
chk("/tools shows Ask Costco Cat button", "askccat:how" in cbs, cbs)
chk("/tools still shows ledger, lend health, peg, solname", all(x in cbs for x in ("ledger:how", "lendhealth:how", "peg:how", "solname:how")), cbs)
chk("/tools text mentions /ask", "/ask" in t, t[-700:])
chk("/tools text under Telegram limit", len(t) <= 4096, len(t))

MODE["mode"] = "off"
chk("mode off: /ask ignored", not reply(run("/ask is belemradio reliable?")))
p = reply(run("/tools"))
cbs = [b.get("callback_data") for row in __import__("tools_menu_testutil").expand((p.get("reply_markup") or {}).get("inline_keyboard", [])) for b in row]
chk("/tools hides Ask button when off", "askccat:how" not in cbs, cbs)
MODE["mode"] = "admins"
chk("mode admins: non-admin ignored", not reply(run("/ask is belemradio reliable?")))
chk("mode admins: admin answered", "belemradio" in reply(run("/ask is belemradio reliable?", user=ADMIN)).get("text", ""))
MODE["mode"] = "public"

SENT.clear()
cb = {"id": "cbask", "from": {"id": 778101}, "data": "askccat:how",
      "message": {"message_id": 42, "chat": {"id": bot.CHAT_ID}, "message_thread_id": 9, "is_topic_message": True}}
bot.process(bot.load_state(), {"callback_query": cb})
acks = [c for c in SENT if c["method"] == "answerCallbackQuery"]
msgs = [c for c in SENT if c["method"] == "sendMessage"]
chk("menu tap answered", len(acks) == 1)
chk("menu tap posts how-to in same topic", msgs and "ASK COSTCO CAT" in msgs[-1]["params"]["text"]
    and msgs[-1]["params"].get("message_thread_id") == 9, msgs)

SENT.clear()
cb = {"id": "cblend", "from": {"id": 778102}, "data": "lendhealth:how",
      "message": {"message_id": 43, "chat": {"id": bot.CHAT_ID}, "message_thread_id": 9, "is_topic_message": True}}
bot.process(bot.load_state(), {"callback_query": cb})
msgs = [c for c in SENT if c["method"] == "sendMessage"]
chk("Lend Health menu tap still works", msgs and "LEND HEALTH" in msgs[-1]["params"].get("text", ""), msgs)

SENT.clear()
bot.process(bot.load_state(), {"message": gmsg("guaranteed profit, dm me", 555002)})
chk("plain scam message without command still moderated", moderated(SENT), [c["method"] for c in SENT])

MODE["user_cooldown_seconds"] = 20
ASK._cool.clear()
u = 991222
run("/ask is belemradio reliable?", user=u)
second = reply(run("/ask is belemradio reliable?", user=u))
chk("per-user cooldown suppresses immediate repeat", not second, second)
MODE["user_cooldown_seconds"] = 0

print("\n%d checks, %d failure(s)" % (checks[0], len(fails)))
shutil.rmtree(tmp, ignore_errors=True)
sys.exit(1 if fails else 0)
