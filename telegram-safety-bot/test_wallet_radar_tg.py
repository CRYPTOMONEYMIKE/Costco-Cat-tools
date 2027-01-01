#!/usr/bin/env python3
"""Offline checks for /walletradar /delegates (Wallet Radar) inside bot.py.
Telegram API mocked, DRY_RUN forced, temp state files, RPC / GoPlus replaced by a fake. Nothing is posted."""
import json
import os
import shutil
import sys
import tempfile
import time

os.environ["DRY_RUN"] = "1"
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
tmp = tempfile.mkdtemp(prefix="walletradar_tg_test_")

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
import wallet_radar_tg as WR  # noqa: E402
from wradar import net  # noqa: E402
from wradar.solana_parse import SPL_TOKEN_PROGRAM  # noqa: F401  # noqa: E402

WR.SYNC = True
MODE = {"mode": "public", "user_cooldown_seconds": 20}
WR.cfg = lambda: dict(MODE)
SENT, LOGS = [], []

SOL = "BF89zRH4MsVxuiagUFMHwxPiMzUn2qqwAqMGaS3a1iHE"
OWNER = "7PREhUk7AUXP2FKKkr4hkiBJYZHKNQfQu8bCAyGnyBML"
EVM = "0xD8dA6BF26964aF9D7eEd9e03E53415D37aA96045"
OTHER = "H8UUeLE3Ycpdbb421Zo19nmC4oZ4vi1EkouQ22H6XDnz"
MINT = "4ViRHbA2wrcP2KWopYVjPCkN7p1SeSs2SRUR4E9TP6Kf"
ACC = "9t7pwyZcxysyehNah9MjH8rEoGhtpnubvnf78sBP8NYY"
SEED = " ".join(["abandon", "ability", "able", "about", "above", "absent", "absorb", "abstract",
                 "absurd", "abuse", "access", "accident"])  # fixture words, not a real wallet

NET = {"calls": [], "scenario": "clean"}


class FakeTransport:
    def rpc(self, endpoint, method, params):
        NET["calls"].append(("rpc", method))
        sc = NET["scenario"]
        if sc == "timeout":
            raise net.LookupError_("timeout", "timeout")
        if method == "getTokenAccountsByOwner":
            prog = params[1]["programId"]
            if sc == "risky" and prog == SPL_TOKEN_PROGRAM:
                return {"value": [{"pubkey": ACC, "account": {"data": {"program": "spl-token", "parsed": {"info": {
                    "mint": MINT, "owner": OWNER, "delegate": OTHER,
                    "delegatedAmount": {"amount": "250", "uiAmountString": "250"},
                    "tokenAmount": {"amount": "250", "decimals": 0, "uiAmountString": "250"}}}}}}]}
            return {"value": []}
        return {"value": []}

    def goplus(self, chain_id, address):
        NET["calls"].append(("goplus", chain_id))
        if NET["scenario"] == "evm-unlimited":
            return {"code": 1, "result": [{
                "token_address": "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48", "token_symbol": "USDC",  # nosec B105 - public USDC token fixture, not a secret
                "token_name": "USD Coin", "malicious_address": 0, "malicious_behavior": [],  # nosec B105 - public USDC token fixture, not a secret
                "approved_list": [{"approved_contract": "0xf1c7100000000000000000000000000000000bad",
                                   "approved_amount": "Unlimited",
                                   "address_info": {"contract_name": "Spender", "doubt_list": 0, "trust_list": 0,
                                                    "malicious_behavior": []}}]}]}
        if NET["scenario"] == "goplus-429":
            raise net.LookupError_("HTTP 429", None, 429)
        return {"code": 1, "result": []}


WR.TRANSPORT = FakeTransport()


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
uid = [994000]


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
    return not re.search(r"@[A-Za-z0-9_]", t) and "http" not in t and "Not financial advice" in t


def u16(s):
    return len(s.encode("utf-16-le")) // 2


chk("bot imported wallet_radar_tg", bot.wallet_radar_tg is WR or bot.wallet_radar_tg is not None)

p = reply(run("/walletradar", thread=55))
t = p.get("text", "")
chk("/walletradar -> how to use", "Wallet Radar" in t and "/walletradar demo clean" in t, t[:300])
chk("/walletradar label-safe", label_safe(t), t)
chk("/walletradar replies in same topic", p.get("message_thread_id") == 55, p)
chk("/walletradar replies to the asker", (p.get("reply_parameters") or {}).get("message_id") == mid[0], p)
t = reply(run("/walletradar@CostcopussycatCCAT_bot")).get("text", "")
chk("/walletradar@bot -> how to use", "/walletradar demo clean" in t, t[:200])
t = reply(run("/delegates")).get("text", "")
chk("/delegates alias -> how to use", "/walletradar demo clean" in t, t[:200])
t = reply(run("/walletradar demo")).get("text", "")
chk("/walletradar demo -> how to use", "/walletradar demo clean" in t, t[:200])

for arg, grade, needle in (("demo clean", "Grade A", "No risky delegates"),
                           ("demo risky", "Grade F", "permanent delegate"),
                           ("demo evm", "Grade D", "Unlimited USDC approval")):
    before = len(NET["calls"])
    p = reply(run("/walletradar " + arg))
    t = p.get("text", "")
    chk("/walletradar %s -> %s" % (arg, grade), grade in t and needle in t and "fictional demo" in t, t[:400])
    chk("/walletradar %s makes no network call" % arg, len(NET["calls"]) == before)
    chk("/walletradar %s label-safe" % arg, label_safe(t), t)
    chk("/walletradar %s under 4096 UTF-16" % arg, u16(t) <= 4096, u16(t))
t = reply(run("/delegates demo risky")).get("text", "")
chk("/delegates demo risky works", "Grade F" in t, t[:200])

NET["scenario"] = "clean"
NET["calls"].clear()
t = reply(run("/walletradar " + SOL)).get("text", "")
chk("live clean Solana wallet -> Grade A", "Grade A" in t and "Live" not in t[:0] and "fictional" not in t, t[:300])
chk("live Solana lookup used RPC", any(c[0] == "rpc" for c in NET["calls"]), NET["calls"])
chk("live clean label-safe", label_safe(t), t)

NET["scenario"] = "risky"
t = reply(run("/walletradar " + OWNER)).get("text", "")
chk("live Solana delegate -> danger finding", "Someone else can move tokens" in t and "Grade" in t and "Grade A" not in t, t[:500])

NET["scenario"] = "timeout"
t = reply(run("/walletradar " + SOL)).get("text", "")
chk("RPC timeout -> clear failure", "could not finish" in t and "timed out" in t, t[:300])

NET["scenario"] = "clean"
t = reply(run("/walletradar https://solscan.io/account/" + SOL)).get("text", "")
chk("Solscan account link accepted", "Grade A" in t, t[:300] or "no reply")

NET["scenario"] = "evm-unlimited"
NET["calls"].clear()
t = reply(run("/walletradar " + EVM + " base")).get("text", "")
chk("live EVM unlimited approval on Base", "Unlimited USDC approval" in t and "(Base)" in t, t[:400])
chk("EVM lookup used GoPlus chain 8453", ("goplus", "8453") in NET["calls"], NET["calls"])
NET["calls"].clear()
t = reply(run("/walletradar https://polygonscan.com/address/" + EVM)).get("text", "")
chk("Polygonscan link picks Polygon", ("goplus", "137") in NET["calls"] and "(Polygon)" in t, (NET["calls"], t[:200]))
NET["scenario"] = "clean"
t = reply(run("/walletradar " + EVM)).get("text", "")
chk("live clean EVM -> Grade A", "Grade A" in t and "(Ethereum)" in t, t[:300])
NET["scenario"] = "goplus-429"
t = reply(run("/walletradar " + EVM)).get("text", "")
chk("GoPlus 429 -> rate limit message", "rate-limiting" in t, t[:300])
NET["scenario"] = "clean"

t = reply(run("/walletradar not-a-wallet")).get("text", "")
chk("invalid input -> friendly hint, not echoed", "does not look like" in t and "not-a-wallet" not in t, t[:300])

secrets = {
    "12-word seed": SEED,
    "24-word seed": SEED + " account accuse achieve acid acoustic acquire across act action actor actress actual",
    "numbered seed": " ".join("%d. %s" % (i + 1, w) for i, w in enumerate(SEED.split())),
    "numbered seed with dashes": " ".join("%d- %s" % (i + 1, w) for i, w in enumerate(SEED.split())),
    "seed with leading prose": "my seed phrase is " + SEED,
    "hex private key": "a" * 64,
    "0x hex seed": "0x" + "b" * 64,
    "base58 keypair": "2" * 88,
    "PEM private key": "-" * 5 + "BEGIN PRIVATE KEY" + "-" * 5 + " MIIEvQIBADANBg " + "-" * 5 + "END PRIVATE KEY" + "-" * 5,
    "xprv": "xprv9s21ZrQH143K3QTDL4LXw2F7HEK3wJUD2nW2nRk4stbPy6cq3jPPqjiChkVvvNKmPGJxWUtg6LnF5kejMRNNU3TGtRBeJgk33yuGBxrMPHi",
    "JSON byte array": json.dumps(list(range(64))),
    "JSON secretKey object": json.dumps({"secretKey": [7] * 64}),
    "seed plus chain word": SEED + " base",
}
for cmdname in ("walletradar", "delegates"):
    for label, secret in secrets.items():
        before = len(NET["calls"])
        LOGS.clear()
        sent = run("/%s %s" % (cmdname, secret))
        t = any_text(sent)
        tag = "/%s %s" % (cmdname, label)
        chk(tag + " -> STOP refusal", "STOP" in t, t[:200] or [c["method"] for c in sent])
        words = [w for w in secret.replace(",", " ").replace('"', " ").split() if len(w) >= 8]
        chk(tag + " never echoed", not any(w in t for w in words), t[:200])
        chk(tag + " never logged", not any(w in json.dumps(LOGS, default=str) for w in words))
        chk(tag + " no network call", len(NET["calls"]) == before, NET["calls"][before:])
        chk(tag + " refusal not a reply quoting the paste", (reply(sent).get("reply_parameters") or {}).get("message_id") is None,
            reply(sent))
        chk(tag + " delete attempted or logged in dry run",
            any(a == "WOULD_deleteMessage" and kw.get("why") == "walletradar_secret_paste" for a, kw in LOGS)
            or any(c["method"] == "deleteMessage" for c in sent), LOGS[-3:])
        chk(tag + " not banned/moderated as something else",
            not any(c["method"] in ("banChatMember", "deleteMessage") and "secret" not in str(c["why"]) for c in sent),
            [(c["method"], c["why"]) for c in sent])
        stored = bot._recent_safe_text("/%s %s" % (cmdname, secret))
        chk(tag + " redacted before storing in recent log", not any(w in stored for w in words), stored[:80])
        stored2 = bot._recent_safe_text("/%s@CostcopussycatCCAT_bot %s" % (cmdname, secret))
        chk(tag + " redacted with @bot suffix too", not any(w in stored2 for w in words), stored2[:80])

chk("normal /walletradar text kept in recent log", bot._recent_safe_text("/walletradar " + SOL) == "/walletradar " + SOL)
chk("other commands' log text unchanged by Wallet Radar hook",
    bot._recent_safe_text("/sandwichcheck demo clean") == "/sandwichcheck demo clean")
chk("Fee Meter log redaction still works", "abandon" not in bot._recent_safe_text("/feemeter " + SEED))
chk("Sandwich Check log redaction still works", "abandon" not in bot._recent_safe_text("/sandwichcheck " + SEED))

u = 559002
run("/walletradar demo clean", user=u)
sent = run("/walletradar " + SEED, user=u)
chk("secret during per-user cooldown still gets STOP", "STOP" in any_text(sent), any_text(sent)[:200])
u3 = 559003
run("/walletradar demo clean", user=u3)
sent = run("/walletradar demo risky", user=u3)
chk("per-user cooldown applies to repeat checks", "Wallet Radar" not in any_text(sent), any_text(sent)[:200])

t = any_text(run("/approvals " + EVM))
chk("/approvals still the older EVM approval viewer", "Wallet Radar" not in t, t[:200])
t = any_text(run("/nonceguard"))
# Dec 31 2026: /nonceguard answers only while nonce_guard is public (off live); otherwise it must not answer as Nonce Guard.
_ng_live_public = json.load(open(os.path.join(HERE, "config.json"))).get("nonce_guard", {}).get("mode") == "public"
# fix check L4: Wallet Radar never captures /nonceguard; Nonce Guard answers only while public
chk("/nonceguard not captured by Wallet Radar", "Wallet Radar" not in t, t[:200])
if _ng_live_public:
    chk("/nonceguard answered by Nonce Guard (nonce_guard public)", "NONCE GUARD" in t.upper(), t[:200])
else:
    chk("/nonceguard not answered as Nonce Guard (nonce_guard not public)", "NONCE GUARD" not in t.upper(), t[:200])

MODE["mode"] = "off"
t = any_text(run("/walletradar demo clean"))
chk("mode off -> not handled by Wallet Radar", "fictional demo" not in t, t[:200])
MODE["mode"] = "admins"
t = any_text(run("/walletradar demo clean", user=123456))
chk("admins mode -> non-admin not handled", "fictional demo" not in t, t[:200])
t = reply(run("/walletradar demo clean", user=ADMIN)).get("text", "")
chk("admins mode -> admin gets the tool", "fictional demo" in t, t[:200])
MODE["mode"] = "public"

cb_id = [0]


def tap(user, data="walletradar:how"):
    cb_id[0] += 1
    SENT.clear()
    bot.process(bot.load_state(), {"callback_query": {"id": "cb%d" % cb_id[0], "from": {"id": user, "first_name": "T"},
                                   "data": data, "message": gmsg("/tools", user, 55)}})
    return list(SENT)


sent = tap(779003)
t = reply(sent).get("text", "")
chk("menu tap -> how to use", "/walletradar demo clean" in t, t[:200] or [c["method"] for c in sent])
chk("menu tap answered", any(c["method"] == "answerCallbackQuery" for c in sent), [c["method"] for c in sent])
chk("menu tap reply in same topic", reply(sent).get("message_thread_id") == 55, reply(sent))
chk("menu tap offers copy button", any(b.get("copy_text") for row in (reply(sent).get("reply_markup") or {}).get("inline_keyboard", []) for b in row),
    reply(sent).get("reply_markup"))

p = reply(run("/tools"))
kb = __import__("tools_menu_testutil").expand((p.get("reply_markup") or {}).get("inline_keyboard", []))
flat = [b for row in kb for b in row]
chk("/tools shows Wallet Radar button", any(b.get("callback_data") == "walletradar:how" for b in flat), flat)
for name, data in (("Fee Meter in chat", "feemeter:how"), ("Sandwich Check", "sandwichcheck:how"),
                   ("Unlock Watch", "unlockwatch:how"), ("Nonce Guard", "nonceguard:how"), ("Exit Ladder", "exitladder:how")):
    if data == "nonceguard:how":   # Dec 31 2026: Nonce Guard button shows only while nonce_guard is public (off live)
        _ng_public = json.load(open(os.path.join(HERE, "config.json"))).get("nonce_guard", {}).get("mode") == "public"
        _has = any(b.get("callback_data") == data for b in flat)
        chk("/tools still shows Nonce Guard button (only while nonce_guard is public)", (not _ng_public) or _has, (_ng_public, flat))
        chk("/tools hides Nonce Guard button while nonce_guard is not public", _ng_public or not _has, (_ng_public, flat))
        continue
    chk("/tools still shows %s button" % name, any(b.get("callback_data") == data for b in flat), flat)
web = [b.get("url") for b in flat if b.get("url")]
chk("/tools still has the 6 web tool buttons", len(web) == 6, web)
mt = p.get("text", "")
chk("/tools text has no extra Wallet Radar line (button only)", "Wallet Radar" not in mt, mt[-700:])
chk("/tools text under 4,096 (chars)", len(mt) <= 4096, len(mt))
chk("/tools text under 4,096 (UTF-16 units, Telegram's count)", u16(mt) <= 4096, u16(mt))
chk("/tools text cleanly under limit (>= 150 UTF-16 units spare, <= 3,916)", u16(mt) <= 3916, u16(mt))
chk("/tools header keeps the seed-phrase warning", "never share your seed phrase" in mt, mt[:300])
print("INFO /tools text length: %d chars, %d UTF-16 units, spare %d" % (len(mt), u16(mt), 4096 - u16(mt)))
MODE["mode"] = "off"
p = reply(run("/tools"))
flat = [b for row in __import__("tools_menu_testutil").expand((p.get("reply_markup") or {}).get("inline_keyboard", [])) for b in row]
chk("Wallet Radar button hidden while wallet_radar is off", not any(b.get("callback_data") == "walletradar:how" for b in flat), flat)
MODE["mode"] = "public"

t = reply(run("/help")).get("text", "")
chk("/help still answered", bool(t), t[:100])
live = json.load(open(os.path.join(HERE, "config.json")))
chk("live config wallet_radar.mode is public", live.get("wallet_radar", {}).get("mode") == "public")
chk("live config dry_run is false", live.get("dry_run") is False)

print("RESULT: %s (%d checks, %d failed)" % ("ALL PASS" if not fails else "FAILED: " + ", ".join(fails),
                                           checks[0], len(fails)))
shutil.rmtree(tmp, ignore_errors=True)
sys.exit(1 if fails else 0)
