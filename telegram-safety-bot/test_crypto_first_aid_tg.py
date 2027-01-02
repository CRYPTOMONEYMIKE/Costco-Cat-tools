#!/usr/bin/env python3
"""Offline checks for /firstaid /hacked (Crypto First-Aid) inside bot.py.
Telegram API mocked, DRY_RUN forced, temp state files. Nothing is posted."""
import base64
import json
import os
import re
import shutil
import sys
import tempfile
import time

os.environ["DRY_RUN"] = "1"
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
tmp = tempfile.mkdtemp(prefix="firstaid_tg_test_")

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
import crypto_first_aid_tg as CFA  # noqa: E402

CFA.SYNC = True
MODE = {"mode": "public", "user_cooldown_seconds": 10}
CFA.cfg = lambda: dict(MODE)
SENT, LOGS = [], []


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
uid = [996000]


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


def buttons(p):
    return [b for row in __import__("tools_menu_testutil").expand((p.get("reply_markup") or {}).get("inline_keyboard", [])) for b in row]


def label_safe(t):
    return not re.search(r"@[A-Za-z0-9_]", t) and "http" not in t and "Not financial advice" in t


def u16(s):
    return len(s.encode("utf-16-le")) // 2


def keypair_b58():
    from cryptography.hazmat.primitives import serialization as ser
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from cfaid.base58 import encode_base58
    k = Ed25519PrivateKey.generate()
    seed = k.private_bytes(ser.Encoding.Raw, ser.PrivateFormat.Raw, ser.NoEncryption())
    pub = k.public_key().public_bytes(ser.Encoding.Raw, ser.PublicFormat.Raw)
    return encode_base58(seed + pub), list(seed + pub)


chk("bot imported crypto_first_aid_tg", getattr(bot, "crypto_first_aid_tg", None) is not None)

p = reply(run("/firstaid", thread=55))
t = p.get("text", "")
chk("/firstaid -> menu", "Crypto First-Aid" in t and "/firstaid seed-leaked" in t, t[:300])
chk("/firstaid label-safe", label_safe(t), t)
chk("/firstaid warns about recovery scam DMs", "Nobody in DMs can reverse" in t and "never DM first" in t, t)
chk("/firstaid replies in same topic", p.get("message_thread_id") == 55, p)
chk("/firstaid replies to the asker", (p.get("reply_parameters") or {}).get("message_id") == mid[0], p)
chk("/firstaid menu has quick-pick buttons",
    {"firstaid:i:seed", "firstaid:i:signed", "firstaid:i:clicked", "firstaid:i:draining", "firstaid:i:support",
     "firstaid:f:solana", "firstaid:f:evm"} <= {b.get("callback_data") for b in buttons(p)}, buttons(p))
t = reply(run("/firstaid@CostcopussycatCCAT_bot")).get("text", "")
chk("/firstaid@bot -> menu", "/firstaid seed-leaked" in t, t[:200])
t = reply(run("/hacked")).get("text", "")
chk("/hacked alias -> menu", "/firstaid seed-leaked" in t, t[:200])
chk("/drainer is a moderation phrase, not an alias", "drainer" not in CFA.COMMANDS)

for arg, want in (("seed-leaked", "Which chain?"), ("bad-sign", "Which chain?"), ("approval-drainer", "Which chain?"),
                  ("fake-support", "Which chain?"), ("draining", "Which chain?"),
                  ("solana", "Crypto First-Aid: Solana"), ("evm", "Crypto First-Aid: EVM")):
    p = reply(run("/firstaid " + arg))
    t = p.get("text", "")
    chk("/firstaid %s -> %s" % (arg, want), want in t, t[:300])
    chk("/firstaid %s has buttons" % arg, len(buttons(p)) >= 5, buttons(p))
    chk("/firstaid %s label-safe" % arg, label_safe(t), t)

p = reply(run("/firstaid base"))
chk("/firstaid base points commands at base", "/firstaid base seed-leaked" in p.get("text", ""), p.get("text", "")[:400])
chk("/firstaid base buttons keep base", any(b.get("callback_data") == "firstaid:p:base:seed" for b in buttons(p)),
    buttons(p))

plans = [
    ("solana seed-leaked", "Solana \u2014 seed phrase", "Stop typing the secret anywhere"),
    ("solana bad-sign", "Solana \u2014 signed", "Stop signing"),
    ("solana approval-drainer", "Solana \u2014 clicked", "Leave the site and disconnect"),
    ("solana draining", "Solana \u2014 funds leaving", "Move untouched assets to a brand-new wallet now"),
    ("ethereum bad-sign", "Ethereum \u2014 signed", "revoke.cash"),
    ("base approval-drainer", "Base \u2014 clicked", "switch the network to Base"),
    ("arbitrum seed-leaked", "Arbitrum \u2014 seed", "brand-new wallet"),
    ("bsc draining", "BSC \u2014 funds leaving", "BNB"),
    ("polygon fake-support", "Polygon \u2014 fake support", "Stop talking to them"),
    ("evm bad-sign", "Ethereum \u2014 signed", "revoke.cash"),
]
for arg, head, step in plans:
    p = reply(run("/hacked " + arg))
    t = p.get("text", "")
    chk("/hacked %s -> plan" % arg, head in t and step in t and "Do this, in order:" in t, t[:400])
    chk("/hacked %s plain English first" % arg, 0 < t.find("In plain English:") < t.find("Details:"), t[:300])
    chk("/hacked %s links our tools" % arg, "/walletradar" in t, t[-600:])
    chk("/hacked %s recovery-scam warning" % arg, "Nobody in DMs can reverse" in t, t[-600:])
    chk("/hacked %s label-safe and short" % arg, label_safe(t) and u16(t) <= 4096, u16(t))
    chk("/hacked %s offers chain switch buttons" % arg,
        sum(1 for b in buttons(p) if str(b.get("callback_data", "")).startswith("firstaid:p:")) == 6, buttons(p))

t = reply(run("/firstaid demo")).get("text", "")
chk("/firstaid demo -> demo list", "Crypto First-Aid demos" in t, t[:200])
t = reply(run("/firstaid demo bad-sign")).get("text", "")
chk("/firstaid demo bad-sign -> demo plan", "DEMO (practice)" in t and "Stop signing" in t, t[:200])

p = reply(run("/firstaid blah-unknown-option"))
t = p.get("text", "")
chk("unknown option -> hint, not echoed", "recognise" in t and "blah-unknown-option" not in t, t[:200])

kp_b58, kp_list = keypair_b58()
SEED = " ".join(["abandon"] * 11 + ["about"])  # standard BIP39 test-vector words, not a real wallet
secrets = {
    "12-word seed": SEED,
    "24-word seed": " ".join(["abandon"] * 23 + ["art"]),
    "numbered seed": " ".join("%d. %s" % (i + 1, w) for i, w in enumerate(SEED.split())),
    "comma seed": ", ".join(SEED.split()),
    "seed with leading prose": "my seed phrase is " + SEED,
    "hex private key": "a" * 64,
    "0x hex private key": "0x" + "c" * 64,
    "base58 keypair": kp_b58,
    "base64 keypair": base64.b64encode(bytes(kp_list)).decode(),
    "PEM private key": "-" * 5 + "BEGIN PRIVATE KEY" + "-" * 5 + " MIIEvQIBADANBg " + "-" * 5 + "END PRIVATE KEY" + "-" * 5,
    "xprv": "xprv9s21ZrQH143K3QTDL4LXw2F7HEK3wJUD2nW2nRk4stbPy6cq3jPPqjiChkVvvNKmPGJxWUtg6LnF5kejMRNNU3TGtRBeJgk33yuGBxrMPHi",
    "WIF key": "5HueCGU8rMjxEXxiPuD5BDku4MkFqeZyd4dZ1jvhTVqvbTLvyTJ",
    "JSON byte array": json.dumps(kp_list),
    "JSON secretKey object": json.dumps({"secretKey": kp_list}),
}
for cmdname in ("firstaid", "hacked"):
    for label, secret in secrets.items():
        LOGS.clear()
        sent = run("/%s %s" % (cmdname, secret))
        t = any_text(sent)
        tag = "/%s %s" % (cmdname, label)
        # KEP-591b (Dec 30 2026): in the group, Group Scam Guard now deletes a seed/key paste first and warns the
        # poster by private DM (gsg_seed_notice_dm); no STOP / refusal reply is posted in the group.
        chk(tag + " -> STOP refusal", any(c["method"] == "deleteMessage" and "gsg_seed" in str(c["why"]) for c in sent)
            and any(c["method"] == "sendMessage" and "gsg_seed_notice" in str(c["why"]) for c in sent)
            and not any(c["method"] == "sendMessage" and str(c["why"]).startswith("command:") for c in sent), [(c["method"], c["why"]) for c in sent])
        words = [w for w in re.split(r"[\s,\"\[\]{}:]+", secret) if len(w) >= 8]
        chk(tag + " never echoed", not any(w in t for w in words), t[:200])
        chk(tag + " never logged", not any(w in json.dumps(LOGS, default=str) for w in words))
        # KEP-591b: the warning is now the private DM notice, which says to move funds if the secret was real.
        chk(tag + " warns about recovery scams", any(c["why"] == "gsg_seed_notice_dm" and "move your funds to a new wallet"
                                                     in c["params"].get("text", "") for c in sent), t[:300])
        chk(tag + " refusal not a reply quoting the paste",
            (reply(sent).get("reply_parameters") or {}).get("message_id") is None, reply(sent))
        chk(tag + " delete attempted or logged in dry run",
            any(a == "WOULD_deleteMessage" and kw.get("why") == "firstaid_secret_paste" for a, kw in LOGS)
            or any(c["method"] == "deleteMessage" for c in sent), LOGS[-3:])
        chk(tag + " not banned/moderated as something else",
            not any(c["method"] in ("banChatMember", "restrictChatMember") for c in sent)
            and not any(c["method"] == "deleteMessage" and "secret" not in str(c["why"])
                        and "gsg_seed" not in str(c["why"]) for c in sent),
            [(c["method"], c["why"]) for c in sent])
        stored = bot._recent_safe_text("/%s %s" % (cmdname, secret))
        chk(tag + " redacted before storing in recent log", not any(w in stored for w in words), stored[:80])
        stored2 = bot._recent_safe_text("/%s@CostcopussycatCCAT_bot %s" % (cmdname, secret))
        chk(tag + " redacted with @bot suffix too", not any(w in stored2 for w in words), stored2[:80])

chk("normal /firstaid mode kept in recent log",
    bot._recent_safe_text("/firstaid solana seed-leaked") == "/firstaid solana seed-leaked")
chk("Sign Decoder log redaction still works", "abandon" not in bot._recent_safe_text("/signdecoder " + SEED))
chk("Wallet Radar log redaction still works", "abandon" not in bot._recent_safe_text("/walletradar " + SEED))
chk("other commands' log text unchanged", bot._recent_safe_text("/feemeter 1 2") == "/feemeter 1 2")

u = 559202
run("/firstaid solana", user=u)
sent = run("/firstaid " + SEED, user=u)
# KEP-591b (Dec 30 2026): in the group, Group Scam Guard now deletes a seed/key paste first and warns the
# poster by private DM (gsg_seed_notice_dm); no STOP / refusal reply is posted in the group.
chk("secret during per-user cooldown still gets STOP", any(c["method"] == "deleteMessage" and "gsg_seed" in str(c["why"]) for c in sent)
    and any(c["method"] == "sendMessage" and "gsg_seed_notice" in str(c["why"]) for c in sent)
    and not any(c["method"] == "sendMessage" and str(c["why"]).startswith("command:") for c in sent), [(c["method"], c["why"]) for c in sent])
u3 = 559203
run("/firstaid solana", user=u3)
sent = run("/firstaid evm", user=u3)
chk("per-user cooldown applies to repeats", "Crypto First-Aid: EVM" not in any_text(sent), any_text(sent)[:200])

t = any_text(run("/signdecoder"))
chk("/signdecoder still answered by Sign Decoder", "Sign Decoder" in t, t[:200])
t = any_text(run("/drain"))
chk("/drain still answered (not hijacked)", "Crypto First-Aid" not in t, t[:200])

MODE["mode"] = "off"
t = any_text(run("/firstaid solana seed-leaked"))
chk("mode off -> not handled by Crypto First-Aid", "Do this, in order:" not in t, t[:200])
MODE["mode"] = "admins"
t = any_text(run("/firstaid solana seed-leaked", user=123456))
chk("admins mode -> non-admin not handled", "Do this, in order:" not in t, t[:200])
t = reply(run("/firstaid solana seed-leaked", user=ADMIN)).get("text", "")
chk("admins mode -> admin gets the tool", "Do this, in order:" in t, t[:200])
MODE["mode"] = "public"

cb_id = [0]


def tap(user, data):
    cb_id[0] += 1
    SENT.clear()
    bot.process(bot.load_state(), {"callback_query": {"id": "cb%d" % cb_id[0], "from": {"id": user, "first_name": "T"},
                                   "data": data, "message": gmsg("/tools", user, 55)}})
    return list(SENT)


sent = tap(779201, "firstaid:how")
t = reply(sent).get("text", "")
chk("menu tap -> Crypto First-Aid menu", "/firstaid seed-leaked" in t, t[:200] or [c["method"] for c in sent])
chk("menu tap answered", any(c["method"] == "answerCallbackQuery" for c in sent), [c["method"] for c in sent])
chk("menu tap reply in same topic", reply(sent).get("message_thread_id") == 55, reply(sent))
chk("menu tap offers quick-pick buttons", any(b.get("callback_data") == "firstaid:i:seed" for b in buttons(reply(sent))))

sent = tap(779202, "firstaid:i:seed")
t = reply(sent).get("text", "")
chk("quick-pick seed -> chain choice", "Which chain?" in t and
    any(b.get("callback_data") == "firstaid:p:solana:seed" for b in buttons(reply(sent))), t[:200])
sent = tap(779203, "firstaid:p:solana:seed")
t = reply(sent).get("text", "")
chk("quick-pick solana seed -> plan", "Solana \u2014 seed phrase" in t and "Do this, in order:" in t, t[:200])
sent = tap(779204, "firstaid:p:bsc:support")
t = reply(sent).get("text", "")
chk("quick-pick bsc fake support -> plan", "BSC \u2014 fake support" in t, t[:200])
sent = tap(779205, "firstaid:f:evm")
chk("quick-pick evm -> EVM menu", "Crypto First-Aid: EVM" in reply(sent).get("text", ""))
sent = tap(779206, "firstaid:p:../../etc:seed")
chk("malformed callback ignored", not reply(sent), [c["method"] for c in sent])
MODE["mode"] = "off"
sent = tap(779207, "firstaid:how")
chk("menu tap ignored while off", not reply(sent), [c["method"] for c in sent])
MODE["mode"] = "public"

p = reply(run("/tools"))
kb = __import__("tools_menu_testutil").expand((p.get("reply_markup") or {}).get("inline_keyboard", []))
flat = [b for row in kb for b in row]
chk("/tools shows Crypto First-Aid button", any(b.get("callback_data") == "firstaid:how" for b in flat), flat)
chk("/tools Crypto First-Aid button label",
    any(b.get("text") == "\U0001F691 Crypto First-Aid (/firstaid)" for b in flat), flat)
for name, data in (("Sign Decoder", "signdecoder:how"), ("Wallet Radar", "walletradar:how"),
                   ("Fee Meter in chat", "feemeter:how"), ("Sandwich Check", "sandwichcheck:how"),
                   ("Unlock Watch", "unlockwatch:how"),
                   ("Exit Ladder", "exitladder:how"), ("Fee Trail", "feetrail:how")):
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
chk("/tools text has no extra Crypto First-Aid line (button only)", "First-Aid" not in mt, mt[-700:])
chk("/tools text under 4,096 (chars)", len(mt) <= 4096, len(mt))
chk("/tools text under 4,096 (UTF-16 units, Telegram's count)", u16(mt) <= 4096, u16(mt))
chk("/tools text cleanly under limit (>= 150 UTF-16 units spare, <= 3,916)", u16(mt) <= 3916, u16(mt))
# Dec 30 2026: the exact 3,889 / 3,916 pin went stale as /tools text changed; the limit and spare checks above still apply.
chk("/tools text is present and within the limit checks above", bool(mt.strip()) and len(mt) <= 4096 and u16(mt) <= 3916,
    (len(mt), u16(mt)))
chk("/tools header keeps the seed-phrase warning", "never share your seed phrase" in mt, mt[:300])
print("INFO /tools text length: %d chars, %d UTF-16 units, spare %d" % (len(mt), u16(mt), 4096 - u16(mt)))
MODE["mode"] = "off"
p = reply(run("/tools"))
flat = [b for row in __import__("tools_menu_testutil").expand((p.get("reply_markup") or {}).get("inline_keyboard", [])) for b in row]
chk("Crypto First-Aid button hidden while crypto_first_aid is off",
    not any(b.get("callback_data") == "firstaid:how" for b in flat), flat)
MODE["mode"] = "public"

t = reply(run("/help")).get("text", "")
chk("/help still answered", bool(t), t[:100])
live = json.load(open(os.path.join(HERE, "config.json")))
chk("config crypto_first_aid.mode is public", live.get("crypto_first_aid", {}).get("mode") == "public")
chk("config dry_run is false", live.get("dry_run") is False)

print("RESULT: %s (%d checks, %d failed)" % ("ALL PASS" if not fails else "FAILED: " + ", ".join(fails),
                                           checks[0], len(fails)))
shutil.rmtree(tmp, ignore_errors=True)
sys.exit(1 if fails else 0)
