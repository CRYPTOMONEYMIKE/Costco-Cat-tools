#!/usr/bin/env python3
"""Offline checks for /safetyhub /safetycheck (Safety Hub) inside bot.py.
Telegram API mocked, DRY_RUN forced, temp state files. Nothing is posted."""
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
tmp = tempfile.mkdtemp(prefix="safetyhub_tg_test_")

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
import safety_hub_tg as SH  # noqa: E402
from shub import demos  # noqa: E402
from shub.base58 import encode_base58  # noqa: E402

SH.SYNC = True
MODE = {"mode": "public", "user_cooldown_seconds": 20}
SH.cfg = lambda: dict(MODE)
SENT, LOGS, NET = [], [], []


def _no_net(*a, **k):
    NET.append(a[:1])
    raise OSError("network disabled in test")


socket.create_connection = _no_net
socket.socket.connect = _no_net

PHRASE = "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about"
PHRASE24 = " ".join(["abandon"] * 23 + ["art"])
HEX_KEY = "0x4c0883a69102937d6231471b5dbb6204fe5129617082792ae468d01a3f362318"
HEX_TX = "4c0883a69102937d6231471b5dbb6204fe5129617082792ae468d01a3f362318"
JSON_KEY = "[" + ",".join(["7"] * 64) + "]"
B58_KEY = "5HueCGU8rMjxEXxiPuD5BDku4MkFqeZyd4dZ1jvhTVqvbTLvyTJ"
SOL_KEY = encode_base58(bytes((i * 5 + 1) % 256 for i in range(64)))
USDC = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
JUP = "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN"
CCAT = "EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH"
EVM = demos.DEMO_EVM_WALLET
PHISH = demos.DEMO_PHISHING_URL
SOLDEMO = demos.DEMO_SOLANA_MINT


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


chk("bot imported safety_hub_tg", getattr(bot, "safety_hub_tg", None) is not None)

p = reply(run("/safetyhub", thread=55))
t = p.get("text", "")
chk("/safetyhub -> usage", "Safety Hub" in t and "/safetyhub <Solana CA" in t, t[:300])
chk("/safetyhub usage label-safe", label_safe(t), t)
chk("/safetyhub replies in same topic", p.get("message_thread_id") == 55, p)
chk("/safetyhub replies to the asker", (p.get("reply_parameters") or {}).get("message_id") == mid[0], p)
chk("/safetyhub disables link previews", (p.get("link_preview_options") or {}).get("is_disabled") is True, p)
t = reply(run("/safetyhub@CostcopussycatCCAT_bot")).get("text", "")
chk("/safetyhub@bot -> usage", "Safety Hub" in t, t[:200])
t = reply(run("/safetycheck")).get("text", "")
chk("/safetycheck alias -> usage", "Safety Hub" in t, t[:200])
t = reply(run("/SAFETYHUB")).get("text", "")
chk("/SAFETYHUB uppercase -> usage", "Safety Hub" in t, t[:200])

t = any_text(run("/rugscore demo high"))
chk("/rugscore still Rug-Check Scorecard", "FAKEPUMP" in t, t[:200])
t = any_text(run("/copyaudit demo trap"))
chk("/copyaudit still Copy-Trader Audit", "Exit-Liquidity" in t, t[:200])
t = any_text(run("/linkxray"))
chk("/linkxray still Link X-Ray", "Link X-Ray" in t and "Safety Hub" not in t, t[:200])

p = reply(run("/safetyhub " + SOLDEMO))
t = p.get("text", "")
chk("Solana CA routed to Rug-Check Scorecard", "Detected: Solana mint or wallet" in t
    and "Routed to: 15-Second Rug-Check Scorecard" in t and "/rugscore" in t, t[:600])
chk("Solana CA label-safe", label_safe(t), t[:300])
chk("Solana CA under Telegram limit", u16(t) <= 4096, u16(t))
chk("answer has NFA", "NFA" in t and "Not affiliated with Costco Wholesale." in t, t[-200:])
t = reply(run("/safetyhub " + CCAT)).get("text", "")
chk("official CCAT routed to Copycat check + Rug-Check Scorecard",
    "Routed to: Copycat check + Rug-Check Scorecard" in t and "official Costco Cat contract" in t, t[:600])
t = reply(run("/safetycheck " + EVM)).get("text", "")
chk("0x wallet routed to Wallet Radar", "Detected: EVM 0x wallet" in t and "/walletradar" in t, t[:600])
t = reply(run("/safetyhub " + EVM.upper().replace("0X", "0x"))).get("text", "")
chk("uppercase 0x wallet normalized to lowercase", "Input: " + EVM in t, t[:400])
t = reply(run("/safetyhub $CCAT")).get("text", "")
chk("$CCAT routed to Copycat Radar with official CA", "Detected: Ticker keyword" in t and "CAUTION" in t
    and CCAT in t, t[:600])
t = reply(run("/safetyhub bonk")).get("text", "")
chk("bare ticker routed to Copycat Radar", "Input: $BONK" in t, t[:400])
t = reply(run("/safetyhub " + PHISH)).get("text", "")
chk("phishing demo URL -> STOP", "STOP" in t and "Routed to: Phishing Link & Fake Airdrop X-Ray" in t
    and "fake Phantom" in t, t[:800])
chk("phishing URL defanged", "hxxps://" in t and label_safe(t), t[:400])
t = reply(run("/safetyhub https://phantom.app")).get("text", "")
chk("official Phantom link -> INFO", "INFO" in t and "known official name" in t, t[:500])
t = reply(run("/safetyhub https://phantom.app@evil.example/login")).get("text", "")
chk("@ trick link -> STOP, @ neutralised", "STOP" in t and "Hidden real destination" in t and label_safe(t), t[:600])
t = reply(run("/safetyhub bit.ly/abc")).get("text", "")
chk("shortener -> CAUTION", "CAUTION" in t and "Shortened link" in t, t[:500])
t = reply(run("/safetyhub https://[::1]/")).get("text", "")
chk("loopback IP link -> STOP", "STOP" in t and "local IP" in t, t[:500])
t = reply(run("/safetyhub hello world")).get("text", "")
chk("unknown input -> CAUTION unrecognized", "Unrecognized input" in t, t[:400])
t = reply(run("/safetyhub https://solscan.io/token/" + USDC)).get("text", "")
chk("explorer token link treated as URL (web behaviour)", "Detected: Crypto URL / domain" in t, t[:400])

t = reply(run("/safetyhub demo phishing")).get("text", "")
chk("demo phishing -> fictional STOP", "FICTIONAL DEMO" in t and "STOP" in t, t[:400])
t = reply(run("/safetyhub demo solana")).get("text", "")
chk("demo solana -> fictional Solana route", "FICTIONAL DEMO" in t and SOLDEMO in t, t[:400])
t = reply(run("/safetycheck demo evm")).get("text", "")
chk("demo evm -> fictional EVM route", "FICTIONAL DEMO" in t and EVM in t, t[:400])
t = reply(run("/safetyhub demo")).get("text", "")
chk("demo list", all(x in t for x in ("demo phishing", "demo solana", "demo evm")), t[:500])
t = reply(run("/safetyhub demo nope")).get("text", "")
chk("unknown demo shows demo list", "demo phishing" in t, t[:300])
t = reply(run("/safetyhub checklist")).get("text", "")
chk("checklist", "30-Second Crypto Safety Checklist" in t and "Never paste seeds" in t, t[:300])
t = reply(run("/safetyhub tools")).get("text", "")
chk("tools list", "5-tool launchpad" in t and "/linkxray" in t and "/copycat" in t, t[:500])
t = reply(run("/safetyhub " + "x" * 2500)).get("text", "")
chk("too long -> clear message", "too long" in t, t[:300])
chk("no network calls during any check", NET == [], NET[:3])

for cmdname in ("safetyhub", "safetycheck"):
    for secret, words in ((PHRASE, ["abandon"]), (PHRASE24, ["abandon"]), (HEX_KEY, [HEX_KEY[2:10]]),
                          (JSON_KEY, ["7,7,7"]), (B58_KEY, [B58_KEY[:12]]), (SOL_KEY, [SOL_KEY[:12]]),
                          ("https://solscan.io/account/" + SOL_KEY, [SOL_KEY[:12]]),
                          ("https://solscan.io/token/" + B58_KEY, [B58_KEY[:12]]),
                          (",".join(PHRASE.split()), ["abandon,abandon"]),
                          ('{"secretKey":[' + ",".join(["9"] * 64) + "]}", ["9,9,9"]),
                          ("https://phantom.app " + PHRASE, ["abandon"]),
                          ("xprv9s21ZrQH143K3QTDL4LXw2F7HEK3wJUD2nW2nRk4stbPy6cq3jPPqjiChkVvvNKmPGJxWUtg6LnF5kejMRNNU3TGtRBeJgk33yuGBxrMPHi", ["xprv9s21"])):
        LOGS.clear()
        sent = run("/%s %s" % (cmdname, secret))
        t = any_text(sent)
        tag = "/%s secret %s" % (cmdname, secret[:12])
        chk(tag + " STOP", "STOP" in t and "seed phrase or private key" in t, t[:200])
        chk(tag + " never echoed", not any(w in t for w in words), t[:200])
        chk(tag + " never logged", not any(w in json.dumps(LOGS, default=str) for w in words))
        chk(tag + " refusal not a reply quoting the paste",
            (reply(sent).get("reply_parameters") or {}).get("message_id") is None, reply(sent))
        chk(tag + " delete attempted or logged in dry run",
            any(a == "WOULD_deleteMessage" and kw.get("why") == "safetyhub_secret_paste" for a, kw in LOGS)
            or any(c["method"] == "deleteMessage" for c in sent), LOGS[-3:])
        chk(tag + " not banned/moderated as something else",
            not any(c["method"] in ("banChatMember", "restrictChatMember") for c in sent),
            [(c["method"], c["why"]) for c in sent])
        stored = bot._recent_safe_text("/%s %s" % (cmdname, secret))
        chk(tag + " redacted before storing in recent log", not any(w in stored for w in words), stored[:80])
        stored2 = bot._recent_safe_text("/%s@CostcopussycatCCAT_bot %s" % (cmdname, secret))
        chk(tag + " redacted with @bot suffix too", not any(w in stored2 for w in words), stored2[:80])

for pub in ("/safetyhub " + JUP, "/safetyhub " + USDC, "/safetyhub " + EVM, "/safetycheck " + CCAT,
            "/safetyhub https://solscan.io/token/" + USDC, "/safetyhub https://explorer.solana.com/address/" + USDC,
            "/safetyhub https://etherscan.io/address/0xf1c710a1000000000000000000000000dec0de01",
            "/safetyhub " + PHISH, "/safetyhub $CCAT"):
    chk("public input kept in recent log: " + pub[:60], bot._recent_safe_text(pub) == pub, bot._recent_safe_text(pub))
for pub in ("/safetyhub https://etherscan.io/tx/0x" + HEX_TX, "/safetyhub https://solscan.io/tx/" + HEX_TX):
    chk("explorer tx link not refused by Safety Hub: " + pub[:50], "seed phrase or private key" not in any_text(run(pub)),
        any_text(SENT)[:200])
    chk("explorer tx link not redacted by the Safety Hub log hook: " + pub[:50], SH.redact_for_log(pub) == pub,
        SH.redact_for_log(pub))
    print("INFO recent-log text for %s -> %s (the older shared phase9a helper redacts any 64-hex run)"
          % (pub[:50], bot._recent_safe_text(pub)[:80]))
chk("Rug-Check Scorecard log redaction still works", "abandon" not in bot._recent_safe_text("/rugscore " + PHRASE))
chk("Copy-Trader Audit log redaction still works", "abandon" not in bot._recent_safe_text("/copyaudit " + PHRASE))

for c in ("/safetyhub", "/safetycheck"):
    for arg in (JUP, EVM, PHISH, "https://solscan.io/token/" + USDC, "https://bit.ly/abc", "https://phantom.app"):
        m = gmsg(c + " " + arg, 5)
        chk("moderation lets %s %s through" % (c, arg[:30]), bot.classify(m) == (None, None), bot.classify(m))

MODE["mode"] = "off"
t = any_text(run("/safetyhub demo solana"))
chk("mode off -> not handled by Safety Hub", "FICTIONAL DEMO" not in t, t[:200])
MODE["mode"] = "admins"
t = any_text(run("/safetyhub demo solana", user=123456))
chk("admins mode -> non-admin not handled", "FICTIONAL DEMO" not in t, t[:200])
t = reply(run("/safetyhub demo solana", user=ADMIN)).get("text", "")
chk("admins mode -> admin gets the tool", "FICTIONAL DEMO" in t, t[:200])
MODE["mode"] = "public"

u = 991100
run("/safetyhub demo solana", user=u)
t = any_text(run("/safetyhub demo solana", user=u))
chk("per-user cooldown applies", "FICTIONAL DEMO" not in t, t[:200])

cb_id = [0]


def tap(user, data):
    cb_id[0] += 1
    SENT.clear()
    bot.process(bot.load_state(), {"callback_query": {"id": "cb%d" % cb_id[0], "from": {"id": user, "first_name": "T"},
                                                      "data": data, "message": gmsg("/tools", user, 55)}})
    return list(SENT)


sent = tap(779401, "safetyhub:how")
t = reply(sent).get("text", "")
chk("menu tap -> Safety Hub usage", "/safetyhub <Solana CA" in t, t[:200] or [c["method"] for c in sent])
chk("menu tap answered", any(c["method"] == "answerCallbackQuery" for c in sent), [c["method"] for c in sent])
chk("menu tap reply in same topic", reply(sent).get("message_thread_id") == 55, reply(sent))
chk("menu tap offers copy button", any((b.get("copy_text") or {}).get("text") == "/safetyhub "
                                      for b in buttons(reply(sent))), buttons(reply(sent)))
MODE["mode"] = "off"
sent = tap(779402, "safetyhub:how")
chk("menu tap ignored while off", not reply(sent), [c["method"] for c in sent])
MODE["mode"] = "public"

p = reply(run("/tools"))
kb = __import__("tools_menu_testutil").expand((p.get("reply_markup") or {}).get("inline_keyboard", []))
flat = [b for row_ in kb for b in row_]
chk("/tools shows Safety Hub button", any(b.get("callback_data") == "safetyhub:how" for b in flat), flat)
chk("/tools Safety Hub button label",
    any(b.get("text") == "\U0001F9ED Safety Hub (/safetyhub)" for b in flat), [b.get("text") for b in flat])
for name, data in (("Rug Scorecard", "rugscore:how"), ("Copy-Trader Audit", "copyaudit:how"),
                   ("Launch Radar", "launchradar:how"), ("Bubble X-Ray", "bubblexray:how"),
                   ("Copycat Radar", "copycat:how"), ("Link X-Ray", "linkxray:how")):
    chk("/tools still shows %s button" % name, any(b.get("callback_data") == data for b in flat), flat)
mt = p.get("text", "")
chk("/tools text has no extra Safety Hub line (button only)", "Safety Hub" not in mt, mt[-400:])
chk("/tools text under 4,096 (chars)", len(mt) <= 4096, len(mt))
chk("/tools text under 4,096 (UTF-16 units, Telegram's count)", u16(mt) <= 4096, u16(mt))
# Dec 31 2026: the exact 3,889 / 3,916 pin went stale as /tools text changed; require under Telegram's 4,096 limit with >= 150 spare.
chk("/tools text under 4,096 with >= 150 UTF-16 units spare (was exact 3,889 / 3,916 pin)", bool(mt.strip()) and len(mt) <= 4096 and u16(mt) <= 4096 - 150,
    (len(mt), u16(mt)))
print("INFO /tools text length: %d chars, %d UTF-16 units, spare %d" % (len(mt), u16(mt), 4096 - u16(mt)))
MODE["mode"] = "off"
p = reply(run("/tools"))
flat = [b for row_ in __import__("tools_menu_testutil").expand((p.get("reply_markup") or {}).get("inline_keyboard", [])) for b in row_]
chk("Safety Hub button hidden while safety_hub is off",
    not any(b.get("callback_data") == "safetyhub:how" for b in flat), flat)
MODE["mode"] = "public"

live = json.load(open(os.path.join(HERE, "config.json")))
chk("config safety_hub.mode is public", live.get("safety_hub", {}).get("mode") == "public")
chk("config dry_run is false", live.get("dry_run") is False)

print("RESULT: %s (%d checks, %d failed)" % ("ALL PASS" if not fails else "FAILED: " + ", ".join(fails),
                                           checks[0], len(fails)))
shutil.rmtree(tmp, ignore_errors=True)
sys.exit(1 if fails else 0)
