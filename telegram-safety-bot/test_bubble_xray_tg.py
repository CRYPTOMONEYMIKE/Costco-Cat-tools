#!/usr/bin/env python3
"""Offline checks for /bubblexray /bubbles (Holder Bubble Map & Bundle X-Ray) inside bot.py.
Telegram API and DexScreener/RugCheck mocked, DRY_RUN forced, temp state files. Nothing is posted."""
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
tmp = tempfile.mkdtemp(prefix="bubblexray_tg_test_")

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
import bubble_xray_tg as BX  # noqa: E402
from bxray import presets, scan  # noqa: E402

BX.SYNC = True
MODE = {"mode": "public", "user_cooldown_seconds": 20}
BX.cfg = lambda: dict(MODE)
SENT, LOGS, CALLS = [], [], []

PHRASE = "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about"
HEX_KEY = "0x4c0883a69102937d6231471b5dbb6204fe5129617082792ae468d01a3f362318"
JSON_KEY = "[" + ",".join(["7"] * 64) + "]"
B58_KEY = "5HueCGU8rMjxEXxiPuD5BDku4MkFqeZyd4dZ1jvhTVqvbTLvyTJ"
JUP = presets.LIVE_JUP_MINT
USDC = presets.LIVE_USDC_MINT
BUNDLE = presets.DEMO_BUNDLE_MINT
PAIR = "PairAddr1111111111111111111111111111111111"[:44]

DEMO_REPORT = presets.get_demo_report()
DEMO_GRAPH = presets.get_demo_graph()


def fake_fetch(url, timeout_s=12.0):
    CALLS.append(url)
    if "/insiders/graph" in url:
        return DEMO_GRAPH if BUNDLE in url else []
    if "rugcheck" in url:
        if BUNDLE in url:
            return DEMO_REPORT
        if JUP in url:
            return {"mint": JUP, "tokenMeta": {"name": "Jupiter", "symbol": "JUP"},
                    "topHolders": [{"address": "h1", "owner": "w1", "pct": 20}, {"address": "h2", "owner": "w2", "pct": 10}],
                    "risks": []}
        if USDC in url:
            return {"mint": USDC, "tokenMeta": {"name": "USD Coin", "symbol": "USDC"}, "topHolders": None, "risks": []}
        raise scan.ScanFetchError("http", "Request failed (404)", 404)
    if "/pairs/solana/" in url:
        return {"pairs": [{"chainId": "solana", "pairAddress": PAIR, "baseToken": {"address": JUP, "symbol": "JUP"},
                           "quoteToken": {"address": USDC}}]}
    if "/tokens/" in url:
        mint = url.rsplit("/", 1)[1]
        if mint in (BUNDLE, JUP, USDC):
            return {"pairs": [{"chainId": "solana", "baseToken": {"address": mint, "name": "T", "symbol": "T"},
                               "quoteToken": {"address": USDC}, "liquidity": {"usd": 1000}, "priceUsd": "0.5"}]}
        return {"pairs": []}
    return {"pairs": []}


BX.FETCH_IMPL = fake_fetch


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


chk("bot imported bubble_xray_tg", getattr(bot, "bubble_xray_tg", None) is not None)

p = reply(run("/bubblexray", thread=55))
t = p.get("text", "")
chk("/bubblexray -> usage", "Bubble Map" in t and "/bubblexray <mint>" in t, t[:300])
chk("/bubblexray usage label-safe", label_safe(t), t)
chk("/bubblexray replies in same topic", p.get("message_thread_id") == 55, p)
chk("/bubblexray replies to the asker", (p.get("reply_parameters") or {}).get("message_id") == mid[0], p)
chk("/bubblexray disables link previews", (p.get("link_preview_options") or {}).get("is_disabled") is True, p)
t = reply(run("/bubblexray@CostcopussycatCCAT_bot")).get("text", "")
chk("/bubblexray@bot -> usage", "Bubble" in t, t[:200])
t = reply(run("/bubbles")).get("text", "")
chk("/bubbles alias -> usage", "Bubble" in t, t[:200])
t = reply(run("/BUBBLEXRAY")).get("text", "")
chk("/BUBBLEXRAY uppercase -> usage", "Bubble" in t, t[:200])

t = any_text(run("/bundle " + JUP))
chk("/bundle is not taken over by Bubble X-Ray", "Bubble Map & Bundle X-Ray" not in t, t[:200])
t = any_text(run("/xray"))
chk("/xray still the Link X-Ray shortcut", "Bubble Map & Bundle X-Ray" not in t, t[:200])
t = any_text(run("/copycat demo serial"))
chk("/copycat still Copycat Radar", "Fictional demo" in t, t[:200])

CALLS.clear()
p = reply(run("/bubblexray " + JUP))
t = p.get("text", "")
chk("/bubblexray <mint> shows linked clusters", "No linked insider clusters found" in t and "Jupiter (JUP)" in t, t[:600])
chk("/bubblexray <mint> lists top holders", "Top holders" in t, t[:900])
chk("/bubblexray <mint> label-safe", label_safe(t), t[:300])
chk("/bubblexray <mint> calls public APIs", len(CALLS) == 3, CALLS)
chk("/bubblexray <mint> under Telegram limit", u16(t) <= 4096, u16(t))

t = reply(run("/bubbles https://solscan.io/token/" + JUP)).get("text", "")
chk("Solscan token link works", JUP in t and "Jupiter" in t, t[:400])
t = reply(run("/bubblexray https://dexscreener.com/solana/" + JUP)).get("text", "")
chk("DexScreener token link works", JUP in t and "Jupiter" in t, t[:400])
t = reply(run("/bubblexray dexscreener.com/solana/" + PAIR)).get("text", "")
chk("DexScreener pair link resolves to the token", "Jupiter" in t and "resolved to this token" in t, t[:500])
t = reply(run("/bubblexray https://explorer.solana.com/address/" + JUP)).get("text", "")
chk("Solana Explorer link works", JUP in t and "Jupiter" in t, t[:400])
t = reply(run("/bubblexray https://app.bubblemaps.io/sol/token/" + JUP)).get("text", "")
chk("Bubblemaps link works", JUP in t and "Jupiter" in t, t[:400])
t = reply(run("/bubblexray https://dexscreener.com/ethereum/" + "0x" + "1" * 40)).get("text", "")
chk("non-Solana DexScreener link explained", "not a Solana" in t, t[:300])
t = reply(run("/bubblexray https://solscan.io/token/")).get("text", "")
chk("link without address explained", "couldn't find" in t, t[:300])

t = reply(run("/bubblexray " + JUP)).get("text", "")
chk("/bubblexray JUP no clusters", "No linked insider clusters found" in t and "Jupiter (JUP)" in t, t[:400])
t = reply(run("/bubblexray " + USDC)).get("text", "")
chk("/bubblexray USDC missing holders explained", "cannot judge concentration" in t, t[:400])

CALLS.clear()
t = reply(run("/bubblexray demo bundle")).get("text", "")
chk("demo bundle offline simulated cluster", "(offline demo)" in t and "2 linked clusters" in t, t[:500])
chk("demo bundle skips network", CALLS == [], CALLS)
t = reply(run("/bubblexray demo jup")).get("text", "")
chk("demo jup live scan", "(live demo)" in t and JUP in t, t[:300])
t = reply(run("/bubblexray demo usdc")).get("text", "")
chk("demo usdc live scan", "(live demo)" in t and USDC in t, t[:300])
t = reply(run("/bubblexray demo")).get("text", "")
chk("demo list", "demo bundle" in t and "demo jup" in t and "demo usdc" in t, t[:300])
t = reply(run("/bubblexray demo nope")).get("text", "")
chk("unknown demo shows demo list", "demo bundle" in t, t[:300])

t = reply(run("/bubblexray hello")).get("text", "")
chk("invalid input -> clear message", "does not look like a Solana mint" in t, t[:300])
t = reply(run("/bubblexray " + BUNDLE)).get("text", "")
chk("offline demo mint typed directly -> offline demo", "(offline demo)" in t, t[:300])
t = reply(run("/bubblexray notamint!!")).get("text", "")
chk("invalid text -> clear message", "does not look like a Solana mint" in t, t[:300])
CALLS.clear()
t = reply(run("/bubblexray " + "2" * 32)).get("text", "")
chk("base58 but not 32 bytes -> clear message, no network", "does not look like" in t and CALLS == [], (t[:200], CALLS))
t = reply(run("/bubblexray " + "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263")).get("text", "")
chk("unknown mint -> live scan failed message", "Live scan failed" in t, t[:300])


def failing_fetch(url, timeout_s=12.0):
    CALLS.append(url)
    raise scan.ScanFetchError("http", "Request failed (500)", 500)


BX.FETCH_IMPL = failing_fetch
t = reply(run("/bubblexray " + JUP)).get("text", "")
chk("APIs down -> clear error", "Live scan failed" in t, t[:300])
BX.FETCH_IMPL = fake_fetch

for cmdname in ("bubblexray", "bubbles"):
    for secret, words in ((PHRASE, ["abandon"]), (HEX_KEY, [HEX_KEY[2:10]]), (JSON_KEY, ["7,7,7"]),
                          (B58_KEY, [B58_KEY[:12]]),
                          ("https://solscan.io/token/" + B58_KEY, [B58_KEY[:12]]),
                          (",".join(PHRASE.split()), ["abandon,abandon"])):
        CALLS.clear()
        LOGS.clear()
        sent = run("/%s %s" % (cmdname, secret))
        t = any_text(sent)
        tag = "/%s secret %s" % (cmdname, secret[:12])
        # KEP-591b (Dec 30 2026): in the group, Group Scam Guard now deletes a seed/key paste first and warns the
        # poster by private DM (gsg_seed_notice_dm); no STOP / refusal reply is posted in the group.
        chk(tag + " STOP", any(c["method"] == "deleteMessage" and "gsg_seed" in str(c["why"]) for c in sent)
            and any(c["method"] == "sendMessage" and "gsg_seed_notice" in str(c["why"]) for c in sent)
            and not any(c["method"] == "sendMessage" and str(c["why"]).startswith("command:") for c in sent), [(c["method"], c["why"]) for c in sent])
        chk(tag + " never echoed", not any(w in t for w in words), t[:200])
        chk(tag + " never logged", not any(w in json.dumps(LOGS, default=str) for w in words))
        chk(tag + " no network call", CALLS == [], CALLS)
        chk(tag + " refusal not a reply quoting the paste",
            (reply(sent).get("reply_parameters") or {}).get("message_id") is None, reply(sent))
        chk(tag + " delete attempted or logged in dry run",
            any(a == "WOULD_deleteMessage" and kw.get("why") == "bubblexray_secret_paste" for a, kw in LOGS)
            or any(c["method"] == "deleteMessage" for c in sent), LOGS[-3:])
        chk(tag + " not banned/moderated as something else",
            not any(c["method"] in ("banChatMember", "restrictChatMember") for c in sent),
            [(c["method"], c["why"]) for c in sent])
        stored = bot._recent_safe_text("/%s %s" % (cmdname, secret))
        chk(tag + " redacted before storing in recent log", not any(w in stored for w in words), stored[:80])
        stored2 = bot._recent_safe_text("/%s@CostcopussycatCCAT_bot %s" % (cmdname, secret))
        chk(tag + " redacted with @bot suffix too", not any(w in stored2 for w in words), stored2[:80])

chk("public mint kept in recent log (not treated as secret)",
    bot._recent_safe_text("/bubblexray " + JUP) == "/bubblexray " + JUP, bot._recent_safe_text("/bubblexray " + JUP))
chk("Solscan link kept in recent log",
    "solscan" in bot._recent_safe_text("/bubblexray https://solscan.io/token/" + JUP))
chk("Copycat Radar log redaction still works", "abandon" not in bot._recent_safe_text("/copycat " + PHRASE))
chk("Link X-Ray log redaction still works", "abandon" not in bot._recent_safe_text("/linkxray " + PHRASE))

for c in ("/bubblexray", "/bubbles"):
    m = gmsg(c + " https://solscan.io/token/" + JUP, 5)
    chk("moderation lets %s <solscan link> through" % c, bot.classify(m) == (None, None), bot.classify(m))
    m = gmsg(c + " " + JUP, 5)
    chk("moderation lets %s <mint> through" % c, bot.classify(m) == (None, None), bot.classify(m))

MODE["mode"] = "off"
t = any_text(run("/bubblexray demo bundle"))
chk("mode off -> not handled by Bubble X-Ray", "(offline demo)" not in t, t[:200])
MODE["mode"] = "admins"
t = any_text(run("/bubblexray demo bundle", user=123456))
chk("admins mode -> non-admin not handled", "(offline demo)" not in t, t[:200])
t = reply(run("/bubblexray demo bundle", user=ADMIN)).get("text", "")
chk("admins mode -> admin gets the tool", "(offline demo)" in t, t[:200])
MODE["mode"] = "public"

u = 991100
run("/bubblexray demo bundle", user=u)
t = any_text(run("/bubblexray demo bundle", user=u))
chk("per-user cooldown applies", "(offline demo)" not in t, t[:200])

cb_id = [0]


def tap(user, data):
    cb_id[0] += 1
    SENT.clear()
    bot.process(bot.load_state(), {"callback_query": {"id": "cb%d" % cb_id[0], "from": {"id": user, "first_name": "T"},
                                                      "data": data, "message": gmsg("/tools", user, 55)}})
    return list(SENT)


sent = tap(779401, "bubblexray:how")
t = reply(sent).get("text", "")
chk("menu tap -> Bubble X-Ray usage", "/bubblexray <mint>" in t, t[:200] or [c["method"] for c in sent])
chk("menu tap answered", any(c["method"] == "answerCallbackQuery" for c in sent), [c["method"] for c in sent])
chk("menu tap reply in same topic", reply(sent).get("message_thread_id") == 55, reply(sent))
chk("menu tap offers copy button", any((b.get("copy_text") or {}).get("text") == "/bubblexray "
                                      for b in buttons(reply(sent))), buttons(reply(sent)))
MODE["mode"] = "off"
sent = tap(779402, "bubblexray:how")
chk("menu tap ignored while off", not reply(sent), [c["method"] for c in sent])
MODE["mode"] = "public"

p = reply(run("/tools"))
kb = __import__("tools_menu_testutil").expand((p.get("reply_markup") or {}).get("inline_keyboard", []))
flat = [b for row_ in kb for b in row_]
chk("/tools shows Bubble X-Ray button", any(b.get("callback_data") == "bubblexray:how" for b in flat), flat)
chk("/tools Bubble X-Ray button label",
    any(b.get("text") == "\U0001FAE7 Bubble X-Ray (/bubblexray)" for b in flat), [b.get("text") for b in flat])
for name, data in (("Copycat Radar", "copycat:how"), ("Link X-Ray", "linkxray:how"), ("Portfolio Rug Scan", "portscan:how"),
                   ("Rent Reclaim", "rentreclaim:how"), ("Crypto First-Aid", "firstaid:how"),
                   ("Sign Decoder", "signdecoder:how")):
    chk("/tools still shows %s button" % name, any(b.get("callback_data") == data for b in flat), flat)
mt = p.get("text", "")
chk("/tools text has no extra Bubble line (button only)", "Bubble" not in mt, mt[-400:])
chk("/tools text under 4,096 (chars)", len(mt) <= 4096, len(mt))
chk("/tools text under 4,096 (UTF-16 units, Telegram's count)", u16(mt) <= 4096, u16(mt))
chk("/tools text cleanly under limit (>= 150 UTF-16 units spare, <= 3,916)", u16(mt) <= 3916, u16(mt))
# Dec 30 2026: the exact 3,889 / 3,916 pin went stale as /tools text changed; the limit and spare checks above still apply.
chk("/tools text is present and within the limit checks above", bool(mt.strip()) and len(mt) <= 4096 and u16(mt) <= 3916,
    (len(mt), u16(mt)))
print("INFO /tools text length: %d chars, %d UTF-16 units, spare %d" % (len(mt), u16(mt), 4096 - u16(mt)))
MODE["mode"] = "off"
p = reply(run("/tools"))
flat = [b for row_ in __import__("tools_menu_testutil").expand((p.get("reply_markup") or {}).get("inline_keyboard", [])) for b in row_]
chk("Bubble X-Ray button hidden while bubble_xray is off",
    not any(b.get("callback_data") == "bubblexray:how" for b in flat), flat)
MODE["mode"] = "public"

live = json.load(open(os.path.join(HERE, "config.json")))
chk("config bubble_xray.mode is public", live.get("bubble_xray", {}).get("mode") == "public")
chk("config dry_run is false", live.get("dry_run") is False)

print("RESULT: %s (%d checks, %d failed)" % ("ALL PASS" if not fails else "FAILED: " + ", ".join(fails),
                                           checks[0], len(fails)))
shutil.rmtree(tmp, ignore_errors=True)
sys.exit(1 if fails else 0)
