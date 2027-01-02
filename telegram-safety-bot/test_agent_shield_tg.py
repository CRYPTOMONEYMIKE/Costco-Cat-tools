#!/usr/bin/env python3
"""Offline checks for /shield /agentshield (Agent Shield API Phase 3) inside bot.py.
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
tmp = tempfile.mkdtemp(prefix="shield_tg_test_")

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
import agent_shield_tg as SH  # noqa: E402
import ask_costco_cat_tg as ASK  # noqa: E402
import lend_health_tg as LH  # noqa: E402
import receipts_ledger_tg as RL  # noqa: E402

import stable_peg_tg as SP  # noqa: E402
for m in (SH, ASK, LH, RL, SP):
    m.SYNC = True
MODE = {"mode": "public", "user_cooldown_seconds": 0, "fetch": False}
SH.cfg = lambda: dict(MODE)
SENT = []


def fake_act(method, why, **params):
    SENT.append({"method": method, "why": why, "params": params})
    return {"ok": True, "dry_run": True, "result": {"message_id": 1}}


bot.act = fake_act
bot.api = lambda method, **p: {"ok": True, "result": []}
ADMIN = 424242
bot.admin_ids = lambda: {ADMIN}
mid = [700]
uid = [980000]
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
    if not s:
        s = [c for c in sent if c["method"] == "sendMessage"]
    return s[-1]["params"] if s else {}


def moderated(sent):
    return any(c["method"] in ("deleteMessage", "banChatMember") for c in sent)


def label_safe(t):
    return not re.search(r"@[A-Za-z0-9_]", t) and "http" not in t and "NFA" in t


p = reply(run("/shield", thread=55))
t = p.get("text", "")
chk("/shield -> status", "AGENT SHIELD" in t and "Status:" in t, t[:300])
chk("/shield lists API endpoints", "/v1/lendhealth/{wallet}" in t and "/openapi.json" in t, t[:600])
chk("/shield label-safe", label_safe(t), t[:300])
chk("/shield replies in same topic", p.get("message_thread_id") == 55, p)
chk("/shield replies to the asker", (p.get("reply_parameters") or {}).get("message_id") == mid[0], p)

t = reply(run("/agentshield")).get("text", "")
chk("/agentshield alias -> status", "AGENT SHIELD" in t, t[:200])

t = reply(run("/shield@" + str(getattr(bot, "BOT_USER", "bot")))).get("text", "")
chk("/shield@bot works", "AGENT SHIELD" in t, t[:200])

t = reply(run("/shield @belemradio")).get("text", "")
chk("/shield @caller -> caller ledger", "CALLER LEDGER: belemradio" in t, t[:300])
chk("/shield caller label-safe", label_safe(t), t[:300])

t = reply(run("/shield $PQC")).get("text", "")
chk("/shield $TICKER -> receipts", "RECEIPTS: $PQC" in t, t[:300])

t = reply(run("/shield bonfida.sol")).get("text", "")
chk("/shield name.sol -> .sol name check", ".SOL NAME CHECK" in t, t[:300])

t = reply(run("/shield USDC")).get("text", "")
chk("/shield USDC -> peg check", "STABLECOIN PEG" in t, t[:300])

t = reply(run("/shield HQYw7QyYPgx89KpQCPQpMqxacJbMfyyekx6hcTLsR91T")).get("text", "")
chk("/shield wallet -> lend health", "LEND HEALTH" in t, t[:300])

sent = run("/shield guaranteed 10% daily AI trading bot")
t = reply(sent).get("text", "")
chk("/shield pitch -> bot detector", "TRADING-BOT CHECK" in t and "High" in t, t[:300])

sent = run("/shield https://example.com/ai-trading-bot")
chk("/shield link not moderated", not moderated(sent), [c["method"] for c in sent])
chk("/shield link answered", "TRADING-BOT CHECK" in reply(sent).get("text", ""), reply(sent).get("text", "")[:200])

t = reply(run("/shield is belemradio reliable?")).get("text", "")
chk("/shield question -> Ask Costco Cat", "ASK COSTCO CAT" in t, t[:300])

t = reply(run("/shield zzzqqqxx")).get("text", "")
chk("/shield unknown name -> no record", "No record" in t, t[:300])

seed = " ".join(["abandon"] * 11 + ["about"])
t = reply(run("/shield " + seed)).get("text", "")
chk("seed phrase refused", "seed phrase" in t, t[:250])
chk("seed phrase not echoed", "abandon" not in t, t[:250])
t = reply(run("/shield " + "5" * 88)).get("text", "")
chk("base58 private key refused", "seed phrase or private key" in t and "5" * 88 not in t, t[:250])

# existing commands stay intact
t = reply(run("/ask is belemradio reliable?")).get("text", "")
chk("/ask still replies", "CALLER LEDGER: belemradio" in t, t[:200])
t = reply(run("/ledger belemradio")).get("text", "")
chk("/ledger still replies", "CALLER LEDGER: belemradio" in t, t[:200])
t = reply(run("/lendhealth")).get("text", "")
chk("/lendhealth still replies", "lend health" in t.lower(), t[:200])
t = reply(run("/peg")).get("text", "")
chk("/peg still replies", bool(t), t[:200])
t = reply(run("/help")).get("text", "")
chk("/help still replies", bool(t))
chk("/shielded is not /shield", not SH.handles("shielded"))

p = reply(run("/tools"))
t = p.get("text", "")
cbs = [b.get("callback_data") for row in __import__("tools_menu_testutil").expand((p.get("reply_markup") or {}).get("inline_keyboard", [])) for b in row]
chk("/tools shows Agent Shield button", "shield:how" in cbs, cbs)
chk("/tools still shows earlier buttons", all(x in cbs for x in ("ledger:how", "lendhealth:how", "peg:how", "solname:how",
                                                                  "askccat:how", "botcheck:how")), cbs)
chk("/tools text mentions /shield", "/shield" in t, t[-900:])
chk("/tools text under Telegram limit", len(t) <= 4096, len(t))

MODE["mode"] = "off"
chk("mode off: /shield ignored", not reply(run("/shield")))
p = reply(run("/tools"))
cbs = [b.get("callback_data") for row in __import__("tools_menu_testutil").expand((p.get("reply_markup") or {}).get("inline_keyboard", [])) for b in row]
chk("/tools hides Agent Shield button when off", "shield:how" not in cbs, cbs)
MODE["mode"] = "admins"
chk("mode admins: non-admin ignored", not reply(run("/shield")))
chk("mode admins: admin answered", "AGENT SHIELD" in reply(run("/shield", user=ADMIN)).get("text", ""))
MODE["mode"] = "public"

SENT.clear()
cb = {"id": "cbshield", "from": {"id": 778201}, "data": "shield:how",
      "message": {"message_id": 42, "chat": {"id": bot.CHAT_ID}, "message_thread_id": 9, "is_topic_message": True}}
bot.process(bot.load_state(), {"callback_query": cb})
acks = [c for c in SENT if c["method"] == "answerCallbackQuery"]
msgs = [c for c in SENT if c["method"] == "sendMessage"]
chk("menu tap answered", len(acks) == 1)
chk("menu tap posts how-to in same topic", msgs and "AGENT SHIELD" in msgs[-1]["params"]["text"]
    and msgs[-1]["params"].get("message_thread_id") == 9, msgs)

SENT.clear()
cb = {"id": "cbask", "from": {"id": 778202}, "data": "askccat:how",
      "message": {"message_id": 43, "chat": {"id": bot.CHAT_ID}, "message_thread_id": 9, "is_topic_message": True}}
bot.process(bot.load_state(), {"callback_query": cb})
msgs = [c for c in SENT if c["method"] == "sendMessage"]
chk("Ask Costco Cat menu tap still works", msgs and "ASK COSTCO CAT" in msgs[-1]["params"].get("text", ""), msgs)

SENT.clear()
bot.process(bot.load_state(), {"message": gmsg("guaranteed profit, dm me", 555002)})
chk("plain scam message without command still moderated", moderated(SENT), [c["method"] for c in SENT])

MODE["user_cooldown_seconds"] = 20
SH._cool.clear()
u = 991333
run("/shield", user=u)
second = reply(run("/shield", user=u))
chk("per-user cooldown suppresses immediate repeat", not second, second)
MODE["user_cooldown_seconds"] = 0

print("\n%d checks, %d failure(s)" % (checks[0], len(fails)))
shutil.rmtree(tmp, ignore_errors=True)
sys.exit(1 if fails else 0)
