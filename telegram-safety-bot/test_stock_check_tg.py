#!/usr/bin/env python3
"""Offline checks for /stock /stockcheck (Tokenized Stock Check) inside bot.py.
Telegram API mocked, DRY_RUN forced, temp state files, saved Jupiter/RPC samples (no network). Nothing is posted."""
import json
import os
import re
import sys
import tempfile
import time

os.environ["DRY_RUN"] = "1"
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
tmp = tempfile.mkdtemp(prefix="stock_tg_test_")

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
import stock_check_tg as SC  # noqa: E402
import stable_peg_tg as SP  # noqa: E402
import agent_shield_tg as AS  # noqa: E402
from sc import net as NET  # noqa: E402

SC.SYNC = True
SP.SYNC = True
AS.SYNC = True
MODE = {"mode": "public", "user_cooldown_seconds": 20}
SC.cfg = lambda: dict(MODE)
SENT = []
SAMPLES = "/workspace/tools/stock-check/samples"
TSLAX = "XsDoVfqeBukxuZHWhdvWHBhgEHjGNst4MLodqsJHzoB"
NVDA_COPY = "CcbcfCwriT3xXuVi6y71t8e6fKt7trshEYqwH6Cmpump"
DOWN = {"down": False}


def fake_search(q):
    if DOWN["down"]:
        raise NET.NetError("down")
    path = os.path.join(SAMPLES, "search_%s.json" % q)
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def fake_mint(m):
    if DOWN["down"]:
        raise NET.NetError("down")
    path = os.path.join(SAMPLES, "mint_%s.json" % m)
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as f:
        v = json.load(f)["result"]["value"]
    if v is None:
        return None
    return {"owner": v["owner"], "info": v["data"]["parsed"]["info"]}


NET.jup_search = fake_search
NET.mint_account = fake_mint


def fake_act(method, why, **params):
    SENT.append({"method": method, "why": why, "params": params})
    return {"ok": True, "dry_run": True, "result": {"message_id": 1}}


bot.act = fake_act
bot.api = lambda method, **p: {"ok": True, "result": []}
ADMIN = 424242
bot.admin_ids = lambda: {ADMIN}
mid = [500]
uid = [940000]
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


p = reply(run("/stock TSLAx", thread=55))
t = p.get("text", "")
chk("/stock TSLAx -> real issuer mint", "REAL issuer token" in t and TSLAX in t, t[:300])
chk("/stock TSLAx lists unverified copies", "NOT verified" in t and "27cA5EVihCXiY1zqTfcuiTDM1fsNVT6tt4Jc8YCypump" in t, t)
chk("/stock label-safe", label_safe(t), t)
chk("/stock replies in same topic", p.get("message_thread_id") == 55, p)
chk("/stock replies to the asker", (p.get("reply_parameters") or {}).get("message_id") == mid[0], p)
chk("/stock reply under Telegram limit", 0 < len(t) <= 4096, len(t))

t = reply(run("/stockcheck $NVDAx")).get("text", "")
chk("/stockcheck alias + $ ticker works", "Xsc9qvGR1efVDFGLrVsmkzv3qi45LTBjeUKSPmx9qEh" in t, t[:300])

t = reply(run("/stock TSLA")).get("text", "")
chk("/stock TSLA also finds TSLAx", TSLAX in t, t[:300])

t = reply(run("/stock@CostcopussycatCCAT_bot TSLAx")).get("text", "")
chk("/stock@bot works", TSLAX in t, t[:100])

t = reply(run("/stock")).get("text", "")
chk("/stock with no argument -> how to use", "/stock TSLAx" in t, t[:300])

sent = run("/stock " + NVDA_COPY)
t = reply(sent).get("text", "")
chk("/stock <copy mint> -> NOT THE REAL ONE + real mint", "NOT THE REAL ONE" in t and
    "Xsc9qvGR1efVDFGLrVsmkzv3qi45LTBjeUKSPmx9qEh" in t, t[:400])
chk("mint inside /stock is answered, not moderated", bool(t) and not any(
    c["method"] in ("deleteMessage", "banChatMember") for c in sent), [c["method"] for c in sent])

sent = run("/stockcheck " + TSLAX)
t = reply(sent).get("text", "")
chk("/stockcheck <real mint> -> REAL, controls explained", "REAL: this is a verified" in t and "expected" in t and
    not any(c["method"] in ("deleteMessage", "banChatMember") for c in sent), t[:400])

t = reply(run("/stock hello world!")).get("text", "")
chk("invalid input -> friendly hint", "Send just one ticker" in t, t)

seed = " ".join(["abandon"] * 11 + ["about"])
t = reply(run("/stock " + seed)).get("text", "")
chk("seed phrase refused and never echoed", "NOT checked" in t and "abandon" not in t, t)

DOWN["down"] = True
t = reply(run("/stock TSLAx")).get("text", "")
chk("search down -> known issuer list fallback", TSLAX in t and "unavailable" in t, t[:300])
DOWN["down"] = False

u = 223356
reply(run("/stock TSLAx", user=u))
again = reply(run("/stock TSLAx", user=u))
chk("per-user cooldown suppresses rapid repeat", again == {}, again)
a1 = reply(run("/stock TSLAx", user=ADMIN))
a2 = reply(run("/stock TSLAx", user=ADMIN))
chk("admins skip cooldown", bool(a1) and bool(a2))

MODE["mode"] = "off"
chk("mode off -> /stock ignored (unknown command)", reply(run("/stock TSLAx")) == {})
MODE["mode"] = "admins"
chk("mode admins -> member ignored", reply(run("/stock TSLAx")) == {})
chk("mode admins -> admin served", TSLAX in reply(run("/stock TSLAx", user=ADMIN)).get("text", ""))
MODE["mode"] = "public"

# menu button
SENT.clear()
bot.process(bot.load_state(), {"callback_query": {"id": "cb1", "from": {"id": 555001, "first_name": "T"},
            "data": "stock:how", "message": gmsg("/tools", 555001, 55)}})
texts = [c["params"].get("text", "") for c in SENT if c["method"] == "sendMessage"]
chk("/tools button tap -> how-to posted", any("/stock TSLAx" in x for x in texts), SENT)
chk("button tap answered", any(c["method"] == "answerCallbackQuery" for c in SENT), SENT)

# existing commands still work
p = reply(run("/tools"))
kb = __import__("tools_menu_testutil").expand((p.get("reply_markup") or {}).get("inline_keyboard", []))
flat = [b for row in kb for b in row]
chk("/tools shows Tokenized Stock Check button", any(b.get("callback_data") == "stock:how" for b in flat), flat)
chk("/tools still shows Stablecoin Peg + Agent Shield buttons",
    any(b.get("callback_data") == "peg:how" for b in flat) and any(b.get("callback_data") == "shield:how" for b in flat), flat)
chk("/tools text mentions /stock", "/stock <ticker or mint>" in p.get("text", ""), p.get("text", "")[-600:])
chk("/tools text under Telegram limit", len(p.get("text", "")) <= 4096, len(p.get("text", "")))
MODE["mode"] = "off"
p = reply(run("/tools"))
flat = [b for row in __import__("tools_menu_testutil").expand((p.get("reply_markup") or {}).get("inline_keyboard", [])) for b in row]
chk("button hidden while stock_check is off", not any(b.get("callback_data") == "stock:how" for b in flat), flat)
MODE["mode"] = "public"

t = reply(run("/peg")).get("text", "")
chk("/peg still answered", "STABLECOIN PEG CHECK" in t, t[:200])
t = reply(run("/shield")).get("text", "")
chk("/shield still answered", "AGENT SHIELD" in t.upper(), t[:200])
t = reply(run("/help")).get("text", "")
chk("/help still answered", bool(t), t[:100])


print("RESULT: %s" % ("ALL PASS" if not fails else "FAILED: " + ", ".join(fails)))
sys.exit(1 if fails else 0)
