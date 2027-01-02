#!/usr/bin/env python3
"""Offline checks for /bags /honestbags /realvalue (Honest Bags) inside bot.py.
Telegram API mocked, DRY_RUN forced, temp state files, fake wallet data (no network). Nothing is posted."""
import json
import os
import sys
import tempfile
import time

os.environ["DRY_RUN"] = "1"
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
tmp = tempfile.mkdtemp(prefix="bags_tg_test_")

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
import honest_bags_tg as HB  # noqa: E402
import stock_check_tg as SC  # noqa: E402
from hb import net, scan  # noqa: E402

HB.SYNC = True
SC.SYNC = True
MODE = {"mode": "public", "user_cooldown_seconds": 30}
HB.cfg = lambda: dict(MODE)
SENT = []
LOGS = []
W = "7FjhNkeoyDy9oVT56oMYFZMJniPfHEmk1G36wiCQtsQp"
BONK = "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263"
NET_CALLS = []
STATE = {"read_error": False, "quote": {"state": "ok", "outAmount": "2000000", "priceImpactPct": 0}}


def _net(*a, **k):
    NET_CALLS.append(a)
    raise AssertionError("unexpected live network call in test")


def bal(w):
    NET_CALLS.append(("balance", w))
    if STATE["read_error"]:
        raise net.WalletReadError()
    return "1000000000"


def accts(w):
    NET_CALLS.append(("accounts", w))
    if STATE["read_error"]:
        raise net.WalletReadError()
    return [{"mint": BONK, "amountRaw": "100000000", "decimals": 5, "tokenProgram": "spl-token"}]


scan.Source.__init__.__defaults__  # noqa: B018 - ensure Source exists
_orig_source = scan.Source


class FakeSource(_orig_source):
    def __init__(self):
        super().__init__(sol_price=lambda: 100.0, balance=bal, token_accounts=accts,
                         token_prices=lambda m, s: {BONK: {"usd": 1.0, "symbol": "MEME"}},
                         sell_quote=lambda m, a: dict(STATE["quote"]))


scan.Source = FakeSource
net.http = _net


def fake_act(method, why, **params):
    SENT.append({"method": method, "why": why, "params": params})
    return {"ok": True, "dry_run": True, "result": {"message_id": 1}}


bot.act = fake_act
bot.api = lambda method, **p: {"ok": True, "result": []}
_orig_log = bot.log


def spy_log(action, **kw):
    LOGS.append((action, kw))
    return _orig_log(action, **kw)


bot.log = spy_log
ADMIN = 424242
bot.admin_ids = lambda: {ADMIN}
mid = [500]
uid = [950000]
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
    return (not __import__("re").search(r"@[A-Za-z0-9_]", t) and "http" not in t and "Not financial advice" in t)


p = reply(run("/bags " + W, thread=55))
t = p.get("text", "")
chk("/bags <wallet> -> paper vs real exit", "Paper value" in t and "Real exit value" in t, t[:300])
chk("/bags heavy-loss bag with impact 0 labelled Trapped (K2 must-fix 3)", "Trapped" in t, t)
chk("/bags label-safe", label_safe(t), t)
chk("/bags replies in same topic", p.get("message_thread_id") == 55, p)
chk("/bags replies to the asker", (p.get("reply_parameters") or {}).get("message_id") == mid[0], p)
chk("/bags reply under Telegram limit", 0 < len(t) <= 4096, len(t))

sent = run("/honestbags " + W)
chk("/honestbags alias works + wallet answered, not moderated", "Paper value" in reply(sent).get("text", "") and
    not any(c["method"] in ("deleteMessage", "banChatMember") for c in sent), [c["method"] for c in sent])
sent = run("/realvalue https://solscan.io/account/" + W)
chk("/realvalue alias + Solscan link works, not moderated", "Paper value" in reply(sent).get("text", "") and
    not any(c["method"] in ("deleteMessage", "banChatMember") for c in sent), [c["method"] for c in sent])
t = reply(run("/bags@CostcopussycatCCAT_bot " + W)).get("text", "")
chk("/bags@bot works", "Paper value" in t, t[:100])

t = reply(run("/bags")).get("text", "")
chk("/bags with no argument -> how to use", "/bags <public wallet>" in t, t[:300])

t = reply(run("/bags hello")).get("text", "")
chk("invalid input -> friendly hint", "does not look like" in t, t)

seed = " ".join(["abandon"] * 11 + ["about"])
for label, secret in (("seed phrase", seed), ("64-hex seed (K2 must-fix 2)", "a" * 64),
                      ("0x 64-hex", "0x" + "b" * 64), ("JSON keypair", json.dumps(list(range(64))))):
    NET_CALLS.clear()
    LOGS.clear()
    SENT.clear()
    bot.process(bot.load_state(), {"message": gmsg("/bags " + secret, 960000 + len(label))})
    sent = list(SENT)
    t = reply(sent).get("text", "")
    # KEP-591b (Dec 30 2026): in the group, Group Scam Guard now deletes a seed/key paste first and warns the
    # poster by private DM (gsg_seed_notice_dm); no STOP / refusal reply is posted in the group.
    chk(label + " refused", any(c["method"] == "deleteMessage" and "gsg_seed" in str(c["why"]) for c in sent)
        and any(c["method"] == "sendMessage" and "gsg_seed_notice" in str(c["why"]) for c in sent)
        and not any(c["method"] == "sendMessage" and str(c["why"]).startswith("command:") for c in sent), [(c["method"], c["why"]) for c in sent])
    chk(label + " never echoed", secret.split()[0] not in t and secret[:16] not in t, t)
    chk(label + " refused before any network call", NET_CALLS == [], NET_CALLS)
    chk(label + " pasted message delete attempted", any(a == "WOULD_deleteMessage" and kw.get("why") == "bags_secret_paste"
                                                        for a, kw in LOGS) or
        any(c["method"] == "deleteMessage" for c in sent), LOGS[-5:])
    chk(label + " not written to logs", secret.split()[0] not in json.dumps(LOGS, default=str), "")
    chk(label + " reply does not point back to the secret message",
        not (reply(sent).get("reply_parameters") or {}).get("message_id"), reply(sent))

STATE["read_error"] = True
t = reply(run("/bags " + W)).get("text", "")
chk("wallet read failure -> try again, not $0 empty", "Couldn't read this wallet" in t and "$0.00" not in t, t)
STATE["read_error"] = False

u = 223357
reply(run("/bags " + W, user=u))
again = reply(run("/bags " + W, user=u))
chk("per-user cooldown suppresses rapid repeat", again == {}, again)
a1 = reply(run("/bags " + W, user=ADMIN))
a2 = reply(run("/bags " + W, user=ADMIN))
chk("admins skip cooldown", bool(a1) and bool(a2))

MODE["mode"] = "off"
chk("mode off -> /bags ignored (unknown command)", reply(run("/bags " + W)) == {})
MODE["mode"] = "admins"
chk("mode admins -> member ignored", reply(run("/bags " + W)) == {})
chk("mode admins -> admin served", "Paper value" in reply(run("/bags " + W, user=ADMIN)).get("text", ""))
MODE["mode"] = "public"

SENT.clear()
bot.process(bot.load_state(), {"callback_query": {"id": "cb1", "from": {"id": 555001, "first_name": "T"},
            "data": "bags:how", "message": gmsg("/tools", 555001, 55)}})
texts = [c["params"].get("text", "") for c in SENT if c["method"] == "sendMessage"]
chk("/tools button tap -> how-to posted", any("/bags <public wallet>" in x for x in texts), SENT)
chk("button tap answered", any(c["method"] == "answerCallbackQuery" for c in SENT), SENT)

p = reply(run("/tools"))
kb = __import__("tools_menu_testutil").expand((p.get("reply_markup") or {}).get("inline_keyboard", []))
flat = [b for row in kb for b in row]
chk("/tools shows Honest Bags button", any(b.get("callback_data") == "bags:how" for b in flat), flat)
chk("/tools still shows Tokenized Stock Check button", any(b.get("callback_data") == "stock:how" for b in flat), flat)
chk("/tools text mentions /bags", "/bags <public wallet>" in p.get("text", ""), p.get("text", "")[-700:])
chk("/tools text under Telegram limit", len(p.get("text", "")) <= 4096, len(p.get("text", "")))
MODE["mode"] = "off"
p = reply(run("/tools"))
flat = [b for row in __import__("tools_menu_testutil").expand((p.get("reply_markup") or {}).get("inline_keyboard", [])) for b in row]
chk("button hidden while honest_bags is off", not any(b.get("callback_data") == "bags:how" for b in flat), flat)
MODE["mode"] = "public"

t = reply(run("/help")).get("text", "")
chk("/help still answered", bool(t), t[:100])
chk("no live network calls during tests", not any(c and c[0] not in ("balance", "accounts") for c in NET_CALLS), NET_CALLS)

print("RESULT: %s" % ("ALL PASS" if not fails else "FAILED: " + ", ".join(fails)))
sys.exit(1 if fails else 0)
