#!/usr/bin/env python3
"""Offline checks for /stake /stakecheck (Stake Check) inside bot.py.
Telegram API mocked, DRY_RUN forced, temp state files, fake chain/price data (no network). Nothing is posted."""
import json
import os
import sys
import tempfile
import time

os.environ["DRY_RUN"] = "1"
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
tmp = tempfile.mkdtemp(prefix="stakecheck_tg_test_")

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
import stake_check_tg as SC  # noqa: E402
import lst_peg_tg as LP  # noqa: E402
LP.SYNC = True
sys.path.insert(0, "/workspace/tools/stake-check/tests")
import test_stake_check as U  # noqa: E402  (fixture helpers)

SC.SYNC = True
MODE = {"mode": "public", "user_cooldown_seconds": 20}
SC.cfg = lambda: dict(MODE)
SENT = []
LOGS = []
NET_CALLS = []
STATE = {"fail": False}


def factory():
    f = U.Fake(accounts={U.STAKE: U.STAKES[U.STAKE], U.WALLET: U.wallet_acct(), U.HELIUS_NODE: U.wallet_acct()},
               wallet_stakes={U.WALLET: [{"pubkey": U.STAKE, "account": U.STAKES[U.STAKE]}]}, fail=STATE["fail"])

    class Wrap:
        def __getattr__(self, name):
            fn = getattr(f, name)

            def call(*a, **k):
                NET_CALLS.append((name, a[0] if a else None))
                return fn(*a, **k)
            return call
    return Wrap()


SC.CLIENT_FACTORY = factory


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
mid = [700]
uid = [970000]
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
    import re
    return not re.search(r"@[A-Za-z0-9_]", t) and "http" not in t and "Not financial advice" in t


def moderated(sent):
    return any(c["method"] in ("deleteMessage", "banChatMember") for c in sent)


p = reply(run("/stake", thread=55))
t = p.get("text", "")
chk("/stake -> usage", "Stake Check" in t and "wallet address" in t, t[:300])
chk("/stake label-safe", label_safe(t), t)
chk("/stake replies in same topic", p.get("message_thread_id") == 55, p)
chk("/stake replies to the asker", (p.get("reply_parameters") or {}).get("message_id") == mid[0], p)

sent = run("/stake " + U.STAKE)
t = reply(sent).get("text", "")
chk("/stake <stake account> -> Healthy Active", "Healthy: Active" in t and U.HELIUS_VOTE in t, t[:400])
chk("/stake <stake account> answered, address not moderated", bool(t) and not moderated(sent), [c["method"] for c in sent])
chk("stake reply under Telegram limit", 0 < len(t) <= 4096, len(t))

sent = run("/stake " + U.WALLET)
t = reply(sent).get("text", "")
chk("/stake <wallet> -> lists native stake accounts", "Found 1 native stake account" in t and U.STAKE in t, t[:400])
chk("/stake <wallet> not moderated", not moderated(sent), [c["method"] for c in sent])

t = reply(run("/stakecheck " + U.HELIUS_VOTE)).get("text", "")
chk("/stakecheck <vote account> -> validator Healthy + concentration", "Validator" in t and "Healthy" in t
    and "Concentration" in t, t[:500])
t = reply(run("/stake " + U.TRAP_VOTE)).get("text", "")
chk("/stake <100% commission validator> -> Action Needed", "Action Needed" in t and "100% Commission Trap" in t, t[:500])
t = reply(run("/stake " + U.DELINQ_VOTE)).get("text", "")
chk("/stake <delinquent validator> -> Action Needed", "Action Needed" in t and "delinquent" in t, t[:500])
t = reply(run("/stake " + U.HELIUS_NODE)).get("text", "")
chk("/stake <validator identity> -> shows its vote account", "identity (node) address" in t, t[:400])
sent = run("/stake https://solscan.io/account/" + U.STAKE)
chk("/stake + Solscan link works, not moderated", "Healthy: Active" in reply(sent).get("text", "") and not moderated(sent),
    reply(sent).get("text", "")[:200])
t = reply(run("/stake@CostcopussycatCCAT_bot validator " + U.HELIUS_VOTE)).get("text", "")
chk("/stake@bot validator <vote> works", "Validator" in t and "Healthy" in t, t[:300])
t = reply(run("/stake hello")).get("text", "")
chk("invalid input -> friendly hint", "not a public Solana address" in t, t)

STATE["fail"] = True
t = reply(run("/stake " + U.STAKE)).get("text", "")
chk("RPC failure -> Couldn't Check, never Healthy", "Couldn't Check" in t and "Healthy" not in t, t)
STATE["fail"] = False

seed = " ".join(["abandon"] * 11 + ["about"])
for label, secret in (("seed phrase", seed), ("seed phrase with leading prose", "my seed phrase is " + seed),
                      ("13-word phrase", " ".join(["abandon"] * 13)),
                      ("prefixed phrase", "seed: " + seed),
                      ("64-hex seed", "a" * 64), ("0x 64-hex", "0x" + "b" * 64),
                      ("128-hex keypair", "c" * 128), ("JSON keypair", json.dumps(list(range(64)))),
                      ("JSON keypair quoted numbers", json.dumps([str(i) for i in range(64)])),
                      ("PEM private key", "-" * 5 + "BEGIN OPENSSH PRIVATE KEY" + "-" * 5),
                      ("xprv", "xprv9s21ZrQH143K3QTDL4LXw2F7HEK3wJUD2nW2nRk4stbPy6cq3jPPqjiChkVvvNKmPGJxWUtg6LnF5kejMRNNU3TGtRBeJgk33yuGBxrMPHi"),
                      ("nsec1", "nsec1vl029mgpspedva04g90vltkh6fvh240zqtv9k0t9af8935ke9laqsnlfe5")):
    NET_CALLS.clear()
    LOGS.clear()
    SENT.clear()
    bot.process(bot.load_state(), {"message": gmsg("/stake " + secret, 981000 + mid[0])})
    sent = list(SENT)
    t = reply(sent).get("text", "")
    chk(label + " refused", "NOT checked" in t, t)
    chk(label + " never echoed", secret.split()[0] not in t and secret[:16] not in t, t)
    chk(label + " refused before any network call", NET_CALLS == [], NET_CALLS)
    chk(label + " pasted message delete attempted", any(a == "WOULD_deleteMessage" and kw.get("why") == "stakecheck_secret_paste"
                                                        for a, kw in LOGS) or
        any(c["method"] == "deleteMessage" for c in sent), LOGS[-5:])
    chk(label + " not written to logs", secret.split()[0] not in json.dumps(LOGS, default=str), "")
    chk(label + " reply does not point back to the secret message",
        not (reply(sent).get("reply_parameters") or {}).get("message_id"), reply(sent))

u = 223388
reply(run("/stake " + U.STAKE, user=u))
again = reply(run("/stake " + U.STAKE, user=u))
chk("per-user cooldown suppresses rapid repeat", again == {}, again)
a1 = reply(run("/stake " + U.STAKE, user=ADMIN))
a2 = reply(run("/stake " + U.STAKE, user=ADMIN))
chk("admins skip cooldown", bool(a1) and bool(a2))

MODE["mode"] = "off"
chk("mode off -> /stake ignored (unknown command)", reply(run("/stake " + U.STAKE)) == {})
MODE["mode"] = "admins"
chk("mode admins -> member ignored", reply(run("/stake " + U.STAKE)) == {})
chk("mode admins -> admin served", "Healthy" in reply(run("/stake " + U.STAKE, user=ADMIN)).get("text", ""))
MODE["mode"] = "public"

SENT.clear()
bot.process(bot.load_state(), {"callback_query": {"id": "cb1", "from": {"id": 555001, "first_name": "T"},
            "data": "stakecheck:how", "message": gmsg("/tools", 555001, 55)}})
texts = [c["params"].get("text", "") for c in SENT if c["method"] == "sendMessage"]
chk("/tools button tap -> how-to posted", any("Type /stake then a PUBLIC address" in x for x in texts), SENT)
chk("button tap answered", any(c["method"] == "answerCallbackQuery" for c in SENT), SENT)

p = reply(run("/tools"))
kb = __import__("tools_menu_testutil").expand((p.get("reply_markup") or {}).get("inline_keyboard", []))
flat = [b for row in kb for b in row]
chk("/tools shows Stake Check button", any(b.get("callback_data") == "stakecheck:how" for b in flat), flat)
chk("/tools still shows LST Peg button", any(b.get("callback_data") == "lstpeg:how" for b in flat), flat)
chk("/tools still shows Program Guard button", any(b.get("callback_data") == "pguard:how" for b in flat), flat)
chk("/tools text mentions /stake", "Stake Check: /stake" in p.get("text", ""), p.get("text", "")[-700:])
chk("/tools text under Telegram limit", len(p.get("text", "")) <= 4096, len(p.get("text", "")))
print("INFO /tools text length:", len(p.get("text", "")))
MODE["mode"] = "off"
p = reply(run("/tools"))
flat = [b for row in __import__("tools_menu_testutil").expand((p.get("reply_markup") or {}).get("inline_keyboard", [])) for b in row]
chk("button hidden while stake_check is off", not any(b.get("callback_data") == "stakecheck:how" for b in flat), flat)
MODE["mode"] = "public"

t = reply(run("/help")).get("text", "")
chk("/help still answered", bool(t), t[:100])
t = reply(run("/lst")).get("text", "")
chk("/lst (LST Peg) still answered separately", bool(t) and "Stake Check:" not in t, t[:200])
chk("only read calls used", all(c[0] in ("get_account", "get_epoch", "get_vote_accounts", "get_wallet_stake_accounts",
                                        "get_sol_usd") for c in NET_CALLS), NET_CALLS)

print("RESULT: %s" % ("ALL PASS" if not fails else "FAILED: " + ", ".join(fails)))
shutil.rmtree(tmp, ignore_errors=True)
sys.exit(1 if fails else 0)
