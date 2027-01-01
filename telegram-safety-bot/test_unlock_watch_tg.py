#!/usr/bin/env python3
"""Offline checks for /unlockwatch and /unlocks (Unlock Watch) inside bot.py.
Telegram API mocked, DRY_RUN forced, temp state files, holder API / RPC replaced by fakes. Nothing is posted."""
import base64
import json
import os
import shutil
import sys
import tempfile
import time

os.environ["DRY_RUN"] = "1"
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
tmp = tempfile.mkdtemp(prefix="unlockwatch_tg_test_")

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
import unlock_watch_tg as UW  # noqa: E402
from uw import rpc  # noqa: E402
from uw.base58 import decode_base58, encode_base58  # noqa: E402
from uw.constants import JUPITER_LOCK_PROGRAM_ID, SYSTEM_PROGRAM_ID, TOKEN_PROGRAM_ID  # noqa: E402
from uw.jupiter_lock import VESTING_ESCROW_DISCRIMINATOR  # noqa: E402

UW.SYNC = True
MODE = {"mode": "public", "user_cooldown_seconds": 20}
UW.cfg = lambda: dict(MODE)
SENT, LOGS = [], []
NET = {"calls": 0, "scenario": "locks"}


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
uid = [990000]

JUP = "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN"
SEED = " ".join(["abandon", "ability", "able", "about", "above", "absent", "absorb", "abstract",
                 "absurd", "abuse", "access", "accident"])  # fixture words, not a real wallet


def pk(n):
    return encode_base58(bytes([n]) * 32)


def w64(buf, off, v):
    buf[off:off + 8] = int(v).to_bytes(8, "little")


def wkey(buf, off, key):
    buf[off:off + 32] = decode_base58(key)


def jup_escrow(cliff, cliff_amt, per=1_000_000, periods=4):
    d = bytearray(296)
    d[0:8] = VESTING_ESCROW_DISCRIMINATOR
    wkey(d, 8, pk(9))
    wkey(d, 40, JUP)
    wkey(d, 72, pk(8))
    w64(d, 144, cliff)
    w64(d, 152, 86_400)
    w64(d, 160, cliff_amt)
    w64(d, 168, per)
    w64(d, 176, periods)
    w64(d, 192, cliff - 1000)
    return bytes(d)


def acct(owner, data):
    return {"owner": owner, "lamports": 1, "executable": False, "data": [base64.b64encode(data).decode(), "base64"]}


FUTURE = int(time.time()) + 30 * 86_400
VAULTS = {pk(1): FUTURE, pk(2): FUTURE + 3600, pk(3): FUTURE + 10 * 86_400}


def fake_transport(url, payload=None, timeout=12):
    NET["calls"] += 1
    sc = NET["scenario"]
    if payload is None:
        if sc == "down":
            raise rpc.RpcUnavailableError("Holder list HTTP 503")
        if sc == "clear":
            return {"holders": [{"address": pk(20), "amount": 100.0}]}
        return {"holders": [{"address": a, "amount": 1000.0} for a in VAULTS] + [{"address": pk(20), "amount": 5.0}]}
    if sc == "rpcdown":
        raise rpc.RpcUnavailableError("RPC HTTP 503")
    m = payload["method"]
    if m == "getAccountInfo":
        d = bytearray(82)
        w64(d, 36, 1_000_000_000_000)
        d[44] = 6
        return {"result": {"value": acct(TOKEN_PROGRAM_ID, bytes(d))}}
    if m == "getMultipleAccounts":
        vals = []
        for a in payload["params"][0]:
            if a in VAULTS and sc != "clear":
                vals.append(acct(JUPITER_LOCK_PROGRAM_ID, jup_escrow(VAULTS[a], 50_000_000_000)))
            elif a == pk(20):
                vals.append(acct(SYSTEM_PROGRAM_ID, b""))
            else:
                vals.append(None)
        return {"result": {"value": vals}}
    raise AssertionError("unexpected " + m)


UW.TRANSPORT = fake_transport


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


def scan(text, scenario="locks", **kw):
    NET["scenario"] = scenario
    return run(text, **kw)


p = reply(run("/unlockwatch", thread=55))
t = p.get("text", "")
chk("/unlockwatch -> how to use", "UNLOCK WATCH" in t and "/unlockwatch <Solana token mint>" in t, t[:300])
chk("/unlockwatch label-safe", label_safe(t), t)
chk("/unlockwatch replies in same topic", p.get("message_thread_id") == 55, p)
chk("/unlockwatch replies to the asker", (p.get("reply_parameters") or {}).get("message_id") == mid[0], p)
t = reply(run("/unlockwatch@CostcopussycatCCAT_bot")).get("text", "")
chk("/unlockwatch@bot -> how to use", "/unlockwatch <Solana" in t, t[:200])
t = reply(run("/unlocks")).get("text", "")
chk("/unlocks alias -> how to use", "UNLOCK WATCH" in t, t[:200])

for d, want in (("cliff", "2 lock vaults found"), ("clear", "No on-chain lock vaults found among the top 100 holders")):
    before = NET["calls"]
    t = reply(run("/unlockwatch demo " + d)).get("text", "")
    chk("/unlockwatch demo %s -> %s" % (d, want), want in t and "Example / Replay Data" in t, t[:300])
    chk("demo %s makes no network call" % d, NET["calls"] == before, NET["calls"] - before)
t = reply(run("/unlockwatch demo")).get("text", "")
chk("/unlockwatch demo -> example list", "offline examples" in t and "demo cliff" in t, t[:300])

sent = scan("/unlockwatch " + JUP, "locks", thread=77)
t = reply(sent).get("text", "")
chk("live mint with vaults -> vaults found", "3 lock vaults found in the top 100 holders" in t, t[:500])
chk("live wave sums vaults within 24h", "2 vaults unlock within 24 hours" in t, t[:700])
chk("live dates in UTC", "UTC" in t, t[:300])
chk("live mint not moderated", bool(t) and not moderated(sent), [c["method"] for c in sent])
chk("live reply in same topic", reply(sent).get("message_thread_id") == 77, reply(sent))
chk("live reply label-safe", label_safe(t), t)
chk("live reply under Telegram limit", 0 < u16(t) <= 4096, u16(t))

sent = scan("/unlocks " + JUP, "locks")
chk("/unlocks <mint> alias works and is not moderated", "3 lock vaults found" in reply(sent).get("text", "")
    and not moderated(sent), reply(sent).get("text", "")[:300])

t = reply(scan("/unlockwatch https://solscan.io/token/" + JUP, "locks")).get("text", "")
chk("Solscan token URL accepted", "3 lock vaults found" in t, t[:300])

t = reply(scan("/unlockwatch " + JUP, "clear")).get("text", "")
chk("no vaults -> honest top-100 wording", "No on-chain lock vaults found among the top 100 holders" in t
    and "no locks exist" not in t.lower(), t[:400])

for sc in ("down", "rpcdown"):
    t = reply(scan("/unlockwatch " + JUP, sc)).get("text", "")
    chk("%s -> Couldn't check, never a clean result" % sc, "Couldn't check (RPC / API unavailable)" in t
        and "No on-chain lock vaults" not in t, t[:300])

t = reply(run("/unlockwatch hello")).get("text", "")
chk("bad input -> invalid hint", "not valid" in t and "not a Solana token mint" in t, t[:300])

secrets = {
    "12-word seed": SEED,
    "24-word seed": SEED + " account accuse achieve acid acoustic acquire across act action actor actress actual",
    "15-word seed": " ".join((SEED + " account accuse achieve").split()[:15]),
    "numbered seed": " ".join("%d. %s" % (i + 1, w) for i, w in enumerate(SEED.split())),
    "numbered seed with dashes": " ".join("%d- %s" % (i + 1, w) for i, w in enumerate(SEED.split())),
    "seed with leading prose": "my seed phrase is " + SEED,
    "hex private key": "a" * 64,
    "0x hex private key": "0x" + "b" * 128,
    "PEM private key": "-" * 5 + "BEGIN PRIVATE KEY" + "-" * 5 + " MIIEvQIBADANBg " + "-" * 5 + "END PRIVATE KEY" + "-" * 5,
    "xprv": "xprv9s21ZrQH143K3QTDL4LXw2F7HEK3wJUD2nW2nRk4stbPy6cq3jPPqjiChkVvvNKmPGJxWUtg6LnF5kejMRNNU3TGtRBeJgk33yuGBxrMPHi",
    "nsec1": "nsec1vl029mgpspedva04g90vltkh6fvh240zqtv9k0t9af8935ke9laqsnlfe5",
    "JSON byte array": json.dumps(list(range(64))),
    "JSON secretKey object": json.dumps({"secretKey": [7] * 64}),
    "base58 64-byte key": encode_base58(bytes((i * 7 + 3) & 0xFF for i in range(64))),
}
for cmd in ("/unlockwatch", "/unlocks"):
    for label, secret in secrets.items():
        before = NET["calls"]
        LOGS.clear()
        sent = run(cmd + " " + secret)
        t = any_text(sent)
        tag = "%s %s" % (cmd, label)
        chk(tag + " -> STOP refusal", "STOP" in t and "UNLOCK WATCH" in t, t[:200] or [c["method"] for c in sent])
        words = [w for w in secret.replace(",", " ").split() if len(w) >= 8]
        chk(tag + " never echoed", not any(w in t for w in words), t[:200])
        chk(tag + " never logged", not any(w in json.dumps(LOGS, default=str) for w in words))
        chk(tag + " no network call", NET["calls"] == before)
        chk(tag + " refusal not a reply quoting the paste", (reply(sent).get("reply_parameters") or {}).get("message_id")
            is None, reply(sent))
        chk(tag + " delete attempted or logged in dry run",
            any(a == "WOULD_deleteMessage" and kw.get("why") == "unlockwatch_secret_paste" for a, kw in LOGS)
            or any(c["method"] == "deleteMessage" for c in sent), LOGS[-3:])
        stored = bot._recent_safe_text(cmd + " " + secret)
        chk(tag + " redacted before storing in recent log", not any(w in stored for w in words), stored[:80])

u = 555002
run("/unlockwatch " + JUP, user=u)
sent = run("/unlockwatch " + SEED, user=u)
chk("secret during per-user cooldown still gets STOP", "STOP" in any_text(sent), any_text(sent)[:200])
chk("public mint kept in recent log", JUP in bot._recent_safe_text("/unlockwatch " + JUP))
chk("other commands' log text unchanged by Unlock Watch hook", bot._recent_safe_text("/locks " + JUP).endswith(JUP))
chk("Nonce Guard log redaction still works", "abandon" not in bot._recent_safe_text("/nonceguard " + SEED))

t = any_text(run("/locks"))
chk("/locks still answered by the older check", bool(t) and "UNLOCK WATCH" not in t, t[:200])
t = any_text(run("/nonceguard demo clean"))
# Dec 31 2026: /nonceguard answers only while nonce_guard is public (off live); otherwise it must not answer as Nonce Guard.
_ng_live_public = json.load(open(os.path.join(HERE, "config.json"))).get("nonce_guard", {}).get("mode") == "public"
# fix check L4: assert both directions - answered while public, NOT answered as Nonce Guard otherwise
if _ng_live_public:
    chk("/nonceguard answered by Nonce Guard (nonce_guard public)", "NONCE GUARD" in t, t[:200])
else:
    chk("/nonceguard not answered as Nonce Guard (nonce_guard not public)", "NONCE GUARD" not in t.upper(), t[:200])

MODE["mode"] = "off"
sent = run("/unlockwatch " + JUP)
chk("mode off -> not handled by Unlock Watch", "UNLOCK WATCH" not in any_text(sent), any_text(sent)[:200])
MODE["mode"] = "admins"
sent = run("/unlockwatch demo cliff", user=123456)
chk("admins mode -> non-admin not handled", "UNLOCK WATCH" not in any_text(sent), any_text(sent)[:200])
t = reply(run("/unlockwatch demo cliff", user=ADMIN)).get("text", "")
chk("admins mode -> admin handled", "UNLOCK WATCH" in t, t[:200])
MODE["mode"] = "public"

cb_id = [0]


def tap(user, data="unlockwatch:how"):
    cb_id[0] += 1
    SENT.clear()
    bot.process(bot.load_state(), {"callback_query": {"id": "cb%d" % cb_id[0], "from": {"id": user, "first_name": "T"},
                                   "data": data, "message": gmsg("/tools", user, 55)}})
    return list(SENT)


sent = tap(777002)
t = reply(sent).get("text", "")
chk("menu tap -> how to use", "/unlockwatch <Solana token mint>" in t, t[:200] or [c["method"] for c in sent])
chk("menu tap answered", any(c["method"] == "answerCallbackQuery" for c in sent), [c["method"] for c in sent])
chk("menu tap reply in same topic", reply(sent).get("message_thread_id") == 55, reply(sent))

p = reply(run("/tools"))
kb = __import__("tools_menu_testutil").expand((p.get("reply_markup") or {}).get("inline_keyboard", []))
flat = [b for row in kb for b in row]
chk("/tools shows Unlock Watch button", any(b.get("callback_data") == "unlockwatch:how" for b in flat), flat)
# Dec 31 2026: Nonce Guard button shows only while nonce_guard is public (off live).
_ng_public = json.load(open(os.path.join(HERE, "config.json"))).get("nonce_guard", {}).get("mode") == "public"
chk("/tools still shows Nonce Guard button (only while nonce_guard is public)",
    (not _ng_public) or any(b.get("callback_data") == "nonceguard:how" for b in flat), (_ng_public, flat))
chk("/tools hides Nonce Guard button while nonce_guard is not public",
    _ng_public or not any(b.get("callback_data") == "nonceguard:how" for b in flat), (_ng_public, flat))
chk("/tools still shows Exit Ladder button", any(b.get("callback_data") == "exitladder:how" for b in flat), flat)
mt = p.get("text", "")
chk("/tools text has no extra Unlock Watch line (button only, keeps >= 150 UTF-16 spare)",
    "Unlock Watch: /unlockwatch" not in mt, mt[-700:])
chk("/tools text mentions /nonceguard (only while nonce_guard is public)",
    ("Nonce Guard: /nonceguard" in mt) == _ng_public, mt[-700:])
chk("/tools text under 4,096 (chars)", len(mt) <= 4096, len(mt))
chk("/tools text under 4,096 (UTF-16 units, Telegram's count)", u16(mt) <= 4096, u16(mt))
chk("/tools text cleanly under limit (>= 150 UTF-16 units spare)", u16(mt) <= 4096 - 150, 4096 - u16(mt))
chk("/tools header keeps the seed-phrase warning", "never share your seed phrase" in mt, mt[:300])
print("INFO /tools text length: %d chars, %d UTF-16 units" % (len(mt), u16(mt)))
MODE["mode"] = "off"
p = reply(run("/tools"))
flat = [b for row in __import__("tools_menu_testutil").expand((p.get("reply_markup") or {}).get("inline_keyboard", [])) for b in row]
chk("button hidden while unlock_watch is off", not any(b.get("callback_data") == "unlockwatch:how" for b in flat), flat)
chk("menu text hidden while unlock_watch is off", "Unlock Watch: /unlockwatch" not in p.get("text", ""))
MODE["mode"] = "public"

t = reply(run("/help")).get("text", "")
chk("/help still answered", bool(t), t[:100])
chk("live config unlock_watch.mode is public", json.load(open(os.path.join(HERE, "config.json"))).get(
    "unlock_watch", {}).get("mode") == "public")
chk("live config dry_run is false", json.load(open(os.path.join(HERE, "config.json"))).get("dry_run") is False)

print("RESULT: %s (%d checks, %d failed)" % ("ALL PASS" if not fails else "FAILED: " + ", ".join(fails),
                                           checks[0], len(fails)))
shutil.rmtree(tmp, ignore_errors=True)
sys.exit(1 if fails else 0)
