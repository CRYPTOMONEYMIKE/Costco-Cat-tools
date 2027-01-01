#!/usr/bin/env python3
"""Offline checks for /program /programguard /pguard (Program Guard) inside bot.py.
Telegram API mocked, DRY_RUN forced, temp state files, fake RPC data (no network). Nothing is posted."""
import json
import os
import sys
import tempfile
import time

os.environ["DRY_RUN"] = "1"
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
tmp = tempfile.mkdtemp(prefix="pguard_tg_test_")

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
import program_guard_tg as PG  # noqa: E402
from pg.rpc import RpcUnavailableError  # noqa: E402

PG.SYNC = True
MODE = {"mode": "public", "user_cooldown_seconds": 20}
PG.cfg = lambda: dict(MODE)
SENT = []
LOGS = []

SQUADS = "SQDS4ep65T869zMMBKyuUq6aD6EgTu8psMjkvj52pCf"
SQUADS_PD = "Fy3YMJCvwbAXUgUM5b91ucUVA3jYzwWLHL3MwBqKsh8n"
JLOCK = "LocpQgucEQHbqNABEYvBvwoxCPsSbG91A1QaQhQQqjn"
JLOCK_PD = "7yXf8ZG1qdc6GdRUc6LxmwUJuUDUAqta84oPU7fsJ6Yy"
JLOCK_PDA = "JADaUV8kvDpDbJr55wxXJHVaBS3VCj8thZZHjfeuCVLd"
WALLET = "9WzDXwBbmkg8ZTbNMqUxvQRAyrZzDsGYdLVL9zYtAWWM"
WALLET_PROG = "MarBmsSgKXdrN1egZf5sqe1TMai9K1rChYNDJgjq7aD"
WALLET_PD = "4PQH9YmfuKrVyZaibkLYpJZPv2FPaybhq2GAuBcWMSBf"
USDC = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
UPG = "BPFLoaderUpgradeab1e11111111111111111111111"
SYS = "11111111111111111111111111111111"
NET_CALLS = []
STATE = {"fail": False}


def A(owner, exe, data):
    return {"owner": owner, "executable": exe, "lamports": 1, "data": data}


CHAIN = {
    SQUADS: A(UPG, True, {"parsed": {"type": "program", "info": {"programData": SQUADS_PD}}}),
    SQUADS_PD: A(UPG, False, {"parsed": {"type": "programData", "info": {"slot": 302582236, "authority": None}}}),
    JLOCK: A(UPG, True, {"parsed": {"type": "program", "info": {"programData": JLOCK_PD}}}),
    JLOCK_PD: A(UPG, False, {"parsed": {"type": "programData", "info": {"slot": 368684289, "authority": JLOCK_PDA}}}),
    JLOCK_PDA: A(SYS, False, ["", "base64"]),
    WALLET_PROG: A(UPG, True, {"parsed": {"type": "program", "info": {"programData": WALLET_PD}}}),
    WALLET_PD: A(UPG, False, {"parsed": {"type": "programData", "info": {"slot": 5, "authority": WALLET}}}),
    WALLET: A(SYS, False, ["", "base64"]),
    USDC: A("TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA", False, {"parsed": {"type": "mint", "info": {}}}),
}


class FakeRpc:
    def get_account_info(self, pubkey, data_slice=None):
        NET_CALLS.append(("getAccountInfo", pubkey))
        if STATE["fail"]:
            raise RpcUnavailableError("RPC HTTP 503")
        return CHAIN.get(pubkey)

    def get_block_time(self, slot):
        NET_CALLS.append(("getBlockTime", slot))
        return 1732127808


PG.RPC_FACTORY = FakeRpc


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


p = reply(run("/program " + SQUADS, thread=55))
t = p.get("text", "")
chk("/program <immutable program> -> Immutable (Frozen Forever)", "Immutable (Frozen Forever)" in t, t[:300])
chk("/program label-safe", label_safe(t), t)
chk("/program replies in same topic", p.get("message_thread_id") == 55, p)
chk("/program replies to the asker", (p.get("reply_parameters") or {}).get("message_id") == mid[0], p)
chk("/program reply under Telegram limit", 0 < len(t) <= 4096, len(t))
chk("timestamp has no duplicated 'Z UTC' (K2 polish 3)", "Z UTC" not in t and " UTC" in t, t)

sent = run("/programguard " + JLOCK)
t = reply(sent).get("text", "")
chk("/programguard alias: off-curve PDA admin -> Program-Controlled (K2 blocker)",
    "Upgradeable (Program-Controlled Admin)" in t and "off-curve PDA" in t and "Single Wallet" not in t, t)
chk("/programguard answered, program ID not moderated", bool(t) and
    not any(c["method"] in ("deleteMessage", "banChatMember") for c in sent), [c["method"] for c in sent])
sent = run("/pguard https://solscan.io/account/" + JLOCK)
chk("/pguard alias + Solscan link works, not moderated", "Program-Controlled Admin" in reply(sent).get("text", "") and
    not any(c["method"] in ("deleteMessage", "banChatMember") for c in sent), [c["method"] for c in sent])
t = reply(run("/program@CostcopussycatCCAT_bot Squads v4")).get("text", "")
chk("/program@bot + known name works", "Immutable (Frozen Forever)" in t and "Checked: Squads v4" in t, t[:200])
t = reply(run("/program " + WALLET_PROG)).get("text", "")
chk("on-curve single wallet admin -> Caution", "Single Wallet Admin" in t, t)
t = reply(run("/program " + USDC)).get("text", "")
chk("token mint -> not a program", "Not a Solana program" in t and "token mint" in t, t)
t = reply(run("/program " + WALLET)).get("text", "")
chk("wallet address -> looks like a wallet", "looks like a wallet" in t, t)

t = reply(run("/program")).get("text", "")
chk("/program with no argument -> how to use", "/program SQDS" in t, t[:300])
t = reply(run("/program hello")).get("text", "")
chk("invalid input -> friendly hint", "not a Program ID" in t, t)

STATE["fail"] = True
t = reply(run("/program " + SQUADS)).get("text", "")
chk("RPC failure -> Couldn't Check, never Immutable", "Couldn't Check" in t and "Frozen Forever" not in t, t)
STATE["fail"] = False

seed = " ".join(["abandon"] * 11 + ["about"])
for label, secret in (("seed phrase", seed), ("64-hex seed", "a" * 64), ("0x 64-hex", "0x" + "b" * 64),
                      ("128-hex keypair", "c" * 128), ("JSON keypair", json.dumps(list(range(64)))),
                      ("PEM private key", "-" * 5 + "BEGIN OPENSSH PRIVATE KEY" + "-" * 5),
                      ("xprv", "xprv9s21ZrQH143K3QTDL4LXw2F7HEK3wJUD2nW2nRk4stbPy6cq3jPPqjiChkVvvNKmPGJxWUtg6LnF5kejMRNNU3TGtRBeJgk33yuGBxrMPHi"),
                      ("nsec1", "nsec1vl029mgpspedva04g90vltkh6fvh240zqtv9k0t9af8935ke9laqsnlfe5")):
    NET_CALLS.clear()
    LOGS.clear()
    SENT.clear()
    bot.process(bot.load_state(), {"message": gmsg("/program " + secret, 981000 + mid[0])})
    sent = list(SENT)
    t = reply(sent).get("text", "")
    chk(label + " refused", "NOT checked" in t, t)
    chk(label + " never echoed", secret.split()[0] not in t and secret[:16] not in t, t)
    chk(label + " refused before any network call", NET_CALLS == [], NET_CALLS)
    chk(label + " pasted message delete attempted", any(a == "WOULD_deleteMessage" and kw.get("why") == "pguard_secret_paste"
                                                        for a, kw in LOGS) or
        any(c["method"] == "deleteMessage" for c in sent), LOGS[-5:])
    chk(label + " not written to logs", secret.split()[0] not in json.dumps(LOGS, default=str), "")
    chk(label + " reply does not point back to the secret message",
        not (reply(sent).get("reply_parameters") or {}).get("message_id"), reply(sent))

u = 223377
reply(run("/program " + SQUADS, user=u))
again = reply(run("/program " + SQUADS, user=u))
chk("per-user cooldown suppresses rapid repeat", again == {}, again)
a1 = reply(run("/program " + SQUADS, user=ADMIN))
a2 = reply(run("/program " + SQUADS, user=ADMIN))
chk("admins skip cooldown", bool(a1) and bool(a2))

MODE["mode"] = "off"
chk("mode off -> /program ignored (unknown command)", reply(run("/program " + SQUADS)) == {})
MODE["mode"] = "admins"
chk("mode admins -> member ignored", reply(run("/program " + SQUADS)) == {})
chk("mode admins -> admin served", "Immutable" in reply(run("/program " + SQUADS, user=ADMIN)).get("text", ""))
MODE["mode"] = "public"

SENT.clear()
bot.process(bot.load_state(), {"callback_query": {"id": "cb1", "from": {"id": 555001, "first_name": "T"},
            "data": "pguard:how", "message": gmsg("/tools", 555001, 55)}})
texts = [c["params"].get("text", "") for c in SENT if c["method"] == "sendMessage"]
chk("/tools button tap -> how-to posted", any("/program SQDS" in x for x in texts), SENT)
chk("button tap answered", any(c["method"] == "answerCallbackQuery" for c in SENT), SENT)

p = reply(run("/tools"))
kb = __import__("tools_menu_testutil").expand((p.get("reply_markup") or {}).get("inline_keyboard", []))
flat = [b for row in kb for b in row]
chk("/tools shows Program Guard button", any(b.get("callback_data") == "pguard:how" for b in flat), flat)
chk("/tools still shows Honest Bags button", any(b.get("callback_data") == "bags:how" for b in flat), flat)
chk("/tools still shows Tokenized Stock Check button", any(b.get("callback_data") == "stock:how" for b in flat), flat)
chk("/tools text mentions /program", "/program <Program ID>" in p.get("text", ""), p.get("text", "")[-700:])
chk("/tools text under Telegram limit", len(p.get("text", "")) <= 4096, len(p.get("text", "")))
MODE["mode"] = "off"
p = reply(run("/tools"))
flat = [b for row in __import__("tools_menu_testutil").expand((p.get("reply_markup") or {}).get("inline_keyboard", [])) for b in row]
chk("button hidden while program_guard is off", not any(b.get("callback_data") == "pguard:how" for b in flat), flat)
MODE["mode"] = "public"

t = reply(run("/help")).get("text", "")
chk("/help still answered", bool(t), t[:100])
chk("only read RPC methods used", all(c[0] in ("getAccountInfo", "getBlockTime") for c in NET_CALLS), NET_CALLS)

print("RESULT: %s" % ("ALL PASS" if not fails else "FAILED: " + ", ".join(fails)))
sys.exit(1 if fails else 0)
