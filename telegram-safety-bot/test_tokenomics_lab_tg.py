#!/usr/bin/env python3
"""Offline checks for /tokenomics /fdvlab (Tokenomics Lab) inside bot.py.
Telegram API mocked, DRY_RUN forced, temp state files. Nothing is posted. Run from the telegram dir under test."""
import json
import os
import re
import shutil
import socket
import sys
import tempfile
import time

os.environ["DRY_RUN"] = "1"
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.environ.get("TOKENOMICS_LAB_DIR") or "/workspace/tools/tokenomics-lab")
tmp = tempfile.mkdtemp(prefix="tokenomics_tg_test_")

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
import tokenomics_lab_tg as TL  # noqa: E402
from tlab import math as M, presets as P, summary as S  # noqa: E402
from tlab.base58 import encode_base58  # noqa: E402

TL.SYNC = True
MODE = {"mode": "public", "user_cooldown_seconds": 20}
TL.cfg = lambda: dict(MODE)
SENT, LOGS, NET = [], [], []


def _no_net(*a, **k):
    NET.append(a[:1])
    raise OSError("network disabled in test")


socket.create_connection = _no_net
socket.socket.connect = _no_net

PHRASE = "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about"
PHRASE24 = " ".join(["abandon"] * 23 + ["art"])
HEX_KEY = "0x4c0883a69102937d6231471b5dbb6204fe5129617082792ae468d01a3f362318"
JSON_KEY = "[" + ",".join(["7"] * 64) + "]"
B58_KEY = "5HueCGU8rMjxEXxiPuD5BDku4MkFqeZyd4dZ1jvhTVqvbTLvyTJ"
SOL_KEY = encode_base58(bytes((i * 5 + 1) % 256 for i in range(64)))
USDC = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
REAL = "9WzDXwBbmkg8ZTbNMqUxvQRAyrZzDsGYdLVL9zYtAWWM"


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
uid = [887000]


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
    return [b for row_ in __import__("tools_menu_testutil").expand((p.get("reply_markup") or {}).get("inline_keyboard", [])) for b in row_]


def u16(s):
    return len(s.encode("utf-16-le")) // 2


def label_safe(t):
    return "https://" not in t and "http://" not in t and not re.search(r"@[A-Za-z0-9_]", t)


chk("bot imported tokenomics_lab_tg", getattr(bot, "tokenomics_lab_tg", None) is not None)

p = reply(run("/tokenomics", thread=55))
t = p.get("text", "")
chk("/tokenomics -> usage", "Tokenomics Lab" in t and "/tokenomics demo" in t, t[:300])
chk("/tokenomics usage label-safe", label_safe(t), t)
chk("/tokenomics replies in same topic", p.get("message_thread_id") == 55, p)
chk("/tokenomics replies to the asker", (p.get("reply_parameters") or {}).get("message_id") == mid[0], p)
chk("/tokenomics disables link previews", (p.get("link_preview_options") or {}).get("is_disabled") is True, p)
chk("/tokenomics@bot -> usage", "Tokenomics Lab" in reply(run("/tokenomics@CostcopussycatCCAT_bot")).get("text", ""))
chk("/fdvlab alias -> usage", "Tokenomics Lab" in reply(run("/fdvlab")).get("text", ""))
chk("/TOKENOMICS uppercase -> usage", "Tokenomics Lab" in reply(run("/TOKENOMICS")).get("text", ""))

t = any_text(run("/poisonradar demo clean"))
chk("/poisonradar still Poison Radar", "Poison Radar" in t, t[:200])
t = any_text(run("/safetyhub demo solana"))
chk("/safetyhub still Safety Hub", "Safety Hub" in t, t[:200])

for short, pid in (("healthy", "healthy-fair-launch"), ("lowfloat", "low-float-unlock"), ("thin", "thin-lp-microcap"),
                   ("insider", "bundled-insider"), ("custom", "custom")):
    preset = P.get_preset(pid)
    a = M.analyze(preset["inputs"])
    want = S.kid_summary(a, preset["name"])
    for cmdname in ("tokenomics", "fdvlab"):
        t = reply(run("/%s demo %s" % (cmdname, short))).get("text", "")
        chk("/%s demo %s -> web verdict" % (cmdname, short),
            preset["name"] in t and want["headline"] in t and ("score %s/100" % a["riskScore"]) in t
            and want["body"] in t, t[:400])
        chk("/%s demo %s label-safe + under limit" % (cmdname, short), label_safe(t) and u16(t) <= 4096, u16(t))
t = reply(run("/tokenomics demo")).get("text", "")
chk("demo list shows all 5", all(x in t for x in ("demo healthy", "demo lowfloat", "demo thin", "demo insider",
                                                  "demo custom")), t)
t = reply(run("/tokenomics demo nope")).get("text", "")
chk("unknown demo -> clear message", "Unknown demo" in t, t[:300])
t = reply(run("/tokenomics lowfloat")).get("text", "")
chk("preset name without demo works", "Low-Float / High-FDV VC Unlock Trap" in t, t[:300])

custom = "circ=800M total=1B price=0.002 lp=400K top10=18 unlock=1 cliff=0 sell=500"
a = M.analyze(P.get_preset("healthy-fair-launch")["inputs"])
t = reply(run("/tokenomics " + custom)).get("text", "")
chk("named fields equal the healthy preset numbers",
    "Custom Token" in t and S.kid_summary(a, "Custom Token")["body"] in t and "Market cap: $1,600,000.00" in t, t[:600])
t = reply(run("/tokenomics 800,000,000 1,000,000,000 0.002 400,000 18 1 0 500")).get("text", "")
chk("8 positional numbers with thousands separators", "Market cap: $1,600,000.00" in t and "FDV: $2,000,000.00" in t,
    t[:600])
t = reply(run("/fdvlab lowfloat sell=10000")).get("text", "")
chk("preset + override", "started from Low-Float" in t and "Your sell $10,000.00" in t, t[:400])
t = reply(run("/tokenomics circ=800M mcap=1600000")).get("text", "")
chk("mcap sets price", "Price: $0.002" in t and "price was set from market cap" in t, t[:800])
t = reply(run("/tokenomics circ=1B total=500M price=0.01 lp=1M")).get("text", "")
chk("circulating above total -> capped note", "capped it at total supply" in t and "Circulating / total: 500.00M / 500.00M" in t,
    t[:900])
t = reply(run("/tokenomics 1 2 3")).get("text", "")
chk("wrong count of plain numbers -> explains 8", "exactly 8" in t, t[:300])
t = reply(run("/tokenomics foo=1")).get("text", "")
chk("unknown field -> lists fields", "Unknown field" in t, t[:300])
t = reply(run("/tokenomics thin top10=abc")).get("text", "")
chk("bad number -> clear message", "not a number" in t, t[:300])
for arg in (USDC, "$WIF", "https://solscan.io/token/" + USDC):
    t = reply(run("/tokenomics " + arg)).get("text", "")
    chk("address/ticker/link -> explains offline simulator: " + arg[:30], "offline simulator" in t and "STOP" not in t,
        t[:300])
    chk("public input kept in recent log: " + arg[:40], bot._recent_safe_text("/tokenomics " + arg) == "/tokenomics " + arg,
        bot._recent_safe_text("/tokenomics " + arg))

for cmdname in ("tokenomics", "fdvlab"):
    for secret, words in ((PHRASE, ["abandon"]), (PHRASE24, ["abandon"]), (HEX_KEY, [HEX_KEY[2:10]]),
                          (JSON_KEY, ["7,7,7"]), (B58_KEY, [B58_KEY[:12]]), (SOL_KEY, [SOL_KEY[:12]]),
                          ("https://solscan.io/account/" + SOL_KEY, [SOL_KEY[:12]]),
                          ("https://solscan.io/account/" + B58_KEY, [B58_KEY[:12]]),
                          ("https://explorer.solana.com/address/" + SOL_KEY, [SOL_KEY[:12]]),
                          ("sell=500 " + SOL_KEY, [SOL_KEY[:12]]),
                          (",".join(PHRASE.split()), ["abandon,abandon"]),
                          ('{"secretKey":[' + ",".join(["9"] * 64) + "]}", ["9,9,9"]),
                          ("xprv9s21ZrQH143K3QTDL4LXw2F7HEK3wJUD2nW2nRk4stbPy6cq3jPPqjiChkVvvNKmPGJxWUtg6LnF5kejMRNNU3TGtRBeJgk33yuGBxrMPHi", ["xprv9s21"])):
        LOGS.clear()
        sent = run("/%s %s" % (cmdname, secret))
        t = any_text(sent)
        tag = "/%s secret %s" % (cmdname, secret[:14])
        chk(tag + " STOP", "STOP" in t and "seed phrase or private key" in t, t[:200])
        chk(tag + " never echoed", not any(w in t for w in words), t[:200])
        chk(tag + " never logged", not any(w in json.dumps(LOGS, default=str) for w in words))
        chk(tag + " refusal not a reply quoting the paste",
            (reply(sent).get("reply_parameters") or {}).get("message_id") is None, reply(sent))
        chk(tag + " delete attempted or logged in dry run",
            any(a == "WOULD_deleteMessage" and kw.get("why") == "tokenomics_secret_paste" for a, kw in LOGS)
            or any(c["method"] == "deleteMessage" for c in sent), LOGS[-3:])
        chk(tag + " not banned/moderated as something else",
            not any(c["method"] in ("banChatMember", "restrictChatMember") for c in sent),
            [(c["method"], c["why"]) for c in sent])
        stored = bot._recent_safe_text("/%s %s" % (cmdname, secret))
        chk(tag + " redacted before storing in recent log", not any(w in stored for w in words), stored[:80])
        stored2 = bot._recent_safe_text("/%s@CostcopussycatCCAT_bot %s" % (cmdname, secret))
        chk(tag + " redacted with @bot suffix too", not any(w in stored2 for w in words), stored2[:80])

for pub in ("/tokenomics " + custom, "/fdvlab demo thin", "/tokenomics " + USDC, "/tokenomics " + REAL,
            "/tokenomics https://solscan.io/token/" + USDC, "/tokenomics 800000000 1000000000 0.002 400000 18 1 0 500"):
    chk("public input kept in recent log: " + pub[:70], bot._recent_safe_text(pub) == pub, bot._recent_safe_text(pub))
    chk("public input not refused: " + pub[:70], "STOP" not in any_text(run(pub)), any_text(SENT)[:200])
chk("Poison Radar log redaction still works", "abandon" not in bot._recent_safe_text("/poisonradar " + PHRASE))
chk("Safety Hub log redaction still works", "abandon" not in bot._recent_safe_text("/safetyhub " + PHRASE))

for c in ("/tokenomics", "/fdvlab"):
    for arg in (USDC, "https://solscan.io/token/" + USDC, custom):
        m = gmsg(c + " " + arg, 5)
        chk("moderation lets %s %s through" % (c, arg[:30]), bot.classify(m) == (None, None), bot.classify(m))

MODE["mode"] = "off"
t = any_text(run("/tokenomics demo thin"))
chk("mode off -> not handled by Tokenomics Lab", "Thin-LP" not in t, t[:200])
MODE["mode"] = "admins"
t = any_text(run("/tokenomics demo thin", user=123456))
chk("admins mode -> non-admin not handled", "Thin-LP" not in t, t[:200])
t = reply(run("/tokenomics demo thin", user=ADMIN)).get("text", "")
chk("admins mode -> admin gets the tool", "Thin-LP" in t, t[:200])
MODE["mode"] = "public"

u = 991100
run("/tokenomics demo thin", user=u)
t = any_text(run("/tokenomics demo thin", user=u))
chk("per-user cooldown applies", "Thin-LP" not in t, t[:200])

cb_id = [0]


def tap(user, data):
    cb_id[0] += 1
    SENT.clear()
    bot.process(bot.load_state(), {"callback_query": {"id": "cb%d" % cb_id[0], "from": {"id": user, "first_name": "T"},
                                                      "data": data, "message": gmsg("/tools", user, 55)}})
    return list(SENT)


sent = tap(779401, "tokenomics:how")
t = reply(sent).get("text", "")
chk("menu tap -> Tokenomics Lab usage", "/tokenomics demo" in t, t[:200] or [c["method"] for c in sent])
chk("menu tap answered", any(c["method"] == "answerCallbackQuery" for c in sent), [c["method"] for c in sent])
chk("menu tap reply in same topic", reply(sent).get("message_thread_id") == 55, reply(sent))
chk("menu tap offers copy button", any((b.get("copy_text") or {}).get("text") == "/tokenomics "
                                      for b in buttons(reply(sent))), buttons(reply(sent)))
MODE["mode"] = "off"
sent = tap(779402, "tokenomics:how")
chk("menu tap ignored while off", not reply(sent), [c["method"] for c in sent])
MODE["mode"] = "public"

p = reply(run("/tools"))
kb = __import__("tools_menu_testutil").expand((p.get("reply_markup") or {}).get("inline_keyboard", []))
flat = [b for row_ in kb for b in row_]
chk("/tools shows Tokenomics Lab button", any(b.get("callback_data") == "tokenomics:how" for b in flat), flat)
chk("/tools Tokenomics Lab button label",
    any(b.get("text") == "\U0001F9EA Tokenomics Lab (/tokenomics)" for b in flat), [b.get("text") for b in flat])
for name, data in (("Poison Radar", "poisonradar:how"), ("Safety Hub", "safetyhub:how"),
                   ("Rug Scorecard", "rugscore:how"), ("Copy-Trader Audit", "copyaudit:how")):
    chk("/tools still shows %s button" % name, any(b.get("callback_data") == data for b in flat), flat)
mt = p.get("text", "")
chk("/tools text has no extra Tokenomics Lab line (button only)", "Tokenomics" not in mt, mt[-400:])
chk("/tools text under 4,096 (chars)", len(mt) <= 4096, len(mt))
chk("/tools text under 4,096 (UTF-16 units, Telegram's count)", u16(mt) <= 4096, u16(mt))
# Dec 31 2026: the exact 3,889 / 3,916 pin went stale as /tools text changed; require under Telegram's 4,096 limit with >= 150 spare.
chk("/tools text under 4,096 with >= 150 UTF-16 units spare (was exact 3,889 / 3,916 pin)", bool(mt.strip()) and len(mt) <= 4096 and u16(mt) <= 4096 - 150,
    (len(mt), u16(mt)))
print("INFO /tools text length: %d chars, %d UTF-16 units, spare %d" % (len(mt), u16(mt), 4096 - u16(mt)))
MODE["mode"] = "off"
p = reply(run("/tools"))
flat = [b for row_ in __import__("tools_menu_testutil").expand((p.get("reply_markup") or {}).get("inline_keyboard", [])) for b in row_]
chk("Tokenomics Lab button hidden while tokenomics_lab is off",
    not any(b.get("callback_data") == "tokenomics:how" for b in flat), flat)
MODE["mode"] = "public"

live = json.load(open(os.path.join(HERE, "config.json")))
chk("config tokenomics_lab.mode is public", live.get("tokenomics_lab", {}).get("mode") == "public")
chk("config dry_run is false", live.get("dry_run") is False)
chk("no unexpected network calls", NET == [], NET[:3])

print("RESULT: %s (%d checks, %d failed)" % ("ALL PASS" if not fails else "FAILED: " + ", ".join(fails),
                                           checks[0], len(fails)))
shutil.rmtree(tmp, ignore_errors=True)
sys.exit(1 if fails else 0)
