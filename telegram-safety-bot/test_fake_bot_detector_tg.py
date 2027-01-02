#!/usr/bin/env python3
"""Offline checks for /botcheck /scambot (Fake AI Trading-Bot Detector) inside bot.py.
Telegram API mocked, DRY_RUN forced, temp state files and temp detector DB. Nothing is posted."""
import os
import re
import sys
import tempfile
import time

os.environ["DRY_RUN"] = "1"
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
tmp = tempfile.mkdtemp(prefix="fbd_tg_test_")
os.environ["FAKE_BOT_DETECTOR_DB"] = os.path.join(tmp, "checks.db")

import bot  # noqa: E402
import shutil  # noqa: E402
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
import fake_bot_detector_tg as FB  # noqa: E402
import receipts_ledger_tg as RL  # noqa: E402

FB.SYNC = True
FB.DB_PATH = os.path.join(tmp, "checks.db")
MODE = {"mode": "public", "user_cooldown_seconds": 20, "fetch": False}
FB.cfg = lambda: dict(MODE)
SENT = []


def fake_act(method, why, **params):
    SENT.append({"method": method, "why": why, "params": params})
    return {"ok": True, "dry_run": True, "result": {"message_id": 1}}


bot.act = fake_act
bot.api = lambda method, **p: {"ok": True, "result": []}
ADMIN = 424242
bot.admin_ids = lambda: {ADMIN}
mid = [500]
uid = [900000]
fails = []


def gmsg(text, user, thread=None):
    mid[0] += 1
    m = {"message_id": mid[0], "date": int(time.time()), "chat": {"id": bot.CHAT_ID, "type": "supergroup"},
         "from": {"id": user, "first_name": "Tester", "is_bot": False}, "text": text}
    if thread:
        m["message_thread_id"] = thread
        m["is_topic_message"] = True
    return m


def chk(name, cond, detail=""):
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else "  %s" % (detail,)))
    if not cond:
        fails.append(name)


def run(text, user=None, thread=None):
    if user is None:
        uid[0] += 1
        user = uid[0]
    SENT.clear()
    bot.process(bot.load_state(), {"message": gmsg(text, user, thread)})
    return SENT


def reply(sent):
    s = [c for c in sent if c["method"] == "sendMessage" and str(c["why"]).startswith("command:/")]
    return s[-1]["params"] if s else {}


def label_safe(t):
    return (not re.search(r"@[A-Za-z0-9_]", t) and "http" not in t
            and not any(b in t.lower() for b in ("dexscreener", "pump.fun", "birdeye", "jup.ag"))
            and "Not financial advice" in t)


p = reply(run("/botcheck AI bot guaranteed 5-20% daily profit, zero loss, risk-free", thread=55))
t = p.get("text", "")
chk("/botcheck replies with scam risk score", "Scam risk:" in t and "/100" in t, t[:300])
chk("/botcheck guaranteed ROI -> High or Critical", ("High" in t or "Critical" in t) and "fixed profit every day" in t, t[:400])
chk("/botcheck shows checklist", "What to verify before touching it:" in t, t)
chk("/botcheck label-safe", label_safe(t), t)
chk("/botcheck replies in same topic", p.get("message_thread_id") == 55, p)
chk("/botcheck replies to the asker", (p.get("reply_parameters") or {}).get("message_id") == mid[0], p)

t = reply(run("/scambot paste your private key and enable API keys with withdrawal permission")).get("text", "")
chk("/scambot alias -> Critical private key trap", "Critical" in t and "private key" in t, t[:400])

sent = run("/botcheck DM me for guaranteed profit, double your SOL")
t = reply(sent).get("text", "")
chk("scam-phrase pitch inside /botcheck is answered, not moderated", "Scam risk:" in t, sent)
chk("scam-phrase pitch inside /botcheck is not deleted or banned",
    not any(c["method"] in ("deleteMessage", "banChatMember") for c in sent), [c["method"] for c in sent])

sent = run("/botcheck https://not-allowlisted-scam-site.xyz/ai-bot")
chk("link inside /botcheck is answered, not warned", "Scam risk:" in reply(sent).get("text", ""), sent)

t = reply(run("/botcheck open-source limit order helper. Trading involves risk. We never ask for your seed phrase.")).get("text", "")
chk("legit description -> Low", "(Low)" in t, t[:300])

t = reply(run("/botcheck")).get("text", "")
chk("/botcheck with no argument -> usage", "Example: /botcheck" in t and "/scambot" in t, t)
t = reply(run("/botcheck@CostcopussycatCCAT_bot guaranteed profit daily 10% daily")).get("text", "")
chk("/botcheck@bot works", "Scam risk:" in t, t[:100])

sample_words = "abandon ability able about above absent absorb abstract absurd abuse access accident"
t = reply(run("/botcheck enter your seed phrase " + sample_words)).get("text", "")
chk("pasted seed phrase is not echoed back", sample_words not in t and "Critical" in t, t[:300])

u = 123456
reply(run("/botcheck guaranteed profit", user=u))
again = reply(run("/botcheck guaranteed profit", user=u))
chk("per-user cooldown suppresses rapid repeat", again == {}, again)
a1 = reply(run("/botcheck guaranteed profit", user=ADMIN))
a2 = reply(run("/botcheck guaranteed profit", user=ADMIN))
chk("admins skip cooldown", bool(a1) and bool(a2))

MODE["mode"] = "off"
chk("mode off -> /botcheck ignored (unknown command)", reply(run("/botcheck guaranteed profit")) == {})
MODE["mode"] = "admins"
chk("mode admins -> member ignored", reply(run("/botcheck guaranteed profit")) == {})
chk("mode admins -> admin served", "Scam risk:" in reply(run("/botcheck guaranteed profit", user=ADMIN)).get("text", ""))
MODE["mode"] = "public"

# existing commands still work
RL.SYNC = True
sent = run("/ledger")
t = " ".join(c["params"].get("text", "") for c in sent if c["method"] == "sendMessage")
chk("/ledger still answered by Receipts Ledger", "RECEIPTS LEDGER" in t or "receipts ledger" in t.lower(), t[:200])
p = reply(run("/tools"))
kb = __import__("tools_menu_testutil").expand((p.get("reply_markup") or {}).get("inline_keyboard", []))
cbs = [b.get("callback_data") for row in kb for b in row if b.get("callback_data")]
urls = [b.get("url") for row in kb for b in row if b.get("url")]
chk("/tools shows Bot Detector button when public", "botcheck:how" in cbs, cbs)
chk("/tools keeps Receipts Ledger button", "ledger:how" in cbs, cbs)
chk("/tools keeps 6 web tool buttons", len(urls) == 6, urls)
chk("/tools text mentions /botcheck", "/botcheck" in p.get("text", ""), p.get("text", "")[-600:])
chk("/tools reply under Telegram limit", len(p.get("text", "")) <= 4096, len(p.get("text", "")))
MODE["mode"] = "off"
p = reply(run("/tools"))
cbs = [b.get("callback_data") for row in __import__("tools_menu_testutil").expand((p.get("reply_markup") or {}).get("inline_keyboard", [])) for b in row]
chk("/tools hides Bot Detector button when off", "botcheck:how" not in cbs, cbs)
MODE["mode"] = "public"
t = reply(run("/help")).get("text", "")
chk("/help still replies", bool(t), t[:100])

SENT.clear()
cb = {"id": "cb1", "from": {"id": 777001}, "data": "botcheck:how",
      "message": {"message_id": 42, "chat": {"id": bot.CHAT_ID}, "message_thread_id": 9, "is_topic_message": True}}
bot.process(bot.load_state(), {"callback_query": cb})
acks = [c for c in SENT if c["method"] == "answerCallbackQuery"]
msgs = [c for c in SENT if c["method"] == "sendMessage"]
chk("menu tap answered", len(acks) == 1)
chk("menu tap posts how-to in same topic", msgs and "BOT DETECTOR" in msgs[-1]["params"]["text"] and msgs[-1]["params"].get("message_thread_id") == 9, msgs)

SENT.clear()
cb = {"id": "cb2", "from": {"id": 777002}, "data": "ledger:how",
      "message": {"message_id": 43, "chat": {"id": bot.CHAT_ID}, "message_thread_id": 9, "is_topic_message": True}}
bot.process(bot.load_state(), {"callback_query": cb})
msgs = [c for c in SENT if c["method"] == "sendMessage"]
chk("Receipts Ledger menu tap still works", msgs and "RECEIPTS LEDGER" in msgs[-1]["params"]["text"], msgs)

# a plain scam message (no command) is still moderated
SENT.clear()
bot.process(bot.load_state(), {"message": gmsg("guaranteed profit, dm me", 555001)})
chk("plain scam message without command still moderated", any(c["method"] in ("deleteMessage", "banChatMember") for c in SENT),
    [c["method"] for c in SENT])

print("\n%d failure(s)" % len(fails))
shutil.rmtree(tmp, ignore_errors=True)
sys.exit(1 if fails else 0)
