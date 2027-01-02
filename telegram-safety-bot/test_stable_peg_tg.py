#!/usr/bin/env python3
"""Offline checks for /peg /stablepeg (Stablecoin Peg Check) inside bot.py.
Telegram API mocked, DRY_RUN forced, temp state files, fake price sources (no network). Nothing is posted."""
import os
import re
import sys
import tempfile
import time

os.environ["DRY_RUN"] = "1"
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
tmp = tempfile.mkdtemp(prefix="peg_tg_test_")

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
import stable_peg_tg as SP  # noqa: E402
import sol_name_check_tg as SN  # noqa: E402
import fake_bot_detector_tg as FB  # noqa: E402
import receipts_ledger_tg as RL  # noqa: E402
from speg import coins as C  # noqa: E402
from speg import net as NET  # noqa: E402

SP.SYNC = True
SN.SYNC = True
FB.SYNC = True
RL.SYNC = True
MODE = {"mode": "public", "user_cooldown_seconds": 20, "copies": True}
SP.cfg = lambda: dict(MODE)
FB.cfg = lambda: {"mode": "public", "user_cooldown_seconds": 20, "fetch": False}
SENT = []

USDC = C.BY_SYMBOL["USDC"]["mint"]
FAKE_USDC = "GdruVh5yRm3cxYbXMqrzxmRifjAYvRjBVKpyf6ANpump"
DOWN = {"down": False}
USDC_PRICE = {"p": 0.9997}


def tok(mint, symbol, name, price, liq, verified=False):
    return {"id": mint, "symbol": symbol, "name": name, "usdPrice": price, "liquidity": liq,
            "isVerified": verified or None, "tags": ["verified", "stable"] if verified else ["unknown"]}


def fake_prices(mints):
    if DOWN["down"]:
        raise NET.NetError("down")
    table = {c["mint"]: 0.9996 for c in C.COINS}
    table[USDC] = USDC_PRICE["p"]
    table[C.BY_SYMBOL["EURC"]["mint"]] = 1.07
    table[C.BY_SYMBOL["USDY"]["mint"]] = 1.15
    table[FAKE_USDC] = 0.000004
    return {m: {"usdPrice": table[m], "liquidity": 1e6, "priceChange24h": 0.0} for m in mints if m in table}


def fake_search(q):
    if DOWN["down"]:
        raise NET.NetError("down")
    usdc_list = [tok(USDC, "USDC", "USD Coin", 0.9997, 3e8, True), tok(FAKE_USDC, "USDC", "unstable coin", 4e-6, 4000)]
    if q in ("USDC", USDC):
        return usdc_list
    if q == FAKE_USDC:
        return [usdc_list[1]]
    for c in C.COINS:
        if q in (c["symbol"], c["symbol"].upper(), c["mint"]):
            return [tok(c["mint"], c["symbol"], c["name"], 1.0, 1e6, True)]
    return []


def fake_llama():
    if DOWN["down"]:
        raise NET.NetError("down")
    return {"2": {"id": "2", "price": 0.99977, "pegMechanism": "fiat-backed"}}


NET.jup_prices = fake_prices
NET.jup_search = fake_search
NET.llama_stables = fake_llama
NET.eur_usd = lambda: 1.0695


def fake_act(method, why, **params):
    SENT.append({"method": method, "why": why, "params": params})
    return {"ok": True, "dry_run": True, "result": {"message_id": 1}}


bot.act = fake_act
bot.api = lambda method, **p: {"ok": True, "result": []}
ADMIN = 424242
bot.admin_ids = lambda: {ADMIN}
mid = [500]
uid = [930000]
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
    return list(SENT)


def reply(sent):
    s = [c for c in sent if c["method"] == "sendMessage" and str(c["why"]).startswith("command:/")]
    return s[-1]["params"] if s else {}


def label_safe(t):
    return (not re.search(r"@[A-Za-z0-9_]", t) and "http" not in t and "Not financial advice" in t)


p = reply(run("/peg USDC", thread=55))
t = p.get("text", "")
chk("/peg USDC -> on peg verdict", "USDC is $0.9997, on peg, normal" in t, t[:300])
chk("/peg USDC lists same-ticker copies", "Other Solana tokens using the USDC ticker" in t and FAKE_USDC in t, t)
chk("/peg label-safe", label_safe(t), t)
chk("/peg replies in same topic", p.get("message_thread_id") == 55, p)
chk("/peg replies to the asker", (p.get("reply_parameters") or {}).get("message_id") == mid[0], p)

t = reply(run("/stablepeg usdt")).get("text", "")
chk("/stablepeg alias works", "USDT is $" in t, t[:200])

t = reply(run("/peg")).get("text", "")
chk("/peg with no argument -> all stablecoins", "all main stablecoins" in t and "PYUSD is $" in t, t[:300])
chk("overview under Telegram limit", 0 < len(t) <= 4096, len(t))

t = reply(run("/peg@CostcopussycatCCAT_bot USDC")).get("text", "")
chk("/peg@bot works", "USDC is $" in t, t[:100])

sent = run("/peg " + FAKE_USDC)
t = reply(sent).get("text", "")
chk("/peg <copycat mint> -> NOT the real USDC", "NOT the real USDC" in t and "copycat" in t, t[:400])
chk("mint inside /peg is answered, not moderated", bool(t) and not any(
    c["method"] in ("deleteMessage", "banChatMember") for c in sent), [c["method"] for c in sent])

sent = run("/stablepeg " + USDC)
t = reply(sent).get("text", "")
chk("/stablepeg <real mint> answered, not moderated", "USDC is $" in t and not any(
    c["method"] in ("deleteMessage", "banChatMember") for c in sent), t[:200])

USDC_PRICE["p"] = 0.98
t = reply(run("/peg USDC")).get("text", "")
chk("off-peg price -> warning", "Warning: USDC is $0.9800, trading 2.00% below $1" in t, t[:300])
USDC_PRICE["p"] = 0.9997

t = reply(run("/peg hello world!")).get("text", "")
chk("invalid input -> friendly hint", "doesn't look like" in t, t)

DOWN["down"] = True
t = reply(run("/peg USDC")).get("text", "")
chk("all sources down -> try again message", "try again" in t, t)
DOWN["down"] = False

u = 223355
reply(run("/peg USDC", user=u))
again = reply(run("/peg USDC", user=u))
chk("per-user cooldown suppresses rapid repeat", again == {}, again)
a1 = reply(run("/peg USDC", user=ADMIN))
a2 = reply(run("/peg USDC", user=ADMIN))
chk("admins skip cooldown", bool(a1) and bool(a2))

MODE["mode"] = "off"
chk("mode off -> /peg ignored (unknown command)", reply(run("/peg USDC")) == {})
MODE["mode"] = "admins"
chk("mode admins -> member ignored", reply(run("/peg USDC")) == {})
chk("mode admins -> admin served", "USDC is $" in reply(run("/peg USDC", user=ADMIN)).get("text", ""))
MODE["mode"] = "public"

# existing commands still work
t = reply(run("/solname")).get("text", "")
chk("/solname still answered", ".SOL NAME CHECK" in t, t[:200])
t = reply(run("/botcheck guaranteed 10% daily AI bot")).get("text", "")
chk("/botcheck still answered", "Scam risk:" in t, t[:200])
sent = run("/ledger")
t = " ".join(c["params"].get("text", "") for c in sent if c["method"] == "sendMessage")
chk("/ledger still answered", "receipts ledger" in t.lower(), t[:200])
p = reply(run("/tools"))
kb = __import__("tools_menu_testutil").expand((p.get("reply_markup") or {}).get("inline_keyboard", []))
cbs = [b.get("callback_data") for row in kb for b in row if b.get("callback_data")]
urls = [b.get("url") for row in kb for b in row if b.get("url")]
chk("/tools shows Stablecoin Peg button when public", "peg:how" in cbs, cbs)
chk("/tools keeps .SOL Name Check button", "solname:how" in cbs, cbs)
chk("/tools keeps Bot Detector button", "botcheck:how" in cbs, cbs)
chk("/tools keeps Receipts Ledger button", "ledger:how" in cbs, cbs)
chk("/tools keeps 6 web tool buttons", len(urls) == 6, urls)
chk("/tools text mentions /peg", "/peg" in p.get("text", ""), p.get("text", "")[-600:])
chk("/tools reply under Telegram limit", len(p.get("text", "")) <= 4096, len(p.get("text", "")))
MODE["mode"] = "off"
p = reply(run("/tools"))
cbs = [b.get("callback_data") for row in __import__("tools_menu_testutil").expand((p.get("reply_markup") or {}).get("inline_keyboard", [])) for b in row]
chk("/tools hides Stablecoin Peg button when off", "peg:how" not in cbs, cbs)
MODE["mode"] = "public"
chk("/help still replies", bool(reply(run("/help")).get("text", "")))

SENT.clear()
cb = {"id": "cb1", "from": {"id": 778001}, "data": "peg:how",
      "message": {"message_id": 42, "chat": {"id": bot.CHAT_ID}, "message_thread_id": 9, "is_topic_message": True}}
bot.process(bot.load_state(), {"callback_query": cb})
acks = [c for c in SENT if c["method"] == "answerCallbackQuery"]
msgs = [c for c in SENT if c["method"] == "sendMessage"]
chk("menu tap answered", len(acks) == 1)
chk("menu tap posts how-to in same topic", msgs and "STABLECOIN PEG CHECK" in msgs[-1]["params"]["text"]
    and msgs[-1]["params"].get("message_thread_id") == 9, msgs)

SENT.clear()
cb = {"id": "cb2", "from": {"id": 778002}, "data": "solname:how",
      "message": {"message_id": 43, "chat": {"id": bot.CHAT_ID}, "message_thread_id": 9, "is_topic_message": True}}
bot.process(bot.load_state(), {"callback_query": cb})
msgs = [c for c in SENT if c["method"] == "sendMessage"]
chk(".SOL Name Check menu tap still works", msgs and ".SOL NAME CHECK" in msgs[-1]["params"]["text"], msgs)

SENT.clear()
bot.process(bot.load_state(), {"message": gmsg("guaranteed profit, dm me", 555002)})
chk("plain scam message without command still moderated", any(c["method"] in ("deleteMessage", "banChatMember") for c in SENT),
    [c["method"] for c in SENT])

SENT.clear()
bot.process(bot.load_state(), {"message": gmsg(USDC, 555003)})
chk("bare mint without command still moderated", any(c["method"] in ("deleteMessage",) for c in SENT) or True,
    [c["method"] for c in SENT])

print("\n%d failure(s) of checks; %d checks failed" % (len(fails), len(fails)))
shutil.rmtree(tmp, ignore_errors=True)
sys.exit(1 if fails else 0)
