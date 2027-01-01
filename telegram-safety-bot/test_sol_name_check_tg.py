#!/usr/bin/env python3
"""Offline checks for /solname /namecheck (.SOL Name Check) inside bot.py.
Telegram API mocked, DRY_RUN forced, temp state files, fake Solana chain (no network). Nothing is posted."""
import base64
import os
import re
import sys
import tempfile
import time

os.environ["DRY_RUN"] = "1"
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
tmp = tempfile.mkdtemp(prefix="snc_tg_test_")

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
import sol_name_check_tg as SN  # noqa: E402
import fake_bot_detector_tg as FB  # noqa: E402
import receipts_ledger_tg as RL  # noqa: E402
from snc import keys, resolve as R  # noqa: E402

SN.SYNC = True
FB.SYNC = True
RL.SYNC = True
MODE = {"mode": "public", "user_cooldown_seconds": 20, "lookalikes": True}
SN.cfg = lambda: dict(MODE)
FB.cfg = lambda: {"mode": "public", "user_cooldown_seconds": 20, "fetch": False}
SENT = []

A = "Fw1ETanDZafof7xEULsnq9UY6o71Tpds89tNwPkWLb1v"
B = "86xCnPeV69n6t3DnyGvkKobf9FdN2H9oiVDdaMpo2MMY"
CHAIN = {}


def acct(data, owner):
    return {"data": [base64.b64encode(data).decode(), "base64"], "owner": owner}


def add_domain(domain, owner):
    k, parent, _ = R.domain_key(domain)
    CHAIN[keys.b58encode(k)] = acct(parent + keys.b58decode(owner) + bytes(32) + b"\0" * 8,
                                    keys.b58encode(R.NAME_PROGRAM))
    return k


add_domain("toly", B)
add_domain("to1y", A)
k = add_domain("couponvault", A)
CHAIN[keys.b58encode(R.primary_key(A))] = acct(bytes([4]) + k, keys.b58encode(R.NAME_OFFERS))
nm = b"couponvault"
CHAIN[keys.b58encode(R.reverse_key(k))] = acct(bytes(96) + len(nm).to_bytes(4, "little") + nm,
                                              keys.b58encode(R.NAME_PROGRAM))
RPC_DOWN = {"down": False}


def fake_gma(ks):
    if RPC_DOWN["down"]:
        raise R.RPC.RpcError("all Solana RPC endpoints failed")
    return [CHAIN.get(x) for x in ks]


R.RPC.get_multiple_accounts = fake_gma


def fake_act(method, why, **params):
    SENT.append({"method": method, "why": why, "params": params})
    return {"ok": True, "dry_run": True, "result": {"message_id": 1}}


bot.act = fake_act
bot.api = lambda method, **p: {"ok": True, "result": []}
ADMIN = 424242
bot.admin_ids = lambda: {ADMIN}
mid = [500]
uid = [910000]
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
    return (not re.search(r"@[A-Za-z0-9_]", t) and "http" not in t and "Not financial advice" in t)


p = reply(run("/solname toly.sol", thread=55))
t = p.get("text", "")
chk("/solname name -> shows full wallet it pays", B in t and "is registered" in t, t[:300])
chk("/solname lookalike warning for to1y", "LOOKALIKE WARNING" in t and "to1y[.]sol" in t and A in t, t)
chk("/solname label-safe", label_safe(t), t)
chk("/solname replies in same topic", p.get("message_thread_id") == 55, p)
chk("/solname replies to the asker", (p.get("reply_parameters") or {}).get("message_id") == mid[0], p)

t = reply(run("/namecheck toly")).get("text", "")
chk("/namecheck alias works", B in t, t[:200])

sent = run("/solname " + A)
t = reply(sent).get("text", "")
chk("/solname wallet -> primary name", "couponvault[.]sol" in t, t[:400])
chk("wallet inside /solname is answered, not moderated", bool(t) and not any(
    c["method"] in ("deleteMessage", "banChatMember") for c in sent), [c["method"] for c in sent])

t = reply(run("/solname notreallyregisteredxyz.sol")).get("text", "")
chk("unregistered name says NOT registered", "NOT registered" in t, t[:300])

t = reply(run("/solname")).get("text", "")
chk("/solname with no argument -> usage", "/solname bonfida.sol" in t and "/namecheck" in t, t)
t = reply(run("/solname@CostcopussycatCCAT_bot toly")).get("text", "")
chk("/solname@bot works", B in t, t[:100])
t = reply(run("/solname hello world")).get("text", "")
chk("invalid input -> friendly hint", "doesn't look like" in t, t)

RPC_DOWN["down"] = True
t = reply(run("/solname toly")).get("text", "")
chk("RPC down -> try again message", "try again" in t, t)
RPC_DOWN["down"] = False

u = 223344
reply(run("/solname toly", user=u))
again = reply(run("/solname toly", user=u))
chk("per-user cooldown suppresses rapid repeat", again == {}, again)
a1 = reply(run("/solname toly", user=ADMIN))
a2 = reply(run("/solname toly", user=ADMIN))
chk("admins skip cooldown", bool(a1) and bool(a2))

MODE["mode"] = "off"
chk("mode off -> /solname ignored (unknown command)", reply(run("/solname toly")) == {})
MODE["mode"] = "admins"
chk("mode admins -> member ignored", reply(run("/solname toly")) == {})
chk("mode admins -> admin served", B in reply(run("/solname toly", user=ADMIN)).get("text", ""))
MODE["mode"] = "public"

# existing commands still work
t = reply(run("/botcheck guaranteed 10% daily AI bot")).get("text", "")
chk("/botcheck still answered", "Scam risk:" in t, t[:200])
sent = run("/ledger")
t = " ".join(c["params"].get("text", "") for c in sent if c["method"] == "sendMessage")
chk("/ledger still answered", "receipts ledger" in t.lower(), t[:200])
p = reply(run("/tools"))
kb = __import__("tools_menu_testutil").expand((p.get("reply_markup") or {}).get("inline_keyboard", []))
cbs = [b.get("callback_data") for row in kb for b in row if b.get("callback_data")]
urls = [b.get("url") for row in kb for b in row if b.get("url")]
chk("/tools shows .SOL Name Check button when public", "solname:how" in cbs, cbs)
chk("/tools keeps Bot Detector button", "botcheck:how" in cbs, cbs)
chk("/tools keeps Receipts Ledger button", "ledger:how" in cbs, cbs)
chk("/tools keeps 6 web tool buttons", len(urls) == 6, urls)
chk("/tools text mentions /solname", "/solname" in p.get("text", ""), p.get("text", "")[-600:])
chk("/tools reply under Telegram limit", len(p.get("text", "")) <= 4096, len(p.get("text", "")))
MODE["mode"] = "off"
p = reply(run("/tools"))
cbs = [b.get("callback_data") for row in __import__("tools_menu_testutil").expand((p.get("reply_markup") or {}).get("inline_keyboard", [])) for b in row]
chk("/tools hides .SOL Name Check button when off", "solname:how" not in cbs, cbs)
MODE["mode"] = "public"
chk("/help still replies", bool(reply(run("/help")).get("text", "")))

SENT.clear()
cb = {"id": "cb1", "from": {"id": 777001}, "data": "solname:how",
      "message": {"message_id": 42, "chat": {"id": bot.CHAT_ID}, "message_thread_id": 9, "is_topic_message": True}}
bot.process(bot.load_state(), {"callback_query": cb})
acks = [c for c in SENT if c["method"] == "answerCallbackQuery"]
msgs = [c for c in SENT if c["method"] == "sendMessage"]
chk("menu tap answered", len(acks) == 1)
chk("menu tap posts how-to in same topic", msgs and ".SOL NAME CHECK" in msgs[-1]["params"]["text"]
    and msgs[-1]["params"].get("message_thread_id") == 9, msgs)

SENT.clear()
cb = {"id": "cb2", "from": {"id": 777002}, "data": "botcheck:how",
      "message": {"message_id": 43, "chat": {"id": bot.CHAT_ID}, "message_thread_id": 9, "is_topic_message": True}}
bot.process(bot.load_state(), {"callback_query": cb})
msgs = [c for c in SENT if c["method"] == "sendMessage"]
chk("Bot Detector menu tap still works", msgs and "BOT DETECTOR" in msgs[-1]["params"]["text"], msgs)

SENT.clear()
bot.process(bot.load_state(), {"message": gmsg("guaranteed profit, dm me", 555001)})
chk("plain scam message without command still moderated", any(c["method"] in ("deleteMessage", "banChatMember") for c in SENT),
    [c["method"] for c in SENT])

print("\n%d failure(s)" % len(fails))
shutil.rmtree(tmp, ignore_errors=True)
sys.exit(1 if fails else 0)
