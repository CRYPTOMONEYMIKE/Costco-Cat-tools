#!/usr/bin/env python3
"""Offline checks for /sandwichcheck and /mevcheck (Sandwich Check) inside bot.py.
Telegram API mocked, DRY_RUN forced, temp state files, RPC / GeckoTerminal replaced by fakes. Nothing is posted."""
import copy
import json
import os
import shutil
import sys
import tempfile
import time

os.environ["DRY_RUN"] = "1"
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
tmp = tempfile.mkdtemp(prefix="sandwichcheck_tg_test_")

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
import sandwich_check_tg as SC  # noqa: E402
from swc.base58 import encode_base58  # noqa: E402
from cryptography.hazmat.primitives import serialization  # noqa: E402
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey  # noqa: E402

sys.path.insert(0, "/workspace/tools/sandwich-check/tests")
import parity_cases as PC  # noqa: E402

SC.SYNC = True
MODE = {"mode": "public", "user_cooldown_seconds": 30}
SC.cfg = lambda: dict(MODE)
SENT, LOGS = [], []
NET = {"calls": 0, "routes": None}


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
uid = [991000]

SCANS = PC.build_scans()


def fake_transport(url, payload=None, timeout=18):
    NET["calls"] += 1
    routes = NET["routes"]
    if routes is None:
        return 503, {}
    if payload is None:
        q = routes.get(url)
        r = (q.pop(0) if len(q) > 1 else q[0]) if q else {"status": 404, "body": {}}
        return r.get("status", 200), r.get("body", {})
    m = payload["method"]
    if m == "getTransaction" and "__tx" in routes:
        s = payload["params"][0]
        if s in routes.get("__fail", []):
            return 503, {}
        return 200, {"jsonrpc": "2.0", "id": 1, "result": routes["__tx"].get(s)}
    if m == "getBlock" and "__blocks" in routes:
        b = routes["__blocks"].get(str(payload["params"][0]))
        return (200, {"jsonrpc": "2.0", "id": 1, "result": b}) if b else (404, {})
    q = routes.get(m)
    r = (q.pop(0) if len(q) > 1 else q[0]) if q else {"status": 404, "body": {}}
    return r.get("status", 200), r.get("body", {})


SC.TRANSPORT = fake_transport


def gmsg(text, user, thread=None):
    mid[0] += 1
    m = {"message_id": mid[0], "date": int(time.time()), "chat": {"id": bot.CHAT_ID, "type": "supergroup"},
         "from": {"id": user, "first_name": "Tester", "is_bot": False}, "text": text}
    if thread:
        m["message_thread_id"] = thread
        m["is_topic_message"] = True
    return m


fails = []
checks = [0]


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


def any_text(sent):
    return " | ".join(c["params"].get("text", "") for c in sent if c["method"] == "sendMessage")


def label_safe(t):
    import re
    return not re.search(r"@[A-Za-z0-9_]", t) and "http" not in t and "not financial advice" in t


def moderated(sent):
    return any(c["method"] in ("deleteMessage", "banChatMember") for c in sent)


def u16(s):
    return len(s.encode("utf-16-le")) // 2


def scan(text, idx, **kw):
    NET["routes"] = copy.deepcopy(SCANS[idx]["routes"]) if idx is not None else None
    return run(text, **kw)


def keypair(seed_byte):
    k = Ed25519PrivateKey.from_private_bytes(bytes([seed_byte]) * 32)
    pub = k.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    return encode_base58(bytes([seed_byte]) * 32 + pub), encode_base58(pub)


SEED = " ".join(["abandon", "ability", "able", "about", "above", "absent", "absorb", "abstract",
                 "absurd", "abuse", "access", "accident"])  # fixture words, not a real wallet
KP, ADDR = keypair(7)

for cmd in ("/sandwichcheck", "/mevcheck"):
    p = reply(run(cmd, thread=55))
    t = p.get("text", "")
    chk(cmd + " -> how to use", "SANDWICH CHECK" in t and "/sandwichcheck <public wallet>" in t, t[:300])
    chk(cmd + " label-safe", label_safe(t), t)
    chk(cmd + " replies in same topic", p.get("message_thread_id") == 55, p)
    chk(cmd + " replies to the asker", (p.get("reply_parameters") or {}).get("message_id") == mid[0], p)
t = reply(run("/sandwichcheck@CostcopussycatCCAT_bot")).get("text", "")
chk("/sandwichcheck@bot -> how to use", "/sandwichcheck <public wallet>" in t, t[:200])

for d, want in (("sandwich", "Yes \u2014 this swap was sandwiched"), ("clean", "No sandwich found in the blocks that were checked"),
                ("partial", "Couldn't check")):
    before = NET["calls"]
    t = reply(run("/sandwichcheck demo " + d)).get("text", "")
    chk("/sandwichcheck demo %s -> %s" % (d, want), want in t and "Example / Verified Replay Data" in t, t[:300])
    chk("demo %s makes no network call" % d, NET["calls"] == before, NET["calls"] - before)
t = reply(run("/mevcheck demo sandwich")).get("text", "")
chk("/mevcheck demo sandwich works", "Yes \u2014 this swap was sandwiched" in t and "0.103 SOL" in t, t[:400])
t = reply(run("/sandwichcheck demo")).get("text", "")
chk("/sandwichcheck demo -> example list", "offline examples" in t and "demo clean" in t, t[:300])

# live scenarios from the parity fixtures (indices: 0 tx sandwiched v0, 2 tx clean, 5 tx block 429, 8 wallet sandwiched,
# 9 wallet partial with hit, 10 wallet no swaps, 15 pool sandwiched, 16 pool partial)
tx_sig = SCANS[0]["value"]
sent = scan("/sandwichcheck tx " + tx_sig, 0, thread=77)
t = reply(sent).get("text", "")
chk("tx v0 sandwiched -> Yes", "Yes \u2014 this swap was sandwiched" in t, t[:400])
chk("tx sandwiched shows estimated loss", "ESTIMATED MEV LOSS" in t and "SOL" in t, t[:800])
chk("tx sandwiched shows block indices", "front-run 3, victim 5, back-run 6" in t, t[:1200])
chk("live tx not moderated", bool(t) and not moderated(sent), [c["method"] for c in sent])
chk("live reply in same topic", reply(sent).get("message_thread_id") == 77, reply(sent))
chk("live reply label-safe", label_safe(t), t)
chk("live reply under Telegram limit", 0 < u16(t) <= 4096, u16(t))

t = reply(scan("/sandwichcheck " + tx_sig, 0)).get("text", "")
chk("bare signature auto-detected as transaction", "Yes \u2014 this swap was sandwiched" in t, t[:300])
t = reply(scan("/mevcheck https://solscan.io/tx/" + tx_sig, 0)).get("text", "")
chk("Solscan tx link accepted via /mevcheck", "Yes \u2014 this swap was sandwiched" in t, t[:300])
t = reply(scan("/sandwichcheck tx " + SCANS[2]["value"], 2)).get("text", "")
chk("clean tx -> no sandwich found", "No sandwich found in the blocks that were checked" in t, t[:300])
t = reply(scan("/sandwichcheck tx " + SCANS[5]["value"], 5)).get("text", "")
chk("block rate-limited -> Couldn't check, not clean", "Couldn't check" in t and "No sandwich found" not in t, t[:300])
t = reply(scan("/sandwichcheck tx " + SCANS[7]["value"], 7)).get("text", "")
chk("transfer -> not a swap", "This transaction is not a swap" in t, t[:300])

wallet = SCANS[8]["value"]
sent = scan("/sandwichcheck " + wallet, 8)
t = reply(sent).get("text", "")
chk("wallet sandwiched -> Yes", "Yes \u2014 this swap was sandwiched" in t and "Wallet" not in t[:0], t[:400])
chk("wallet not moderated", bool(t) and not moderated(sent), [c["method"] for c in sent])
t = reply(scan("/sandwichcheck wallet " + wallet, 9)).get("text", "")
chk("wallet partial with hit keeps sandwiched headline", "sandwiched, and some blocks couldn't be checked" in t, t[:400])
t = reply(scan("/sandwichcheck " + SCANS[10]["value"], 10)).get("text", "")
chk("wallet with no swaps -> No recent swaps found", "No recent swaps found" in t, t[:300])
t = reply(scan("/sandwichcheck " + wallet, None)).get("text", "")
chk("RPC down -> Couldn't check", "Couldn't check" in t and "No sandwich found" not in t, t[:300])
t = reply(scan("/sandwichcheck https://solscan.io/account/" + wallet, 8)).get("text", "")
chk("Solscan account link -> wallet check", "Yes \u2014 this swap was sandwiched" in t, t[:300])

pool = SCANS[15]["value"]
t = reply(scan("/sandwichcheck pool " + pool, 15)).get("text", "")
chk("pool sandwiched -> Yes", "Yes \u2014 this swap was sandwiched" in t, t[:400])
chk("pool loss priced with SOL/USD (about $15.47), not the $0.0004 token price", "0.10299 SOL \u00b7 $15.47" in t, t[:1200])
t = reply(scan("/sandwichcheck token " + SCANS[16]["value"], 16)).get("text", "")
chk("token partial with hit", "sandwiched, and some blocks couldn't be checked" in t, t[:400])
t = reply(scan("/sandwichcheck pool " + SCANS[17]["value"], 17)).get("text", "")
chk("pool with no recent signatures -> Couldn't check this pool", "Couldn't check" in t, t[:300])

t = reply(run("/sandwichcheck hello")).get("text", "")
chk("bad input -> invalid hint", "not a valid Solana address" in t, t[:300])

secrets = {
    "12-word seed": SEED,
    "24-word seed": SEED + " account accuse achieve acid acoustic acquire across act action actor actress actual",
    "numbered seed": " ".join("%d. %s" % (i + 1, w) for i, w in enumerate(SEED.split())),
    "numbered seed with dashes": " ".join("%d- %s" % (i + 1, w) for i, w in enumerate(SEED.split())),
    "seed with leading prose": "my seed phrase is " + SEED,
    "hex private key": "a" * 64,
    "PEM private key": "-" * 5 + "BEGIN PRIVATE KEY" + "-" * 5 + " MIIEvQIBADANBg " + "-" * 5 + "END PRIVATE KEY" + "-" * 5,
    "xprv": "xprv9s21ZrQH143K3QTDL4LXw2F7HEK3wJUD2nW2nRk4stbPy6cq3jPPqjiChkVvvNKmPGJxWUtg6LnF5kejMRNNU3TGtRBeJgk33yuGBxrMPHi",
    "JSON byte array": json.dumps(list(range(64))),
    "JSON secretKey object": json.dumps({"secretKey": [7] * 64}),
    "base58 64-byte keypair": KP,
    "base58 keypair after tx": "tx " + KP,
}
for cmd in ("/sandwichcheck", "/mevcheck"):
    for label, secret in secrets.items():
        before = NET["calls"]
        LOGS.clear()
        sent = run(cmd + " " + secret)
        t = any_text(sent)
        tag = "%s %s" % (cmd, label)
        # KEP-591b (Dec 30 2026): in the group, Group Scam Guard now deletes a seed/key paste first and warns the
        # poster by private DM (gsg_seed_notice_dm); no STOP / refusal reply is posted in the group.
        chk(tag + " -> STOP refusal", any(c["method"] == "deleteMessage" and "gsg_seed" in str(c["why"]) for c in sent)
            and any(c["method"] == "sendMessage" and "gsg_seed_notice" in str(c["why"]) for c in sent)
            and not any(c["method"] == "sendMessage" and str(c["why"]).startswith("command:") for c in sent), [(c["method"], c["why"]) for c in sent])
        words = [w for w in secret.replace(",", " ").split() if len(w) >= 8]
        chk(tag + " never echoed", not any(w in t for w in words), t[:200])
        chk(tag + " never logged", not any(w in json.dumps(LOGS, default=str) for w in words))
        chk(tag + " no network call", NET["calls"] == before)
        chk(tag + " refusal not a reply quoting the paste", (reply(sent).get("reply_parameters") or {}).get("message_id")
            is None, reply(sent))
        chk(tag + " delete attempted or logged in dry run",
            any(a == "WOULD_deleteMessage" and kw.get("why") == "sandwichcheck_secret_paste" for a, kw in LOGS)
            or any(c["method"] == "deleteMessage" for c in sent), LOGS[-3:])
        stored = bot._recent_safe_text(cmd + " " + secret)
        chk(tag + " redacted before storing in recent log", not any(w in stored for w in words), stored[:80])

u = 556002
run("/sandwichcheck demo clean", user=u)
sent = run("/sandwichcheck " + SEED, user=u)
# KEP-591b (Dec 30 2026): in the group, Group Scam Guard now deletes a seed/key paste first and warns the
# poster by private DM (gsg_seed_notice_dm); no STOP / refusal reply is posted in the group.
chk("secret during per-user cooldown still gets STOP", any(c["method"] == "deleteMessage" and "gsg_seed" in str(c["why"]) for c in sent)
    and any(c["method"] == "sendMessage" and "gsg_seed_notice" in str(c["why"]) for c in sent)
    and not any(c["method"] == "sendMessage" and str(c["why"]).startswith("command:") for c in sent), [(c["method"], c["why"]) for c in sent])
chk("public signature kept in recent log", tx_sig in bot._recent_safe_text("/sandwichcheck tx " + tx_sig))
chk("public wallet kept in recent log", wallet in bot._recent_safe_text("/sandwichcheck " + wallet))
chk("other commands' log text unchanged by Sandwich Check hook", bot._recent_safe_text("/unlockwatch " + wallet).endswith(wallet))
chk("Unlock Watch log redaction still works", "abandon" not in bot._recent_safe_text("/unlockwatch " + SEED))

sent = run("/sandwich " + tx_sig)
t = any_text(sent)
chk("/sandwich still answered by the older detector (not Sandwich Check)", "SANDWICH CHECK" not in t, t[:200])
t = any_text(run("/unlockwatch demo clear"))
chk("/unlockwatch still answered by Unlock Watch", "UNLOCK WATCH" in t, t[:200])

MODE["mode"] = "off"
sent = run("/sandwichcheck demo sandwich")
chk("mode off -> not handled by Sandwich Check", "SANDWICH CHECK" not in any_text(sent), any_text(sent)[:200])
MODE["mode"] = "admins"
sent = run("/sandwichcheck demo sandwich", user=123456)
chk("admins mode -> non-admin not handled", "SANDWICH CHECK" not in any_text(sent), any_text(sent)[:200])
t = reply(run("/sandwichcheck demo sandwich", user=ADMIN)).get("text", "")
chk("admins mode -> admin handled", "SANDWICH CHECK" in t, t[:200])
MODE["mode"] = "public"

u2 = 557002
run("/sandwichcheck demo clean", user=u2)
sent = run("/sandwichcheck demo sandwich", user=u2)
chk("per-user cooldown applies to repeat checks", "SANDWICH CHECK" not in any_text(sent), any_text(sent)[:200])

cb_id = [0]


def tap(user, data="sandwichcheck:how"):
    cb_id[0] += 1
    SENT.clear()
    bot.process(bot.load_state(), {"callback_query": {"id": "cb%d" % cb_id[0], "from": {"id": user, "first_name": "T"},
                                   "data": data, "message": gmsg("/tools", user, 55)}})
    return list(SENT)


sent = tap(778002)
t = reply(sent).get("text", "")
chk("menu tap -> how to use", "/sandwichcheck <public wallet>" in t, t[:200] or [c["method"] for c in sent])
chk("menu tap answered", any(c["method"] == "answerCallbackQuery" for c in sent), [c["method"] for c in sent])
chk("menu tap reply in same topic", reply(sent).get("message_thread_id") == 55, reply(sent))

p = reply(run("/tools"))
kb = __import__("tools_menu_testutil").expand((p.get("reply_markup") or {}).get("inline_keyboard", []))
flat = [b for row in kb for b in row]
chk("/tools shows Sandwich Check button", any(b.get("callback_data") == "sandwichcheck:how" for b in flat), flat)
chk("/tools still shows Unlock Watch button", any(b.get("callback_data") == "unlockwatch:how" for b in flat), flat)
# Dec 29 2026: Nonce Guard is off until its busy-wallet fix, and /tools hides tools that are off.
_ng_mode = json.load(open(os.path.join(HERE, "config.json"))).get("nonce_guard", {}).get("mode")
chk("/tools still shows Nonce Guard button (only while nonce_guard is public)",
    (_ng_mode != "public") or any(b.get("callback_data") == "nonceguard:how" for b in flat), (_ng_mode, flat))
chk("/tools still shows Exit Ladder button", any(b.get("callback_data") == "exitladder:how" for b in flat), flat)
mt = p.get("text", "")
chk("/tools text has no extra Sandwich Check line (button only, keeps >= 150 UTF-16 spare)",
    "Sandwich Check: /sandwichcheck" not in mt, mt[-700:])
chk("/tools text under 4,096 (chars)", len(mt) <= 4096, len(mt))
chk("/tools text under 4,096 (UTF-16 units, Telegram's count)", u16(mt) <= 4096, u16(mt))
chk("/tools text cleanly under limit (>= 150 UTF-16 units spare)", u16(mt) <= 4096 - 150, 4096 - u16(mt))
chk("/tools header keeps the seed-phrase warning", "never share your seed phrase" in mt, mt[:300])
print("INFO /tools text length: %d chars, %d UTF-16 units" % (len(mt), u16(mt)))
MODE["mode"] = "off"
p = reply(run("/tools"))
flat = [b for row in __import__("tools_menu_testutil").expand((p.get("reply_markup") or {}).get("inline_keyboard", [])) for b in row]
chk("button hidden while sandwich_check is off", not any(b.get("callback_data") == "sandwichcheck:how" for b in flat), flat)
MODE["mode"] = "public"

t = reply(run("/help")).get("text", "")
chk("/help still answered", bool(t), t[:100])
live = json.load(open(os.path.join(HERE, "config.json")))
chk("live config sandwich_check.mode is public", live.get("sandwich_check", {}).get("mode") == "public")
chk("live config dry_run is false", live.get("dry_run") is False)

print("RESULT: %s (%d checks, %d failed)" % ("ALL PASS" if not fails else "FAILED: " + ", ".join(fails),
                                           checks[0], len(fails)))
shutil.rmtree(tmp, ignore_errors=True)
sys.exit(1 if fails else 0)
