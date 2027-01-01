#!/usr/bin/env python3
"""Offline checks for /nonceguard (Nonce Guard) inside bot.py.
Telegram API mocked, DRY_RUN forced, temp state files, RPC replaced by fakes. Nothing is posted."""
import json
import os
import shutil
import sys
import tempfile
import time

os.environ["DRY_RUN"] = "1"
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
tmp = tempfile.mkdtemp(prefix="nonceguard_tg_test_")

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
import nonce_guard_tg as NG  # noqa: E402
import safety_tools  # noqa: E402
from ng.constants import SYSTEM_PROGRAM_ID  # noqa: E402
from ng.rpc import RpcError  # noqa: E402

NG.SYNC = True
MODE = {"mode": "public", "user_cooldown_seconds": 20}
NG.cfg = lambda: dict(MODE)
SENT, LOGS = [], []
NET = {"calls": 0}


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
uid = [980000]
fails = []
checks = [0]

WALLET = "GDSgESGNYEJFmYpRecA1yuG8t1rcyJnuwUpMqMztGsk9"
TAKEOVER = "563aTZEbHpc6JNLfzyT69c9C2qGYGtc7jXAXa9uEReHB"
NONCE_ACCT = "HgddiNb3Se6hVUWY2geEcNPfHRfS5mJg5MUKuovJh8TL"
EXTERNAL = "FBzupAuWEF8tEQn8skjLHvu5BSUmWFTf9QdFfpedRBNe"
SEED = " ".join(["abandon", "ability", "able", "about", "above", "absent", "absorb", "abstract",
                  "absurd", "abuse", "access", "accident"])  # fixture words, not a real wallet


class FakeClient:
    scenario = "safe"

    def __init__(self):
        NET["calls"] += 1

    def sleep(self, s):
        pass

    def get_account_info(self, address, signal=None):
        sc = FakeClient.scenario
        if sc == "down":
            raise RpcError("rpc down")
        if address == NONCE_ACCT:
            return {"snapshot": {"owner": SYSTEM_PROGRAM_ID, "lamports": 1500000},
                    "raw": {"value": {"data": {"parsed": {"info": {"authority": EXTERNAL, "blockhash": "BH"}}}}},
                    "endpoint": "https://solana-rpc.publicnode.com"}
        if sc == "unfunded":
            return {"snapshot": None, "raw": {"value": None}, "endpoint": "https://solana-rpc.publicnode.com"}
        owner = TAKEOVER if sc in ("takeover", "takeover_history_down") else SYSTEM_PROGRAM_ID
        return {"snapshot": {"owner": owner, "lamports": 1000}, "raw": {"value": {"owner": owner}},
                "endpoint": "https://solana-rpc.publicnode.com"}

    def get_signatures_for_address(self, address, limit, signal=None):
        sc = FakeClient.scenario
        if sc == "takeover_history_down":
            raise RpcError("history down")
        if sc == "nonce":
            return {"signatures": ["sigNonce1"], "endpoint": "https://solana-rpc.publicnode.com"}
        return {"signatures": ["sigPlain1"], "endpoint": "https://solana-rpc.publicnode.com"}

    def get_transaction(self, signature, signal=None):
        if signature == "sigNonce1":
            return {"transaction": {"message": {"instructions": [
                {"program": "system", "programId": SYSTEM_PROGRAM_ID, "parsed": {"type": "advanceNonce", "info": {
                    "nonceAccount": NONCE_ACCT, "nonceAuthority": EXTERNAL}}}]}}}
        return {"transaction": {"message": {"instructions": []}}}


NG.CLIENT_FACTORY = FakeClient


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
    return s[-1]["params"] if s else {}


def any_text(sent):
    return " | ".join(c["params"].get("text", "") for c in sent if c["method"] == "sendMessage")


def label_safe(t):
    import re
    return not re.search(r"@[A-Za-z0-9_]", t) and "http" not in t and "Not financial advice" in t


def moderated(sent):
    return any(c["method"] in ("deleteMessage", "banChatMember") for c in sent)


def u16(s):
    return len(s.encode("utf-16-le")) // 2


def scan(text, scenario="safe", **kw):
    FakeClient.scenario = scenario
    return run(text, **kw)


p = reply(run("/nonceguard", thread=55))
t = p.get("text", "")
chk("/nonceguard -> how to use", "NONCE GUARD" in t and "/nonceguard <public Solana wallet address>" in t, t[:300])
chk("/nonceguard label-safe", label_safe(t), t)
chk("/nonceguard replies in same topic", p.get("message_thread_id") == 55, p)
chk("/nonceguard replies to the asker", (p.get("reply_parameters") or {}).get("message_id") == mid[0], p)
t = reply(run("/nonceguard@CostcopussycatCCAT_bot")).get("text", "")
chk("/nonceguard@bot -> how to use", "/nonceguard <public" in t, t[:200])

for d, want in (("clean", "Safe: no takeover"), ("takeover", "WALLET COMPROMISED"), ("nonce", "Caution: durable nonce")):
    before = NET["calls"]
    t = reply(run("/nonceguard demo " + d)).get("text", "")
    chk("/nonceguard demo %s -> %s" % (d, want), want in t and "DEMO" in t, t[:300])
    chk("demo %s makes no network call" % d, NET["calls"] == before, NET["calls"] - before)
t = reply(run("/nonceguard demo")).get("text", "")
chk("/nonceguard demo -> demo list", "offline demos" in t and "demo takeover" in t, t[:300])

sent = scan("/nonceguard " + WALLET, "safe", thread=77)
t = reply(sent).get("text", "")
chk("live safe wallet -> Safe", "Safe: no takeover and no recent nonce traps found" in t, t[:400])
chk("live safe not moderated", bool(t) and not moderated(sent), [c["method"] for c in sent])
chk("live reply in same topic", reply(sent).get("message_thread_id") == 77, reply(sent))
chk("live reply label-safe", label_safe(t), t)
chk("live reply under Telegram limit", 0 < u16(t) <= 4096, u16(t))

t = reply(scan("/nonceguard https://solscan.io/account/" + WALLET, "safe")).get("text", "")
chk("Solscan account URL accepted", "Safe: no takeover" in t, t[:300])

t = reply(scan("/nonceguard " + WALLET, "takeover")).get("text", "")
chk("takeover -> compromised", "WALLET COMPROMISED / OWNER REASSIGNED" in t and "Never send more SOL" in t, t[:500])

t = reply(scan("/nonceguard " + WALLET, "takeover_history_down")).get("text", "")
chk("takeover kept when history read fails (v2 fix)", "WALLET COMPROMISED" in t and "history was incomplete" in t
    and "Couldn't read" not in t, t[:600])

t = reply(scan("/nonceguard " + WALLET, "nonce")).get("text", "")
chk("durable nonce activity -> caution", "Caution: durable nonce activity found" in t
    and "External third party is the nonce authority" in t, t[:700])

t = reply(scan("/nonceguard " + WALLET, "unfunded")).get("text", "")
chk("missing account -> unfunded, not compromised", "Unfunded / never used on-chain" in t
    and "COMPROMISED" not in t, t[:400])

t = reply(scan("/nonceguard " + WALLET, "down")).get("text", "")
chk("RPC down -> read failure, never Safe", "Couldn't read this wallet right now" in t and "Safe:" not in t, t[:300])

t = reply(run("/nonceguard hello")).get("text", "")
chk("bad input -> invalid hint", "not a valid Solana public wallet address" in t, t[:300])
t = reply(run("/nonceguard https://solscan.io/tx/67CGCYKTsfz7RHwixLAPS8uTuEKoGpnuR8eCYih6a6bmwA42uDAdVKeXHAfbqt6X4b"
              "HKHB8v9VbQtLKFPBHxZYpV")).get("text", "")
chk("Solscan tx URL -> invalid, not treated as a secret", "not a valid Solana public wallet address" in t, t[:300])

# ---- secret guard
secrets = {
    "12-word seed": SEED,
    "24-word seed": SEED + " account accuse achieve acid acoustic acquire across act action actor actress actual",
    "15-word seed": " ".join((SEED + " account accuse achieve").split()[:15]),
    "18-word seed": " ".join((SEED + " account accuse achieve acid acoustic acquire").split()[:18]),
    "21-word seed": " ".join((SEED + " account accuse achieve acid acoustic acquire across act action").split()[:21]),
    "numbered seed": " ".join("%d. %s" % (i + 1, w) for i, w in enumerate(SEED.split())),
    "seed with leading prose": "my seed phrase is " + SEED,
    "hex private key": "a" * 64,
    "0x hex private key": "0x" + "b" * 128,
    "PEM private key": "-" * 5 + "BEGIN PRIVATE KEY" + "-" * 5 + " MIIEvQIBADANBg " + "-" * 5 + "END PRIVATE KEY" + "-" * 5,
    "xprv": "xprv9s21ZrQH143K3QTDL4LXw2F7HEK3wJUD2nW2nRk4stbPy6cq3jPPqjiChkVvvNKmPGJxWUtg6LnF5kejMRNNU3TGtRBeJgk33yuGBxrMPHi",
    "nsec1": "nsec1vl029mgpspedva04g90vltkh6fvh240zqtv9k0t9af8935ke9laqsnlfe5",
    "JSON byte array": json.dumps(list(range(64))),
}
from ng.base58 import encode_base58  # noqa: E402
secrets["base58 64-byte key"] = encode_base58(bytes((i * 7 + 3) & 0xFF for i in range(64)))
for label, secret in secrets.items():
    before = NET["calls"]
    LOGS.clear()
    sent = run("/nonceguard " + secret)
    t = any_text(sent)
    # KEP-591b (Dec 30 2026): in the group, Group Scam Guard now deletes a seed/key paste first and warns the
    # poster by private DM (gsg_seed_notice_dm); no STOP / refusal reply is posted in the group.
    chk(label + " -> STOP refusal", any(c["method"] == "deleteMessage" and "gsg_seed" in str(c["why"]) for c in sent)
        and any(c["method"] == "sendMessage" and "gsg_seed_notice" in str(c["why"]) for c in sent)
        and not any(c["method"] == "sendMessage" and str(c["why"]).startswith("command:") for c in sent), [(c["method"], c["why"]) for c in sent])
    words = [w for w in secret.replace(",", " ").split() if len(w) >= 8]
    chk(label + " never echoed", not any(w in t for w in words), t[:200])
    chk(label + " never logged", not any(w in json.dumps(LOGS, default=str) for w in words))
    chk(label + " no network call", NET["calls"] == before)
    chk(label + " refusal not a reply quoting the paste", (reply(sent).get("reply_parameters") or {}).get("message_id")
        is None, reply(sent))
    chk(label + " delete attempted or logged in dry run",
        any(a == "WOULD_deleteMessage" and kw.get("why") == "nonceguard_secret_paste" for a, kw in LOGS)
        or any(c["method"] == "deleteMessage" for c in sent), LOGS[-3:])

# secret during cooldown still warned
u = 555001
run("/nonceguard " + WALLET, user=u)
sent = run("/nonceguard " + SEED, user=u)
# KEP-591b (Dec 30 2026): in the group, Group Scam Guard now deletes a seed/key paste first and warns the
# poster by private DM (gsg_seed_notice_dm); no STOP / refusal reply is posted in the group.
chk("secret during per-user cooldown still gets STOP", any(c["method"] == "deleteMessage" and "gsg_seed" in str(c["why"]) for c in sent)
    and any(c["method"] == "sendMessage" and "gsg_seed_notice" in str(c["why"]) for c in sent)
    and not any(c["method"] == "sendMessage" and str(c["why"]).startswith("command:") for c in sent), [(c["method"], c["why"]) for c in sent])

# ---- stored logs (recent.jsonl / queue) never keep a pasted secret
for label, secret in secrets.items():
    stored = bot._recent_safe_text("/nonceguard " + secret)
    words = [w for w in secret.replace(",", " ").split() if len(w) >= 8]
    chk(label + " redacted before storing in recent log", not any(w in stored for w in words), stored[:80])
chk("public wallet kept in recent log", WALLET in bot._recent_safe_text("/nonceguard " + WALLET))
chk("other commands' log text unchanged by Nonce Guard hook", bot._recent_safe_text("/nonce " + WALLET).endswith(WALLET))

# ---- existing /nonce untouched
chk("/nonce still routed to Phase 16 (not Nonce Guard)", "nonceguard" not in (safety_tools.nonce_reply("") or ""))
t = any_text(run("/nonce"))
chk("/nonce still answered by the older check", bool(t) and "NONCE GUARD" not in t, t[:200])

# ---- modes
MODE["mode"] = "off"
sent = run("/nonceguard " + WALLET)
chk("mode off -> not handled by Nonce Guard", "NONCE GUARD" not in any_text(sent), any_text(sent)[:200])
MODE["mode"] = "admins"
sent = run("/nonceguard demo clean", user=123456)
chk("admins mode -> non-admin not handled", "NONCE GUARD" not in any_text(sent), any_text(sent)[:200])
t = reply(run("/nonceguard demo clean", user=ADMIN)).get("text", "")
chk("admins mode -> admin handled", "NONCE GUARD" in t, t[:200])
MODE["mode"] = "public"

# ---- menu button
cb_id = [0]


def tap(user, data="nonceguard:how"):
    cb_id[0] += 1
    SENT.clear()
    bot.process(bot.load_state(), {"callback_query": {"id": "cb%d" % cb_id[0], "from": {"id": user, "first_name": "T"},
                                   "data": data, "message": gmsg("/tools", user, 55)}})
    return list(SENT)


sent = tap(777001)
t = reply(sent).get("text", "")
chk("menu tap -> how to use", "/nonceguard <public Solana wallet address>" in t, t[:200] or [c["method"] for c in sent])
chk("menu tap answered", any(c["method"] == "answerCallbackQuery" for c in sent), [c["method"] for c in sent])

p = reply(run("/tools"))
kb = __import__("tools_menu_testutil").expand((p.get("reply_markup") or {}).get("inline_keyboard", []))
flat = [b for row in kb for b in row]
chk("/tools shows Nonce Guard button", any(b.get("callback_data") == "nonceguard:how" for b in flat), flat)
chk("/tools still shows Exit Ladder button", any(b.get("callback_data") == "exitladder:how" for b in flat), flat)
chk("/tools still shows Fee Trail button", any(b.get("callback_data") == "feetrail:how" for b in flat), flat)
mt = p.get("text", "")
chk("/tools text mentions /nonceguard", "Nonce Guard: /nonceguard" in mt, mt[-700:])
chk("/tools text mentions /exitladder", "Exit Ladder: /exitladder" in mt, mt[-700:])
chk("/tools text under 4,096 (chars)", len(mt) <= 4096, len(mt))
chk("/tools text under 4,096 (UTF-16 units, Telegram's count)", u16(mt) <= 4096, u16(mt))
chk("/tools text cleanly under limit (>= 150 UTF-16 units spare)", u16(mt) <= 4096 - 150, u16(mt))
chk("/tools header keeps the seed-phrase warning", "never share your seed phrase" in mt, mt[:300])
print("INFO /tools text length: %d chars, %d UTF-16 units" % (len(mt), u16(mt)))
MODE["mode"] = "off"
p = reply(run("/tools"))
flat = [b for row in __import__("tools_menu_testutil").expand((p.get("reply_markup") or {}).get("inline_keyboard", [])) for b in row]
chk("button hidden while nonce_guard is off", not any(b.get("callback_data") == "nonceguard:how" for b in flat), flat)
chk("menu text hidden while nonce_guard is off", "Nonce Guard: /nonceguard" not in p.get("text", ""))
MODE["mode"] = "public"

t = reply(run("/help")).get("text", "")
chk("/help still answered", bool(t), t[:100])
# Dec 31 2026: nonce_guard.mode is intentionally "off" live; accept any valid mode value.
chk("live config nonce_guard.mode is a valid mode (off/admins/public)", json.load(open(os.path.join(HERE, "config.json"))).get(
    "nonce_guard", {}).get("mode") in ("off", "admins", "public"))

print("RESULT: %s (%d checks, %d failed)" % ("ALL PASS" if not fails else "FAILED: " + ", ".join(fails),
                                           checks[0], len(fails)))
shutil.rmtree(tmp, ignore_errors=True)
sys.exit(1 if fails else 0)
