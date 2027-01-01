#!/usr/bin/env python3
"""Offline checks for /signdecoder /decode (Sign Decoder) inside bot.py.
Telegram API mocked, DRY_RUN forced, temp state files, RPC replaced by a fake. Nothing is posted."""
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
tmp = tempfile.mkdtemp(prefix="signdecoder_tg_test_")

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
import sign_decoder_tg as SD  # noqa: E402
from sdec import net  # noqa: E402
from sdec import scenarios as S  # noqa: E402
from sdec.base58 import encode_base58  # noqa: E402

SD.SYNC = True
MODE = {"mode": "public", "user_cooldown_seconds": 20, "simulate": True}
SD.cfg = lambda: dict(MODE)
SENT, LOGS = [], []

NET = {"calls": [], "scenario": "ok"}


def fake_transport(endpoint, method, params):
    NET["calls"].append(method)
    if NET["scenario"] == "timeout":
        raise net.LookupError_("timeout", "timeout")
    if method == "simulateTransaction":
        return {"value": {"err": None, "logs": [], "unitsConsumed": 4321, "innerInstructions": []}}
    if method == "getTransaction":
        if NET["scenario"] == "missing":
            return None
        return {"slot": 77, "version": "legacy",
                "transaction": {"signatures": [params[0]], "message": {
                    "accountKeys": [{"pubkey": S.VICTIM, "signer": True, "writable": True}],
                    "recentBlockhash": S.BLOCKHASH,
                    "instructions": [{"program": "system", "programId": S.SYSTEM_PROGRAM,
                                      "parsed": {"type": "assign", "info": {"account": S.VICTIM, "owner": S.ATTACKER}}}]}},
                "meta": {"err": None, "fee": 5000, "preBalances": [10], "postBalances": [5], "innerInstructions": []}}
    raise AssertionError("unexpected method " + method)


SD.TRANSPORT = fake_transport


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
uid = [995000]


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


def keypair_b58():
    from cryptography.hazmat.primitives import serialization as ser
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    k = Ed25519PrivateKey.generate()
    seed = k.private_bytes(ser.Encoding.Raw, ser.PrivateFormat.Raw, ser.NoEncryption())
    pub = k.public_key().public_bytes(ser.Encoding.Raw, ser.PublicFormat.Raw)
    return encode_base58(seed + pub), list(seed + pub)


chk("bot imported sign_decoder_tg", getattr(bot, "sign_decoder_tg", None) is not None)

p = reply(run("/signdecoder", thread=55))
t = p.get("text", "")
chk("/signdecoder -> how to use", "Sign Decoder" in t and "/signdecoder demo fake-airdrop" in t, t[:300])
chk("/signdecoder label-safe", label_safe(t), t)
chk("/signdecoder replies in same topic", p.get("message_thread_id") == 55, p)
chk("/signdecoder replies to the asker", (p.get("reply_parameters") or {}).get("message_id") == mid[0], p)
t = reply(run("/signdecoder@CostcopussycatCCAT_bot")).get("text", "")
chk("/signdecoder@bot -> how to use", "/signdecoder demo fake-airdrop" in t, t[:200])
t = reply(run("/decode")).get("text", "")
chk("/decode alias -> how to use", "/signdecoder demo fake-airdrop" in t, t[:200])
t = reply(run("/signdecoder demo")).get("text", "")
chk("/signdecoder demo -> demo list", "Sign Decoder demos" in t and "wallet-takeover" in t, t[:300])

for arg, verdict in (("demo fake-airdrop", "STOP"), ("demo wallet-takeover", "STOP"),
                     ("demo unlimited-delegate", "CAUTION"), ("demo clean-jupiter", "LOOKS STANDARD")):
    before = len(NET["calls"])
    p = reply(run("/signdecoder " + arg))
    t = p.get("text", "")
    chk("/signdecoder %s -> %s" % (arg, verdict), verdict in t and "practice transaction" in t, t[:400])
    chk("/signdecoder %s makes no network call" % arg, len(NET["calls"]) == before)
    chk("/signdecoder %s label-safe" % arg, label_safe(t), t)
    chk("/signdecoder %s under 4096 UTF-16" % arg, u16(t) <= 4096, u16(t))
t = reply(run("/decode demo wallet-takeover")).get("text", "")
chk("/decode demo wallet-takeover works", "STOP" in t and "Wallet ownership takeover" in t, t[:300])

for s in S.SCENARIOS:
    raw = s["build"]()
    for enc_name, payload in (("base64", base64.b64encode(raw).decode()), ("base58", encode_base58(raw))):
        NET["calls"].clear()
        t = reply(run("/signdecoder " + payload)).get("text", "")
        want = {"fake-airdrop": "STOP", "wallet-takeover": "STOP", "unlimited-delegate": "CAUTION",
                "clean-jupiter": "LOOKS STANDARD"}[s["id"]]
        chk("pasted %s %s -> %s" % (s["id"], enc_name, want), want in t and "pasted transaction" in t, t[:300])
        chk("pasted %s %s simulated read-only" % (s["id"], enc_name), NET["calls"] == ["simulateTransaction"], NET["calls"])
        chk("pasted %s %s shows simulation" % (s["id"], enc_name), "compute units 4321" in t, t[-500:])

NET["scenario"] = "timeout"
t = reply(run("/signdecoder " + base64.b64encode(S.SCENARIOS[0]["build"]()).decode())).get("text", "")
chk("simulation timeout -> offline decode still shown", "STOP" in t and "Live simulation was skipped" in t, t[-400:])
NET["scenario"] = "ok"

MODE["simulate"] = False
NET["calls"].clear()
t = reply(run("/signdecoder " + base64.b64encode(S.SCENARIOS[3]["build"]()).decode())).get("text", "")
chk("simulate=false -> no network call", NET["calls"] == [] and "LOOKS STANDARD" in t, (NET["calls"], t[:200]))
MODE["simulate"] = True

sig = encode_base58(bytes([3] * 64))
NET["calls"].clear()
t = reply(run("/signdecoder " + sig)).get("text", "")
chk("signature lookup with jsonParsed assign -> STOP", "STOP" in t and "landed transaction" in t, t[:400])
chk("signature lookup used getTransaction", NET["calls"] == ["getTransaction"], NET["calls"])
NET["calls"].clear()
t = reply(run("/decode https://solscan.io/tx/" + sig)).get("text", "")
chk("Solscan transaction link accepted", "STOP" in t and NET["calls"] == ["getTransaction"], (NET["calls"], t[:200]))
NET["scenario"] = "missing"
t = reply(run("/signdecoder " + sig)).get("text", "")
chk("unknown signature -> not found message", "not found" in t, t[:300])
NET["scenario"] = "timeout"
t = reply(run("/signdecoder " + sig)).get("text", "")
chk("signature lookup timeout -> clear failure", "timed out" in t, t[:300])
NET["scenario"] = "ok"

t = reply(run("/signdecoder not-a-transaction")).get("text", "")
chk("invalid input -> friendly hint, not echoed", "Could not read" in t and "not-a-transaction" not in t, t[:300])

kp_b58, kp_list = keypair_b58()
SEED = " ".join(["abandon"] * 11 + ["about"])  # standard BIP39 test-vector words, not a real wallet
secrets = {
    "12-word seed": SEED,
    "24-word seed": " ".join(["abandon"] * 23 + ["art"]),
    "numbered seed": " ".join("%d. %s" % (i + 1, w) for i, w in enumerate(SEED.split())),
    "seed with leading prose": "my seed phrase is " + SEED,
    "hex private key": "a" * 64,
    "base58 keypair": kp_b58,
    "base64 keypair": base64.b64encode(bytes(kp_list)).decode(),
    "PEM private key": "-" * 5 + "BEGIN PRIVATE KEY" + "-" * 5 + " MIIEvQIBADANBg " + "-" * 5 + "END PRIVATE KEY" + "-" * 5,
    "xprv": "xprv9s21ZrQH143K3QTDL4LXw2F7HEK3wJUD2nW2nRk4stbPy6cq3jPPqjiChkVvvNKmPGJxWUtg6LnF5kejMRNNU3TGtRBeJgk33yuGBxrMPHi",
    "JSON byte array": json.dumps(kp_list),
    "JSON secretKey object": json.dumps({"secretKey": kp_list}),
}
for cmdname in ("signdecoder", "decode"):
    for label, secret in secrets.items():
        before = len(NET["calls"])
        LOGS.clear()
        sent = run("/%s %s" % (cmdname, secret))
        t = any_text(sent)
        tag = "/%s %s" % (cmdname, label)
        # KEP-591b (Dec 30 2026): in the group, Group Scam Guard now deletes a seed/key paste first and warns the
        # poster by private DM (gsg_seed_notice_dm); no STOP / refusal reply is posted in the group.
        chk(tag + " -> STOP refusal", any(c["method"] == "deleteMessage" and "gsg_seed" in str(c["why"]) for c in sent)
            and any(c["method"] == "sendMessage" and "gsg_seed_notice" in str(c["why"]) for c in sent)
            and not any(c["method"] == "sendMessage" and str(c["why"]).startswith("command:") for c in sent), [(c["method"], c["why"]) for c in sent])
        words = [w for w in secret.replace(",", " ").replace('"', " ").split() if len(w) >= 8]
        chk(tag + " never echoed", not any(w in t for w in words), t[:200])
        chk(tag + " never logged", not any(w in json.dumps(LOGS, default=str) for w in words))
        chk(tag + " no network call", len(NET["calls"]) == before, NET["calls"][before:])
        chk(tag + " refusal not a reply quoting the paste",
            (reply(sent).get("reply_parameters") or {}).get("message_id") is None, reply(sent))
        chk(tag + " delete attempted or logged in dry run",
            any(a == "WOULD_deleteMessage" and kw.get("why") == "signdecoder_secret_paste" for a, kw in LOGS)
            or any(c["method"] == "deleteMessage" for c in sent), LOGS[-3:])
        chk(tag + " not banned/moderated as something else",
            not any(c["method"] in ("banChatMember", "deleteMessage") and "secret" not in str(c["why"])
                        and "gsg_seed" not in str(c["why"]) for c in sent),
            [(c["method"], c["why"]) for c in sent])
        stored = bot._recent_safe_text("/%s %s" % (cmdname, secret))
        chk(tag + " redacted before storing in recent log", not any(w in stored for w in words), stored[:80])
        stored2 = bot._recent_safe_text("/%s@CostcopussycatCCAT_bot %s" % (cmdname, secret))
        chk(tag + " redacted with @bot suffix too", not any(w in stored2 for w in words), stored2[:80])

tx_b64 = base64.b64encode(S.SCENARIOS[0]["build"]()).decode()
chk("normal /signdecoder transaction kept in recent log",
    bot._recent_safe_text("/signdecoder " + tx_b64) == "/signdecoder " + tx_b64)
chk("other commands' log text unchanged by Sign Decoder hook",
    bot._recent_safe_text("/walletradar demo clean") == "/walletradar demo clean")
chk("Wallet Radar log redaction still works", "abandon" not in bot._recent_safe_text("/walletradar " + SEED))
chk("Fee Meter log redaction still works", "abandon" not in bot._recent_safe_text("/feemeter " + SEED))

u = 559102
run("/signdecoder demo clean-jupiter", user=u)
sent = run("/signdecoder " + SEED, user=u)
# KEP-591b (Dec 30 2026): in the group, Group Scam Guard now deletes a seed/key paste first and warns the
# poster by private DM (gsg_seed_notice_dm); no STOP / refusal reply is posted in the group.
chk("secret during per-user cooldown still gets STOP", any(c["method"] == "deleteMessage" and "gsg_seed" in str(c["why"]) for c in sent)
    and any(c["method"] == "sendMessage" and "gsg_seed_notice" in str(c["why"]) for c in sent)
    and not any(c["method"] == "sendMessage" and str(c["why"]).startswith("command:") for c in sent), [(c["method"], c["why"]) for c in sent])
u3 = 559103
run("/signdecoder demo clean-jupiter", user=u3)
sent = run("/signdecoder demo fake-airdrop", user=u3)
chk("per-user cooldown applies to repeat checks", "practice transaction" not in any_text(sent), any_text(sent)[:200])

t = any_text(run("/presign"))
chk("/presign still the older before-you-sign decoder", "Sign Decoder demos" not in t, t[:200])
t = any_text(run("/walletradar"))
chk("/walletradar still answered by Wallet Radar", "Wallet Radar" in t, t[:200])

MODE["mode"] = "off"
t = any_text(run("/signdecoder demo clean-jupiter"))
chk("mode off -> not handled by Sign Decoder", "practice transaction" not in t, t[:200])
MODE["mode"] = "admins"
t = any_text(run("/signdecoder demo clean-jupiter", user=123456))
chk("admins mode -> non-admin not handled", "practice transaction" not in t, t[:200])
t = reply(run("/signdecoder demo clean-jupiter", user=ADMIN)).get("text", "")
chk("admins mode -> admin gets the tool", "practice transaction" in t, t[:200])
MODE["mode"] = "public"

cb_id = [0]


def tap(user, data="signdecoder:how"):
    cb_id[0] += 1
    SENT.clear()
    bot.process(bot.load_state(), {"callback_query": {"id": "cb%d" % cb_id[0], "from": {"id": user, "first_name": "T"},
                                   "data": data, "message": gmsg("/tools", user, 55)}})
    return list(SENT)


sent = tap(779103)
t = reply(sent).get("text", "")
chk("menu tap -> how to use", "/signdecoder demo fake-airdrop" in t, t[:200] or [c["method"] for c in sent])
chk("menu tap answered", any(c["method"] == "answerCallbackQuery" for c in sent), [c["method"] for c in sent])
chk("menu tap reply in same topic", reply(sent).get("message_thread_id") == 55, reply(sent))
chk("menu tap offers copy button",
    any(b.get("copy_text") for row in (reply(sent).get("reply_markup") or {}).get("inline_keyboard", []) for b in row),
    reply(sent).get("reply_markup"))

p = reply(run("/tools"))
kb = __import__("tools_menu_testutil").expand((p.get("reply_markup") or {}).get("inline_keyboard", []))
flat = [b for row in kb for b in row]
chk("/tools shows Sign Decoder button", any(b.get("callback_data") == "signdecoder:how" for b in flat), flat)
for name, data in (("Wallet Radar", "walletradar:how"), ("Fee Meter in chat", "feemeter:how"),
                   ("Sandwich Check", "sandwichcheck:how"), ("Unlock Watch", "unlockwatch:how"),
                   ("Exit Ladder", "exitladder:how")):
    chk("/tools still shows %s button" % name, any(b.get("callback_data") == data for b in flat), flat)
# Dec 30 2026: /tools shows the Nonce Guard button only while nonce_guard is public (nonce_guard.mode is off live).
_ng_public = json.load(open(os.path.join(HERE, "config.json"))).get("nonce_guard", {}).get("mode") == "public"
chk("/tools still shows Nonce Guard button (only while nonce_guard is public)",
    (not _ng_public) or any(b.get("callback_data") == "nonceguard:how" for b in flat), (_ng_public, flat))
chk("/tools hides Nonce Guard button while nonce_guard is not public",
    _ng_public or not any(b.get("callback_data") == "nonceguard:how" for b in flat), (_ng_public, flat))
web = [b.get("url") for b in flat if b.get("url")]
chk("/tools still has the 6 web tool buttons", len(web) == 6, web)
mt = p.get("text", "")
chk("/tools text has no extra Sign Decoder line (button only)", "Sign Decoder" not in mt, mt[-700:])
chk("/tools text under 4,096 (chars)", len(mt) <= 4096, len(mt))
chk("/tools text under 4,096 (UTF-16 units, Telegram's count)", u16(mt) <= 4096, u16(mt))
chk("/tools text cleanly under limit (>= 150 UTF-16 units spare, <= 3,916)", u16(mt) <= 3916, u16(mt))
chk("/tools header keeps the seed-phrase warning", "never share your seed phrase" in mt, mt[:300])
print("INFO /tools text length: %d chars, %d UTF-16 units, spare %d" % (len(mt), u16(mt), 4096 - u16(mt)))
MODE["mode"] = "off"
p = reply(run("/tools"))
flat = [b for row in __import__("tools_menu_testutil").expand((p.get("reply_markup") or {}).get("inline_keyboard", [])) for b in row]
chk("Sign Decoder button hidden while sign_decoder is off", not any(b.get("callback_data") == "signdecoder:how" for b in flat), flat)
MODE["mode"] = "public"

t = reply(run("/help")).get("text", "")
chk("/help still answered", bool(t), t[:100])
live = json.load(open(os.path.join(HERE, "config.json")))
chk("config sign_decoder.mode is public", live.get("sign_decoder", {}).get("mode") == "public")
chk("config dry_run is false", live.get("dry_run") is False)

print("RESULT: %s (%d checks, %d failed)" % ("ALL PASS" if not fails else "FAILED: " + ", ".join(fails),
                                           checks[0], len(fails)))
shutil.rmtree(tmp, ignore_errors=True)
sys.exit(1 if fails else 0)
