#!/usr/bin/env python3
"""Offline checks for /linkxray /checklink (Link X-Ray) inside bot.py.
Telegram API and live DNS/RDAP/HEAD mocked, DRY_RUN forced, temp state files. Nothing is posted."""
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
tmp = tempfile.mkdtemp(prefix="linkxray_tg_test_")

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
import link_xray_tg as LX  # noqa: E402

LX.SYNC = True
MODE = {"mode": "public", "user_cooldown_seconds": 20, "live": True}
LX.cfg = lambda: dict(MODE)
SENT, LOGS, CALLS = [], [], []

PHRASE = "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about"
HEX_KEY = "0x4c0883a69102937d6231471b5dbb6204fe5129617082792ae468d01a3f362318"
JSON_KEY = "[" + ",".join(["7"] * 64) + "]"


def fake_backend(href):
    CALLS.append(href)
    return {
        "attempted": True,
        "ok": True,
        "dns": {"resolved": True, "addresses": ["1.1.1.1"]},
        "rdap": {"available": True, "ageDays": 800},
        "redirects": {"hops": [{"url": href, "status": 200}]},
    }


LX.BACKEND_RUNNER = fake_backend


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


def no_clickable(t):
    return "https://" not in t and "http://" not in t and not re.search(r"@[A-Za-z0-9_]", t)


chk("bot imported link_xray_tg", getattr(bot, "link_xray_tg", None) is not None)

p = reply(run("/linkxray", thread=55))
t = p.get("text", "")
chk("/linkxray -> usage", "Link X-Ray" in t and "/linkxray <link>" in t, t[:300])
chk("/linkxray usage has no clickable link", no_clickable(t), t)
chk("/linkxray replies in same topic", p.get("message_thread_id") == 55, p)
chk("/linkxray replies to the asker", (p.get("reply_parameters") or {}).get("message_id") == mid[0], p)
chk("/linkxray disables link previews", (p.get("link_preview_options") or {}).get("is_disabled") is True, p)
t = reply(run("/linkxray@CostcopussycatCCAT_bot")).get("text", "")
chk("/linkxray@bot -> usage", "Link X-Ray" in t, t[:200])
t = reply(run("/checklink")).get("text", "")
chk("/checklink alias -> usage", "Link X-Ray" in t, t[:200])

t = reply(run("/link")).get("text", "")
chk("/link still answered by the older Link Check", "Link X-Ray" not in t, t[:200])
t = reply(run("/xray")).get("text", "")
chk("/xray still the web-tool shortcut", "Grade" not in t, t[:200])

CALLS.clear()
p = reply(run("/linkxray https://jup.ag"))
t = p.get("text", "")
chk("clean official link -> Grade A", "Grade A" in t and "official Jupiter" in t, t[:400])
chk("clean reply defanged", "hxxps://jup[.]ag" in t and no_clickable(t), t[:300])
chk("clean reply disables previews", (p.get("link_preview_options") or {}).get("is_disabled") is True, p)
chk("live backend called for a normal link", len(CALLS) == 1, CALLS)

t = reply(run("/linkxray hxxps://jup[.]ag")).get("text", "")
chk("defanged input accepted", "Grade A" in t, t[:300])

t = reply(run("/checklink https://ph\u00e4ntom-claim-airdrop.xyz/connect-wallet")).get("text", "")
chk("typosquat homoglyph -> Grade F", "Grade F" in t and "Lookalike" in t, t[:500])
chk("typosquat reply defanged", no_clickable(t) and "[.]" in t, t[:300])

t = reply(run("/linkxray https://claim.jupiter-bonus-drop.top/verify-wallet")).get("text", "")
chk("fake airdrop -> Grade F", "Grade F" in t and "bait" in t.lower(), t[:500])

t = reply(run("/linkxray https://bit.ly/not-a-real-drop")).get("text", "")
chk("shortener flagged", "URL shortener" in t, t[:400])

t = reply(run("/linkxray https://jup.ag@evil-claim.xyz/verify")).get("text", "")
chk("@ trick flagged", "@ trick" in t, t[:400])
chk("@ trick reply defanged", no_clickable(t), t[:300])

t = reply(run("/linkxray http://127.0.0.1/admin")).get("text", "")
chk("loopback IP flagged", "IP address" in t or "blocked" in t.lower(), t[:400])

for demo, needle in (("clean", "Grade A"), ("typosquat", "Grade F"), ("fake-airdrop", "Grade F"),
                     ("shortener", "URL shortener")):
    CALLS.clear()
    t = reply(run("/linkxray demo " + demo)).get("text", "")
    chk("demo %s" % demo, needle in t and "(demo)" in t, t[:300])
    chk("demo %s skips live network" % demo, CALLS == [], CALLS)
    chk("demo %s defanged" % demo, no_clickable(t), t[:200])

t = reply(run("/linkxray demo")).get("text", "")
chk("demo list", "demo clean" in t and "shortener" in t, t[:300])

for cmdname in ("linkxray", "checklink"):
    for secret, words in ((PHRASE, ["abandon"]), (HEX_KEY, [HEX_KEY[2:10]]), (JSON_KEY, ["7,7,7"])):
        CALLS.clear()
        LOGS.clear()
        sent = run("/%s %s" % (cmdname, secret))
        t = any_text(sent)
        tag = "/%s secret" % cmdname
        chk(tag + " STOP", "STOP" in t, t[:200])
        chk(tag + " never echoed", not any(w in t for w in words), t[:200])
        chk(tag + " never logged", not any(w in json.dumps(LOGS, default=str) for w in words))
        chk(tag + " no network call", CALLS == [], CALLS)
        chk(tag + " refusal not a reply quoting the paste",
            (reply(sent).get("reply_parameters") or {}).get("message_id") is None, reply(sent))
        chk(tag + " delete attempted or logged in dry run",
            any(a == "WOULD_deleteMessage" and kw.get("why") == "linkxray_secret_paste" for a, kw in LOGS)
            or any(c["method"] == "deleteMessage" for c in sent), LOGS[-3:])
        stored = bot._recent_safe_text("/%s %s" % (cmdname, secret))
        chk(tag + " redacted before storing in recent log", not any(w in stored for w in words), stored[:80])
        stored2 = bot._recent_safe_text("/%s@CostcopussycatCCAT_bot %s" % (cmdname, secret))
        chk(tag + " redacted with @bot suffix too", not any(w in stored2 for w in words), stored2[:80])

chk("normal link kept in recent log",
    "jup.ag" in bot._recent_safe_text("/linkxray https://jup.ag"),
    bot._recent_safe_text("/linkxray https://jup.ag"))
chk("Portfolio Scan log redaction still works", "abandon" not in bot._recent_safe_text("/portscan " + PHRASE))

for c in ("/linkxray", "/checklink"):
    m = gmsg(c + " https://claim.jupiter-bonus-drop.top/verify-wallet", 5)
    chk("moderation lets %s <suspicious link> through" % c, bot.classify(m) == (None, None), bot.classify(m))
m = gmsg("/linkxray https://example.xyz/claim-airdrop-drainer", 5)
chk("moderation lets drainer-word link through /linkxray", bot.classify(m) == (None, None), bot.classify(m))

MODE["mode"] = "off"
t = any_text(run("/linkxray demo clean"))
chk("mode off -> not handled by Link X-Ray", "Grade A" not in t, t[:200])
MODE["mode"] = "admins"
t = any_text(run("/linkxray demo clean", user=123456))
chk("admins mode -> non-admin not handled", "Grade A" not in t, t[:200])
t = reply(run("/linkxray demo clean", user=ADMIN)).get("text", "")
chk("admins mode -> admin gets the tool", "Grade A" in t, t[:200])
MODE["mode"] = "public"

cb_id = [0]


def tap(user, data):
    cb_id[0] += 1
    SENT.clear()
    bot.process(bot.load_state(), {"callback_query": {"id": "cb%d" % cb_id[0], "from": {"id": user, "first_name": "T"},
                                                      "data": data, "message": gmsg("/tools", user, 55)}})
    return list(SENT)


sent = tap(779401, "linkxray:how")
t = reply(sent).get("text", "")
chk("menu tap -> Link X-Ray usage", "/linkxray <link>" in t, t[:200] or [c["method"] for c in sent])
chk("menu tap answered", any(c["method"] == "answerCallbackQuery" for c in sent), [c["method"] for c in sent])
chk("menu tap reply in same topic", reply(sent).get("message_thread_id") == 55, reply(sent))
chk("menu tap offers copy button", any((b.get("copy_text") or {}).get("text") == "/linkxray "
                                      for b in buttons(reply(sent))), buttons(reply(sent)))
MODE["mode"] = "off"
sent = tap(779402, "linkxray:how")
chk("menu tap ignored while off", not reply(sent), [c["method"] for c in sent])
MODE["mode"] = "public"

p = reply(run("/tools"))
kb = __import__("tools_menu_testutil").expand((p.get("reply_markup") or {}).get("inline_keyboard", []))
flat = [b for row_ in kb for b in row_]
chk("/tools shows Link X-Ray button", any(b.get("callback_data") == "linkxray:how" for b in flat), flat)
chk("/tools Link X-Ray button label",
    any(b.get("text") == "\U0001F517 Link X-Ray (/linkxray)" for b in flat), [b.get("text") for b in flat])
for name, data in (("Portfolio Rug Scan", "portscan:how"), ("Rent Reclaim", "rentreclaim:how"),
                   ("Crypto First-Aid", "firstaid:how"), ("Sign Decoder", "signdecoder:how")):
    chk("/tools still shows %s button" % name, any(b.get("callback_data") == data for b in flat), flat)
mt = p.get("text", "")
chk("/tools text has no extra Link X-Ray line (button only)", "Link X-Ray (/linkxray)" not in mt, mt[-400:])
chk("/tools text under 4,096 (chars)", len(mt) <= 4096, len(mt))
chk("/tools text under 4,096 (UTF-16 units, Telegram's count)", u16(mt) <= 4096, u16(mt))
chk("/tools text cleanly under limit (>= 150 UTF-16 units spare, <= 3,916)", u16(mt) <= 3916, u16(mt))
# Dec 31 2026: the exact 3,889 / 3,916 pin went stale as /tools text changed; require under Telegram's 4,096 limit with >= 150 spare.
chk("/tools text under 4,096 with >= 150 UTF-16 units spare (was exact 3,889 / 3,916 pin)", bool(mt.strip()) and len(mt) <= 4096 and u16(mt) <= 4096 - 150,
    (len(mt), u16(mt)))
print("INFO /tools text length: %d chars, %d UTF-16 units, spare %d" % (len(mt), u16(mt), 4096 - u16(mt)))
MODE["mode"] = "off"
p = reply(run("/tools"))
flat = [b for row_ in __import__("tools_menu_testutil").expand((p.get("reply_markup") or {}).get("inline_keyboard", [])) for b in row_]
chk("Link X-Ray button hidden while link_xray is off",
    not any(b.get("callback_data") == "linkxray:how" for b in flat), flat)
MODE["mode"] = "public"

live = json.load(open(os.path.join(HERE, "config.json")))
chk("config link_xray.mode is public", live.get("link_xray", {}).get("mode") == "public")
chk("config dry_run is false", live.get("dry_run") is False)

print("RESULT: %s (%d checks, %d failed)" % ("ALL PASS" if not fails else "FAILED: " + ", ".join(fails),
                                           checks[0], len(fails)))
shutil.rmtree(tmp, ignore_errors=True)
sys.exit(1 if fails else 0)
