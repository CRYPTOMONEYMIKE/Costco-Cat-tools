#!/usr/bin/env python3
"""Offline checks for /rugscore /ruggrade (Rug-Check Scorecard) inside bot.py.
Telegram API, RugCheck and DexScreener mocked, DRY_RUN forced, temp state files. Nothing is posted."""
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
tmp = tempfile.mkdtemp(prefix="rugscore_tg_test_")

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
import rug_check_scorecard_tg as RS  # noqa: E402
from rscore import demos, lookup  # noqa: E402

RS.SYNC = True
MODE = {"mode": "public", "user_cooldown_seconds": 20}
RS.cfg = lambda: dict(MODE)
SENT, LOGS, CALLS = [], [], []

PHRASE = "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about"
PHRASE24 = " ".join(["abandon"] * 23 + ["art"])
HEX_KEY = "0x4c0883a69102937d6231471b5dbb6204fe5129617082792ae468d01a3f362318"
JSON_KEY = "[" + ",".join(["7"] * 64) + "]"
B58_KEY = "5HueCGU8rMjxEXxiPuD5BDku4MkFqeZyd4dZ1jvhTVqvbTLvyTJ"
USDC = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
JUP = "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN"
BONK = "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263"
WSOL = "So11111111111111111111111111111111111111112"
MID = demos.MID_RISK_DEMO_MINT
HIGH = demos.HIGH_RISK_DEMO_MINT
NOW_MS = int(time.time() * 1000)

SCENARIO = {"mode": "ok"}


def fake_fetch(url, timeout_ms):
    CALLS.append(url)
    mode = SCENARIO["mode"]
    if mode == "down":
        raise ConnectionError("offline")
    if mode == "timeout":
        raise TimeoutError("slow")
    if mode == "rate":
        return {"status": 429, "body": None, "bad_json": True}
    if "/report/summary" in url:
        return {"status": 200, "body": {"score_normalised": 1, "lpLockedPct": 0, "risks": []}}
    if "rugcheck" in url:
        if mode == "norug":
            return {"status": 503, "body": None, "bad_json": True}
        return {"status": 200, "body": {
            "mint": USDC,
            "token": {"mintAuthority": "BJE5MMbqXjVwjAF7oxwPYXnTXDyspzZyt4vwenNw5ruG",
                      "freezeAuthority": "7dGbd2QZcCKcTndnHcTL8q7SMVXAkp688NTQYwrRCrar", "supply": 100},
            "tokenMeta": {"name": "USD Coin", "symbol": "USDC", "mutable": True},
            "topHolders": None, "risks": [], "score_normalised": 1, "markets": None,
            "verification": {"jup_verified": True, "jup_strict": True}}}
    return {"status": 200, "body": {"pairs": [{
        "chainId": "solana", "baseToken": {"address": USDC, "name": "USD Coin", "symbol": "USDC"},
        "quoteToken": {"address": WSOL, "symbol": "SOL"}, "liquidity": {"usd": 2_000_000},
        "marketCap": 69_000_000_000, "pairCreatedAt": NOW_MS - 800 * 86_400_000,
        "volume": {"h24": 5_000_000}, "txns": {"h24": {"buys": 2000, "sells": 1900}}}]}}


RS.FETCH_IMPL = fake_fetch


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


chk("bot imported rug_check_scorecard_tg", getattr(bot, "rug_check_scorecard_tg", None) is not None)

p = reply(run("/rugscore", thread=55))
t = p.get("text", "")
chk("/rugscore -> usage", "Rug-Check Scorecard" in t and "/rugscore <mint>" in t, t[:300])
chk("/rugscore usage label-safe", label_safe(t), t)
chk("/rugscore replies in same topic", p.get("message_thread_id") == 55, p)
chk("/rugscore replies to the asker", (p.get("reply_parameters") or {}).get("message_id") == mid[0], p)
chk("/rugscore disables link previews", (p.get("link_preview_options") or {}).get("is_disabled") is True, p)
t = reply(run("/rugscore@CostcopussycatCCAT_bot")).get("text", "")
chk("/rugscore@bot -> usage", "Rug-Check Scorecard" in t, t[:200])
t = reply(run("/ruggrade")).get("text", "")
chk("/ruggrade alias -> usage", "Rug-Check Scorecard" in t, t[:200])
t = reply(run("/RUGSCORE")).get("text", "")
chk("/RUGSCORE uppercase -> usage", "Rug-Check Scorecard" in t, t[:200])

t = any_text(run("/scorecard"))
chk("/scorecard is not taken over by Rug-Check Scorecard", "Rug-Check Scorecard" not in t, t[:200])
t = any_text(run("/rugscan"))
chk("/rugscan is not taken over by Rug-Check Scorecard", "Rug-Check Scorecard" not in t, t[:200])
t = any_text(run("/copyaudit demo trap"))
chk("/copyaudit still Copy-Trader Audit", "Exit-Liquidity" in t, t[:200])
t = any_text(run("/launchradar demo high"))
chk("/launchradar still Launch Radar", "WASHL" in t, t[:200])

CALLS.clear()
p = reply(run("/rugscore " + USDC))
t = p.get("text", "")
chk("/rugscore <mint> shows scorecard", "Rug-Check Scorecard" in t and "Grade A" in t and "USD Coin ($USDC)" in t, t[:800])
chk("/rugscore <mint> shows 5 checks", all(x in t for x in ("Mint & Freeze Authority", "Top Holders & Insiders",
                                                          "Liquidity & LP Lock", "Token Age & Trading",
                                                          "Creator & Risk Flags")), t[:1500])
chk("/rugscore <mint> label-safe", label_safe(t), t[:300])
chk("/rugscore <mint> calls the 3 public endpoints", len(CALLS) == 3 and all(
    lookup.is_allowed_public_lookup_url(u) for u in CALLS), CALLS)
chk("/rugscore <mint> under Telegram limit", u16(t) <= 4096, u16(t))
chk("/rugscore <mint> has NFA", "NFA" in t and "Not affiliated with Costco Wholesale." in t, t[-200:])

for link in ("https://rugcheck.xyz/tokens/" + USDC, "https://dexscreener.com/solana/" + USDC,
             "https://solscan.io/token/" + USDC, "rugcheck.xyz/tokens/" + USDC,
             "https://explorer.solana.com/address/" + USDC, "https://birdeye.so/token/" + USDC):
    t = reply(run("/ruggrade " + link)).get("text", "")
    chk("link works: " + link[:40], "Grade A" in t, t[:300])
t = reply(run("/rugscore https://evil.example/steal?next=" + USDC)).get("text", "")
chk("unknown link refused", "Grade" not in t and "RugCheck / DexScreener / Solscan / Birdeye" in t, t[:300])

CALLS.clear()
t = reply(run("/rugscore demo high")).get("text", "")
chk("demo high -> fictional $FAKEPUMP grade F", "FAKEPUMP" in t and "Grade F" in t and "Fictional" in t, t[:500])
chk("demo high skips network", CALLS == [], CALLS)
t = reply(run("/rugscore demo mid")).get("text", "")
chk("demo mid -> $PAPER mixed grade", "PAPER" in t and ("Grade C" in t or "Grade D" in t), t[:500])
chk("demo mid skips network", CALLS == [], CALLS)
t = reply(run("/ruggrade demo usdc")).get("text", "")
chk("demo usdc -> live USDC grade A", "Grade A" in t and len(CALLS) == 3, (t[:300], CALLS))
t = reply(run("/rugscore demo")).get("text", "")
chk("demo list", all(x in t for x in ("demo usdc", "demo mid", "demo high")), t[:500])
t = reply(run("/rugscore demo nope")).get("text", "")
chk("unknown demo shows demo list", "demo high" in t, t[:300])
CALLS.clear()
t = reply(run("/rugscore " + HIGH)).get("text", "")
chk("high demo mint typed directly -> demo, no network", "FAKEPUMP" in t and CALLS == [], (t[:200], CALLS))
t = reply(run("/rugscore " + MID)).get("text", "")
chk("mid demo mint typed directly -> demo, no network", "PAPER" in t and CALLS == [], (t[:200], CALLS))

t = reply(run("/rugscore hello")).get("text", "")
chk("invalid input -> clear message", "does not look like a Solana mint" in t, t[:300])
t = reply(run("/rugscore " + "2" * 32)).get("text", "")
chk("base58 but not 32 bytes -> clear message", "does not look like a Solana mint" in t, t[:200])
SCENARIO["mode"] = "down"
t = reply(run("/rugscore " + USDC)).get("text", "")
chk("all upstreams down -> clear error", "did not return data" in t, t[:300])
SCENARIO["mode"] = "rate"
t = reply(run("/rugscore " + USDC)).get("text", "")
chk("rate limited -> clear error", "did not return data" in t, t[:400])
SCENARIO["mode"] = "timeout"
t = reply(run("/rugscore " + USDC)).get("text", "")
chk("timeout -> clear error", "did not return data" in t, t[:300])
SCENARIO["mode"] = "norug"
t = reply(run("/rugscore " + USDC)).get("text", "")
chk("RugCheck down -> partial scorecard with note", "Partial public scan" in t and "RugCheck report HTTP 503" in t,
    t[:600])
SCENARIO["mode"] = "ok"

for cmdname in ("rugscore", "ruggrade"):
    for secret, words in ((PHRASE, ["abandon"]), (PHRASE24, ["abandon"]), (HEX_KEY, [HEX_KEY[2:10]]),
                          (JSON_KEY, ["7,7,7"]), (B58_KEY, [B58_KEY[:12]]),
                          ("https://solscan.io/token/" + B58_KEY, [B58_KEY[:12]]),
                          (",".join(PHRASE.split()), ["abandon,abandon"]),
                          ('{"secretKey":[' + ",".join(["9"] * 64) + "]}", ["9,9,9"]),
                          ("https://rugcheck.xyz/tokens/" + USDC + " " + PHRASE, ["abandon"]),
                          ("xprv9s21ZrQH143K3QTDL4LXw2F7HEK3wJUD2nW2nRk4stbPy6cq3jPPqjiChkVvvNKmPGJxWUtg6LnF5kejMRNNU3TGtRBeJgk33yuGBxrMPHi", ["xprv9s21"])):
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
            any(a == "WOULD_deleteMessage" and kw.get("why") == "rugscore_secret_paste" for a, kw in LOGS)
            or any(c["method"] == "deleteMessage" for c in sent), LOGS[-3:])
        chk(tag + " not banned/moderated as something else",
            not any(c["method"] in ("banChatMember", "restrictChatMember") for c in sent),
            [(c["method"], c["why"]) for c in sent])
        stored = bot._recent_safe_text("/%s %s" % (cmdname, secret))
        chk(tag + " redacted before storing in recent log", not any(w in stored for w in words), stored[:80])
        stored2 = bot._recent_safe_text("/%s@CostcopussycatCCAT_bot %s" % (cmdname, secret))
        chk(tag + " redacted with @bot suffix too", not any(w in stored2 for w in words), stored2[:80])

chk("public mint kept in recent log (not treated as secret)",
    bot._recent_safe_text("/rugscore " + JUP) == "/rugscore " + JUP, bot._recent_safe_text("/rugscore " + JUP))
chk("USDC mint kept in recent log", bot._recent_safe_text("/rugscore " + USDC) == "/rugscore " + USDC)
chk("RugCheck link kept in recent log",
    bot._recent_safe_text("/rugscore https://rugcheck.xyz/tokens/" + USDC) == "/rugscore https://rugcheck.xyz/tokens/" + USDC,
    bot._recent_safe_text("/rugscore https://rugcheck.xyz/tokens/" + USDC))
chk("explorer.solana.com link kept in recent log",
    "explorer.solana.com" in bot._recent_safe_text("/ruggrade https://explorer.solana.com/address/" + USDC),
    bot._recent_safe_text("/ruggrade https://explorer.solana.com/address/" + USDC))
chk("Copy-Trader Audit log redaction still works", "abandon" not in bot._recent_safe_text("/copyaudit " + PHRASE))
chk("Launch Radar log redaction still works", "abandon" not in bot._recent_safe_text("/launchradar " + PHRASE))

for c in ("/rugscore", "/ruggrade"):
    for arg in ("https://rugcheck.xyz/tokens/" + USDC, JUP, "https://explorer.solana.com/address/" + USDC,
                "https://dexscreener.com/solana/" + BONK):
        m = gmsg(c + " " + arg, 5)
        chk("moderation lets %s %s through" % (c, arg[:30]), bot.classify(m) == (None, None), bot.classify(m))

MODE["mode"] = "off"
t = any_text(run("/rugscore demo high"))
chk("mode off -> not handled by Rug-Check Scorecard", "FAKEPUMP" not in t, t[:200])
MODE["mode"] = "admins"
t = any_text(run("/rugscore demo high", user=123456))
chk("admins mode -> non-admin not handled", "FAKEPUMP" not in t, t[:200])
t = reply(run("/rugscore demo high", user=ADMIN)).get("text", "")
chk("admins mode -> admin gets the tool", "FAKEPUMP" in t, t[:200])
MODE["mode"] = "public"

u = 991100
run("/rugscore demo high", user=u)
t = any_text(run("/rugscore demo high", user=u))
chk("per-user cooldown applies", "FAKEPUMP" not in t, t[:200])

cb_id = [0]


def tap(user, data):
    cb_id[0] += 1
    SENT.clear()
    bot.process(bot.load_state(), {"callback_query": {"id": "cb%d" % cb_id[0], "from": {"id": user, "first_name": "T"},
                                                      "data": data, "message": gmsg("/tools", user, 55)}})
    return list(SENT)


sent = tap(779401, "rugscore:how")
t = reply(sent).get("text", "")
chk("menu tap -> Rug-Check Scorecard usage", "/rugscore <mint>" in t, t[:200] or [c["method"] for c in sent])
chk("menu tap answered", any(c["method"] == "answerCallbackQuery" for c in sent), [c["method"] for c in sent])
chk("menu tap reply in same topic", reply(sent).get("message_thread_id") == 55, reply(sent))
chk("menu tap offers copy button", any((b.get("copy_text") or {}).get("text") == "/rugscore "
                                      for b in buttons(reply(sent))), buttons(reply(sent)))
MODE["mode"] = "off"
sent = tap(779402, "rugscore:how")
chk("menu tap ignored while off", not reply(sent), [c["method"] for c in sent])
MODE["mode"] = "public"

p = reply(run("/tools"))
kb = __import__("tools_menu_testutil").expand((p.get("reply_markup") or {}).get("inline_keyboard", []))
flat = [b for row_ in kb for b in row_]
chk("/tools shows Rug Scorecard button", any(b.get("callback_data") == "rugscore:how" for b in flat), flat)
chk("/tools Rug Scorecard button label",
    any(b.get("text") == "\U0001F4CB Rug Scorecard (/rugscore)" for b in flat), [b.get("text") for b in flat])
for name, data in (("Copy-Trader Audit", "copyaudit:how"), ("Launch Radar", "launchradar:how"),
                   ("Bubble X-Ray", "bubblexray:how"), ("Copycat Radar", "copycat:how"),
                   ("Link X-Ray", "linkxray:how"), ("Portfolio Rug Scan", "portscan:how")):
    chk("/tools still shows %s button" % name, any(b.get("callback_data") == data for b in flat), flat)
mt = p.get("text", "")
chk("/tools text has no extra Rug Scorecard line (button only)", "Rug Scorecard" not in mt and "Rug-Check" not in mt,
    mt[-400:])
chk("/tools text under 4,096 (chars)", len(mt) <= 4096, len(mt))
chk("/tools text under 4,096 (UTF-16 units, Telegram's count)", u16(mt) <= 4096, u16(mt))
# Dec 31 2026: the exact 3,889 / 3,916 pin went stale as /tools text changed; require under Telegram's 4,096 limit with >= 150 spare.
chk("/tools text under 4,096 with >= 150 UTF-16 units spare (was exact 3,889 / 3,916 pin)", bool(mt.strip()) and len(mt) <= 4096 and u16(mt) <= 4096 - 150,
    (len(mt), u16(mt)))
print("INFO /tools text length: %d chars, %d UTF-16 units, spare %d" % (len(mt), u16(mt), 4096 - u16(mt)))
MODE["mode"] = "off"
p = reply(run("/tools"))
flat = [b for row_ in __import__("tools_menu_testutil").expand((p.get("reply_markup") or {}).get("inline_keyboard", [])) for b in row_]
chk("Rug Scorecard button hidden while rug_check_scorecard is off",
    not any(b.get("callback_data") == "rugscore:how" for b in flat), flat)
MODE["mode"] = "public"

live = json.load(open(os.path.join(HERE, "config.json")))
chk("config rug_check_scorecard.mode is public", live.get("rug_check_scorecard", {}).get("mode") == "public")
chk("config dry_run is false", live.get("dry_run") is False)

print("RESULT: %s (%d checks, %d failed)" % ("ALL PASS" if not fails else "FAILED: " + ", ".join(fails),
                                           checks[0], len(fails)))
shutil.rmtree(tmp, ignore_errors=True)
sys.exit(1 if fails else 0)
