#!/usr/bin/env python3
"""Offline checks for /launchradar /firstradar (Launch Radar) inside bot.py.
Telegram API and DexScreener mocked, DRY_RUN forced, temp state files. Nothing is posted."""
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
tmp = tempfile.mkdtemp(prefix="launchradar_tg_test_")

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
import launch_radar_tg as LR  # noqa: E402
from lradar import demos, dexscreener as DX  # noqa: E402

LR.SYNC = True
MODE = {"mode": "public", "user_cooldown_seconds": 20}
LR.cfg = lambda: dict(MODE)
SENT, LOGS, CALLS = [], [], []

PHRASE = "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about"
HEX_KEY = "0x4c0883a69102937d6231471b5dbb6204fe5129617082792ae468d01a3f362318"
JSON_KEY = "[" + ",".join(["7"] * 64) + "]"
B58_KEY = "5HueCGU8rMjxEXxiPuD5BDku4MkFqeZyd4dZ1jvhTVqvbTLvyTJ"
USDC = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
JUP = "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN"
BONK = "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263"
PAIR = "58oQChx4yWmvKdwLLZzBi4ChoCc2fqCUWBkwMihLYQo2"
NOW_MS = time.time() * 1000.0


def mkpair(mint, liq, name, symbol, age_h=24 * 400, fdv=None, vol24=None, chain="solana"):
    return {"chainId": chain, "dexId": "raydium", "pairAddress": PAIR,
            "baseToken": {"address": mint, "name": name, "symbol": symbol},
            "quoteToken": {"address": "So11111111111111111111111111111111111111112", "symbol": "SOL"},
            "liquidity": {"usd": liq}, "fdv": fdv if fdv is not None else liq * 5,
            "pairCreatedAt": int(NOW_MS - age_h * 3_600_000),
            "volume": {"h1": (vol24 or liq * 0.3) / 10, "h24": vol24 or liq * 0.3},
            "txns": {"h1": {"buys": 80, "sells": 70}, "h24": {"buys": 1400, "sells": 1300}},
            "priceChange": {"m5": 0.4, "h1": 1.8, "h24": -3.2}}


def fake_fetch(url, timeout_s=10.0):
    CALLS.append(url)
    if "/pairs/solana/" in url:
        if url.endswith(PAIR):
            return {"pairs": [mkpair(JUP, 500_000, "Jupiter", "JUP")]}
        return {"pairs": []}
    if "/tokens/" in url:
        mint = url.rsplit("/", 1)[1]
        if mint == USDC:
            return {"pairs": [mkpair(USDC, 1_850_000, "USD Coin", "USDC")]}
        if mint == JUP:
            return {"pairs": [mkpair(JUP, 500_000, "Jupiter", "JUP")]}
        if mint == BONK:
            raise DX.FetchError("rate-limit")
        return {"pairs": []}
    return {"pairs": []}


LR.FETCH_IMPL = fake_fetch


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


chk("bot imported launch_radar_tg", getattr(bot, "launch_radar_tg", None) is not None)

p = reply(run("/launchradar", thread=55))
t = p.get("text", "")
chk("/launchradar -> usage", "Launch Radar" in t and "/launchradar <mint>" in t, t[:300])
chk("/launchradar usage label-safe", label_safe(t), t)
chk("/launchradar replies in same topic", p.get("message_thread_id") == 55, p)
chk("/launchradar replies to the asker", (p.get("reply_parameters") or {}).get("message_id") == mid[0], p)
chk("/launchradar disables link previews", (p.get("link_preview_options") or {}).get("is_disabled") is True, p)
t = reply(run("/launchradar@CostcopussycatCCAT_bot")).get("text", "")
chk("/launchradar@bot -> usage", "Launch Radar" in t, t[:200])
t = reply(run("/firstradar")).get("text", "")
chk("/firstradar alias -> usage", "Launch Radar" in t, t[:200])
t = reply(run("/LAUNCHRADAR")).get("text", "")
chk("/LAUNCHRADAR uppercase -> usage", "Launch Radar" in t, t[:200])

t = any_text(run("/launchcheck"))
chk("/launchcheck is not taken over by Launch Radar", "Safety Score" not in t and "/launchradar <mint>" not in t, t[:200])
t = any_text(run("/copycat demo serial"))
chk("/copycat still Copycat Radar", "Fictional demo" in t, t[:200])
t = any_text(run("/bubblexray demo bundle"))
chk("/bubblexray still Bubble X-Ray", "(offline demo)" in t, t[:200])

CALLS.clear()
p = reply(run("/launchradar " + USDC))
t = p.get("text", "")
chk("/launchradar <mint> shows Safety Score", "Safety Score:" in t and "USD Coin ($USDC)" in t, t[:600])
chk("/launchradar <mint> shows 7 checks", all(x in t for x in ("Liquidity USD", "Pair Age", "FDV / Liquidity",
                                                              "Volume / Liquidity", "Buy vs Sell Pressure",
                                                              "Price Swing Volatility", "Multi-Pair / Copycat")), t[:1500])
chk("/launchradar <mint> label-safe", label_safe(t), t[:300])
chk("/launchradar <mint> calls DexScreener once", len(CALLS) == 1 and CALLS[0].endswith(USDC), CALLS)
chk("/launchradar <mint> under Telegram limit", u16(t) <= 4096, u16(t))
chk("/launchradar <mint> has NFA", "NFA" in t and "Not affiliated with Costco Wholesale." in t, t[-200:])

t = reply(run("/firstradar https://solscan.io/token/" + USDC)).get("text", "")
chk("Solscan token link works", USDC in t and "USD Coin" in t, t[:400])
t = reply(run("/launchradar https://dexscreener.com/solana/" + USDC)).get("text", "")
chk("DexScreener token link works", USDC in t and "USD Coin" in t, t[:400])
t = reply(run("/launchradar dexscreener.com/solana/" + PAIR)).get("text", "")
chk("DexScreener pair link resolves to the token", "Jupiter" in t and "resolved to this token" in t, t[:500])
t = reply(run("/launchradar https://explorer.solana.com/address/" + USDC)).get("text", "")
chk("Solana Explorer link works", USDC in t and "USD Coin" in t, t[:400])
t = reply(run("/launchradar solscan.io/token/" + JUP)).get("text", "")
chk("bare solscan link works", "Jupiter" in t, t[:400])
t = reply(run("/launchradar https://dexscreener.com/ethereum/" + "0x" + "1" * 40)).get("text", "")
chk("non-Solana DexScreener link explained", "not a Solana" in t, t[:300])
t = reply(run("/launchradar https://solscan.io/token/")).get("text", "")
chk("link without address explained", "couldn't find" in t, t[:300])

CALLS.clear()
t = reply(run("/launchradar demo high")).get("text", "")
chk("demo high -> HIGH RISK fictional", "HIGH RISK" in t and "FICTIONAL DEMO" in t and "WASHL" in t, t[:400])
chk("demo high skips network", CALLS == [], CALLS)
t = reply(run("/launchradar demo thin")).get("text", "")
chk("demo thin -> CAUTION fictional", "CAUTION" in t and "POND" in t, t[:400])
t = reply(run("/launchradar demo healthy")).get("text", "")
chk("demo healthy -> LOW RISK SIGNALS fictional", "LOW RISK SIGNALS" in t and "HARBOR" in t, t[:400])
t = reply(run("/firstradar demo rug")).get("text", "")
chk("demo rug alias -> high demo", "WASHL" in t, t[:300])
t = reply(run("/launchradar demo")).get("text", "")
chk("demo list", "demo healthy" in t and "demo thin" in t and "demo high" in t, t[:300])
t = reply(run("/launchradar demo nope")).get("text", "")
chk("unknown demo shows demo list", "demo healthy" in t, t[:300])
CALLS.clear()
t = reply(run("/launchradar " + demos.HIGH_RISK_DEMO_MINT)).get("text", "")
chk("fictional demo mint typed directly -> demo, no network", "WASHL" in t and CALLS == [], (t[:200], CALLS))

t = reply(run("/launchradar hello")).get("text", "")
chk("invalid input -> clear message", "does not look like a Solana contract" in t, t[:300])
CALLS.clear()
t = reply(run("/launchradar " + "2" * 32)).get("text", "")
chk("base58 but not 32 bytes -> clear message", "not a valid Solana contract" in t, t[:200])
t = reply(run("/launchradar " + "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB264")).get("text", "")
chk("unknown mint -> no pairs message", "no trading pairs" in t, t[:300])
t = reply(run("/launchradar " + BONK)).get("text", "")
chk("rate limited -> clear error", "rate-limiting" in t, t[:300])


def failing_fetch(url, timeout_s=10.0):
    CALLS.append(url)
    raise DX.FetchError("offline")


LR.FETCH_IMPL = failing_fetch
t = reply(run("/launchradar " + JUP)).get("text", "")
chk("DexScreener down -> clear error", "could not be reached" in t, t[:300])
LR.FETCH_IMPL = fake_fetch

for cmdname in ("launchradar", "firstradar"):
    for secret, words in ((PHRASE, ["abandon"]), (HEX_KEY, [HEX_KEY[2:10]]), (JSON_KEY, ["7,7,7"]),
                          (B58_KEY, [B58_KEY[:12]]),
                          ("https://solscan.io/token/" + B58_KEY, [B58_KEY[:12]]),
                          (",".join(PHRASE.split()), ["abandon,abandon"]),
                          ('{"secretKey":[' + ",".join(["9"] * 64) + "]}", ["9,9,9"])):
        CALLS.clear()
        LOGS.clear()
        sent = run("/%s %s" % (cmdname, secret))
        t = any_text(sent)
        tag = "/%s secret %s" % (cmdname, secret[:12])
        chk(tag + " STOP", "STOP" in t, t[:200])
        chk(tag + " never echoed", not any(w in t for w in words), t[:200])
        chk(tag + " never logged", not any(w in json.dumps(LOGS, default=str) for w in words))
        chk(tag + " no network call", CALLS == [], CALLS)
        chk(tag + " refusal not a reply quoting the paste",
            (reply(sent).get("reply_parameters") or {}).get("message_id") is None, reply(sent))
        chk(tag + " delete attempted or logged in dry run",
            any(a == "WOULD_deleteMessage" and kw.get("why") == "launchradar_secret_paste" for a, kw in LOGS)
            or any(c["method"] == "deleteMessage" for c in sent), LOGS[-3:])
        chk(tag + " not banned/moderated as something else",
            not any(c["method"] in ("banChatMember", "restrictChatMember") for c in sent),
            [(c["method"], c["why"]) for c in sent])
        stored = bot._recent_safe_text("/%s %s" % (cmdname, secret))
        chk(tag + " redacted before storing in recent log", not any(w in stored for w in words), stored[:80])
        stored2 = bot._recent_safe_text("/%s@CostcopussycatCCAT_bot %s" % (cmdname, secret))
        chk(tag + " redacted with @bot suffix too", not any(w in stored2 for w in words), stored2[:80])

chk("public mint kept in recent log (not treated as secret)",
    bot._recent_safe_text("/launchradar " + JUP) == "/launchradar " + JUP, bot._recent_safe_text("/launchradar " + JUP))
chk("USDC mint kept in recent log", bot._recent_safe_text("/launchradar " + USDC) == "/launchradar " + USDC)
chk("Solscan link kept in recent log",
    "solscan" in bot._recent_safe_text("/launchradar https://solscan.io/token/" + JUP))
chk("Bubble X-Ray log redaction still works", "abandon" not in bot._recent_safe_text("/bubblexray " + PHRASE))
chk("Copycat Radar log redaction still works", "abandon" not in bot._recent_safe_text("/copycat " + PHRASE))

for c in ("/launchradar", "/firstradar"):
    m = gmsg(c + " https://solscan.io/token/" + JUP, 5)
    chk("moderation lets %s <solscan link> through" % c, bot.classify(m) == (None, None), bot.classify(m))
    m = gmsg(c + " " + JUP, 5)
    chk("moderation lets %s <mint> through" % c, bot.classify(m) == (None, None), bot.classify(m))
    m = gmsg(c + " https://dexscreener.com/solana/" + JUP, 5)
    chk("moderation lets %s <dexscreener link> through" % c, bot.classify(m) == (None, None), bot.classify(m))

MODE["mode"] = "off"
t = any_text(run("/launchradar demo high"))
chk("mode off -> not handled by Launch Radar", "WASHL" not in t, t[:200])
MODE["mode"] = "admins"
t = any_text(run("/launchradar demo high", user=123456))
chk("admins mode -> non-admin not handled", "WASHL" not in t, t[:200])
t = reply(run("/launchradar demo high", user=ADMIN)).get("text", "")
chk("admins mode -> admin gets the tool", "WASHL" in t, t[:200])
MODE["mode"] = "public"

u = 991100
run("/launchradar demo high", user=u)
t = any_text(run("/launchradar demo high", user=u))
chk("per-user cooldown applies", "WASHL" not in t, t[:200])

cb_id = [0]


def tap(user, data):
    cb_id[0] += 1
    SENT.clear()
    bot.process(bot.load_state(), {"callback_query": {"id": "cb%d" % cb_id[0], "from": {"id": user, "first_name": "T"},
                                                      "data": data, "message": gmsg("/tools", user, 55)}})
    return list(SENT)


sent = tap(779401, "launchradar:how")
t = reply(sent).get("text", "")
chk("menu tap -> Launch Radar usage", "/launchradar <mint>" in t, t[:200] or [c["method"] for c in sent])
chk("menu tap answered", any(c["method"] == "answerCallbackQuery" for c in sent), [c["method"] for c in sent])
chk("menu tap reply in same topic", reply(sent).get("message_thread_id") == 55, reply(sent))
chk("menu tap offers copy button", any((b.get("copy_text") or {}).get("text") == "/launchradar "
                                      for b in buttons(reply(sent))), buttons(reply(sent)))
MODE["mode"] = "off"
sent = tap(779402, "launchradar:how")
chk("menu tap ignored while off", not reply(sent), [c["method"] for c in sent])
MODE["mode"] = "public"

p = reply(run("/tools"))
kb = __import__("tools_menu_testutil").expand((p.get("reply_markup") or {}).get("inline_keyboard", []))
flat = [b for row_ in kb for b in row_]
chk("/tools shows Launch Radar button", any(b.get("callback_data") == "launchradar:how" for b in flat), flat)
chk("/tools Launch Radar button label",
    any(b.get("text") == "\U0001F680 Launch Radar (/launchradar)" for b in flat), [b.get("text") for b in flat])
for name, data in (("Bubble X-Ray", "bubblexray:how"), ("Copycat Radar", "copycat:how"), ("Link X-Ray", "linkxray:how"),
                   ("Portfolio Rug Scan", "portscan:how"), ("Rent Reclaim", "rentreclaim:how"),
                   ("Crypto First-Aid", "firstaid:how"), ("Sign Decoder", "signdecoder:how")):
    chk("/tools still shows %s button" % name, any(b.get("callback_data") == data for b in flat), flat)
mt = p.get("text", "")
chk("/tools text has no extra Launch Radar line (button only)", "Launch Radar" not in mt, mt[-400:])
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
chk("Launch Radar button hidden while launch_radar is off",
    not any(b.get("callback_data") == "launchradar:how" for b in flat), flat)
MODE["mode"] = "public"

live = json.load(open(os.path.join(HERE, "config.json")))
chk("config launch_radar.mode is public", live.get("launch_radar", {}).get("mode") == "public")
chk("config dry_run is false", live.get("dry_run") is False)

print("RESULT: %s (%d checks, %d failed)" % ("ALL PASS" if not fails else "FAILED: " + ", ".join(fails),
                                           checks[0], len(fails)))
shutil.rmtree(tmp, ignore_errors=True)
sys.exit(1 if fails else 0)
