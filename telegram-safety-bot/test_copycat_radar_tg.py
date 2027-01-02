#!/usr/bin/env python3
"""Offline checks for /copycat /copycatradar (Copycat & Serial-Rugger Radar) inside bot.py.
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
tmp = tempfile.mkdtemp(prefix="copycat_tg_test_")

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
import copycat_radar_tg as CC  # noqa: E402
from ccradar import api  # noqa: E402

CC.SYNC = True
MODE = {"mode": "public", "user_cooldown_seconds": 20}
CC.cfg = lambda: dict(MODE)
SENT, LOGS, CALLS = [], [], []

PHRASE = "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about"
HEX_KEY = "0x4c0883a69102937d6231471b5dbb6204fe5129617082792ae468d01a3f362318"
JSON_KEY = "[" + ",".join(["7"] * 64) + "]"
B58_KEY = "5HueCGU8rMjxEXxiPuD5BDku4MkFqeZyd4dZ1jvhTVqvbTLvyTJ"
BONK = "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263"
CLONE = "BonkUg9t46HnxF4erZzmnB4Ae6oEcDS4V66zqUoUhwWY"
USDC = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
PAIR = "PairAddr1111111111111111111111111111111111"[:44]
NOW = int(time.time() * 1000)


def _pair(base_addr, sym, name, liq, vol, age_days, socials=False, pair_addr="p"):
    p = {"chainId": "solana", "pairAddress": pair_addr, "url": "https://dexscreener.com/solana/" + pair_addr,
         "baseToken": {"address": base_addr, "symbol": sym, "name": name},
         "quoteToken": {"address": USDC, "symbol": "USDC", "name": "USD Coin"},
         "liquidity": {"usd": liq}, "volume": {"h24": vol}, "pairCreatedAt": NOW - int(age_days * 86_400_000)}
    if socials:
        p["info"] = {"socials": [{"url": "https://x.com/bonk"}], "websites": [{"url": "https://bonkcoin.com"}]}
    return p


BONK_PAIRS = [_pair(BONK, "BONK", "Bonk", 1_290_000, 866_000, 1400, True),
              _pair(CLONE, "Bonk", "Bonk", 1_710_000, 0.79, 300)]
USDC_PAIRS = [_pair(USDC, "USDC", "USD Coin", 55_000_000, 7_700_000, 1500, True)]


def fake_fetch(url, timeout_ms=12000):
    CALLS.append(url)
    if "rugcheck" in url:
        mint = url.split("/tokens/")[1].split("/")[0]
        if mint == CLONE:
            return {"creator": "CreatorClone111", "score_normalised": 73, "freezeAuthority": "F",
                    "risks": [{"name": "Copycat token", "level": "danger", "description": "copy"}]}
        return {"creator": "CreatorOrig111", "score_normalised": 7, "risks": []}
    if "/pairs/solana/" in url:
        return {"pairs": [_pair(BONK, "BONK", "Bonk", 1_290_000, 866_000, 1400, True, PAIR)]}
    if "/tokens/" in url:
        mint = url.rsplit("/", 1)[1]
        if mint == BONK:
            return {"pairs": [BONK_PAIRS[0]]}
        if mint == USDC:
            return {"pairs": USDC_PAIRS}
        return {"pairs": []}
    if "search" in url:
        q = url.split("q=")[1].upper()
        if "BONK" in q:
            return {"pairs": BONK_PAIRS}
        if "USDC" in q:
            return {"pairs": USDC_PAIRS}
        return {"pairs": []}
    return {"pairs": []}


CC.FETCH_IMPL = fake_fetch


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


chk("bot imported copycat_radar_tg", getattr(bot, "copycat_radar_tg", None) is not None)

p = reply(run("/copycat", thread=55))
t = p.get("text", "")
chk("/copycat -> usage", "Copycat" in t and "/copycat <ticker>" in t, t[:300])
chk("/copycat usage label-safe", label_safe(t), t)
chk("/copycat replies in same topic", p.get("message_thread_id") == 55, p)
chk("/copycat replies to the asker", (p.get("reply_parameters") or {}).get("message_id") == mid[0], p)
chk("/copycat disables link previews", (p.get("link_preview_options") or {}).get("is_disabled") is True, p)
t = reply(run("/copycat@CostcopussycatCCAT_bot")).get("text", "")
chk("/copycat@bot -> usage", "Copycat" in t, t[:200])
t = reply(run("/copycatradar")).get("text", "")
chk("/copycatradar alias -> usage", "Copycat" in t, t[:200])
t = reply(run("/COPYCAT")).get("text", "")
chk("/COPYCAT uppercase -> usage", "Copycat" in t, t[:200])

t = any_text(run("/twins BONK"))
chk("/twins is not taken over by Copycat Radar", "Copycat & Serial-Rugger Radar" not in t, t[:200])
t = any_text(run("/walletradar"))
chk("/walletradar still Wallet Radar", "Copycat" not in t, t[:200])

CALLS.clear()
p = reply(run("/copycat BONK"))
t = p.get("text", "")
chk("/copycat BONK finds the lookalike", "lookalike" in t.lower() and CLONE in t and BONK in t, t[:600])
chk("/copycat BONK label-safe", label_safe(t), t[:300])
chk("/copycat BONK calls public APIs", len(CALLS) >= 2, CALLS)
chk("/copycat BONK under Telegram limit", u16(t) <= 4096, u16(t))

t = reply(run("/copycat $bonk")).get("text", "")
chk("/copycat $bonk works", CLONE in t, t[:300])

CALLS.clear()
t = reply(run("/copycat " + BONK)).get("text", "")
chk("/copycat <mint> works", BONK in t and CLONE in t, t[:400])

t = reply(run("/copycatradar https://solscan.io/token/" + BONK)).get("text", "")
chk("Solscan token link works", BONK in t and CLONE in t, t[:400])
t = reply(run("/copycat https://dexscreener.com/solana/" + BONK)).get("text", "")
chk("DexScreener token link works", BONK in t and CLONE in t, t[:400])
t = reply(run("/copycat dexscreener.com/solana/" + PAIR)).get("text", "")
chk("DexScreener pair link resolves to the token", BONK in t and "pair" in t.lower(), t[:500])
t = reply(run("/copycat https://dexscreener.com/ethereum/" + "0x" + "1" * 40)).get("text", "")
chk("non-Solana DexScreener link explained", "not a Solana" in t, t[:300])
t = reply(run("/copycat https://solscan.io/token/")).get("text", "")
chk("link without address explained", "couldn't find" in t, t[:300])

t = reply(run("/copycat USDC")).get("text", "")
chk("/copycat USDC clean original", "Likely original, no lookalikes" in t, t[:400])

CALLS.clear()
t = reply(run("/copycat demo serial")).get("text", "")
chk("demo serial fictional chain", "Fictional demo" in t and "Shared creator wallets" in t, t[:500])
chk("demo serial skips network", CALLS == [], CALLS)
t = reply(run("/copycat demo bonk")).get("text", "")
chk("demo bonk live scan", "(live demo)" in t and CLONE in t, t[:300])
t = reply(run("/copycat demo usdc")).get("text", "")
chk("demo usdc clean", "Likely original, no lookalikes" in t, t[:300])
t = reply(run("/copycat demo")).get("text", "")
chk("demo list", "demo serial" in t and "demo bonk" in t and "demo usdc" in t, t[:300])
t = reply(run("/copycat demo nope")).get("text", "")
chk("unknown demo shows demo list", "demo serial" in t, t[:300])

t = reply(run("/copycat ZZZNOSUCHTICKER")).get("text", "")
chk("no match -> clear message", "No Solana" in t or "No Solana pairs" in t, t[:300])
t = reply(run("/copycat DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB26O")).get("text", "")
chk("invalid mint-shaped input -> clear message", "valid Solana mint" in t, t[:300])


def failing_fetch(url, timeout_ms=12000):
    CALLS.append(url)
    raise api.ApiError("http", "Public lookup failed (500).", 500)


CC.FETCH_IMPL = failing_fetch
t = reply(run("/copycat BONK")).get("text", "")
chk("DexScreener down -> clear error", "could not finish" in t.lower() or "failed" in t.lower(), t[:300])
CC.FETCH_IMPL = fake_fetch

for cmdname in ("copycat", "copycatradar"):
    for secret, words in ((PHRASE, ["abandon"]), (HEX_KEY, [HEX_KEY[2:10]]), (JSON_KEY, ["7,7,7"]),
                          (B58_KEY, [B58_KEY[:12]]),
                          ("https://solscan.io/token/" + B58_KEY, [B58_KEY[:12]])):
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
            any(a == "WOULD_deleteMessage" and kw.get("why") == "copycat_secret_paste" for a, kw in LOGS)
            or any(c["method"] == "deleteMessage" for c in sent), LOGS[-3:])
        chk(tag + " not banned/moderated as something else",
            not any(c["method"] in ("banChatMember", "restrictChatMember") for c in sent),
            [(c["method"], c["why"]) for c in sent])
        stored = bot._recent_safe_text("/%s %s" % (cmdname, secret))
        chk(tag + " redacted before storing in recent log", not any(w in stored for w in words), stored[:80])
        stored2 = bot._recent_safe_text("/%s@CostcopussycatCCAT_bot %s" % (cmdname, secret))
        chk(tag + " redacted with @bot suffix too", not any(w in stored2 for w in words), stored2[:80])

chk("public mint kept in recent log (not treated as secret)",
    bot._recent_safe_text("/copycat " + BONK) == "/copycat " + BONK, bot._recent_safe_text("/copycat " + BONK))
chk("Solscan link kept in recent log",
    "solscan" in bot._recent_safe_text("/copycat https://solscan.io/token/" + BONK))
chk("ticker kept in recent log", bot._recent_safe_text("/copycat BONK") == "/copycat BONK")
chk("Link X-Ray log redaction still works", "abandon" not in bot._recent_safe_text("/linkxray " + PHRASE))
chk("Portfolio Scan log redaction still works", "abandon" not in bot._recent_safe_text("/portscan " + PHRASE))

for c in ("/copycat", "/copycatradar"):
    m = gmsg(c + " https://solscan.io/token/" + BONK, 5)
    chk("moderation lets %s <solscan link> through" % c, bot.classify(m) == (None, None), bot.classify(m))
    m = gmsg(c + " " + BONK, 5)
    chk("moderation lets %s <mint> through" % c, bot.classify(m) == (None, None), bot.classify(m))

MODE["mode"] = "off"
t = any_text(run("/copycat demo serial"))
chk("mode off -> not handled by Copycat Radar", "Fictional demo" not in t, t[:200])
MODE["mode"] = "admins"
t = any_text(run("/copycat demo serial", user=123456))
chk("admins mode -> non-admin not handled", "Fictional demo" not in t, t[:200])
t = reply(run("/copycat demo serial", user=ADMIN)).get("text", "")
chk("admins mode -> admin gets the tool", "Fictional demo" in t, t[:200])
MODE["mode"] = "public"

u = 991100
run("/copycat demo serial", user=u)
t = any_text(run("/copycat demo serial", user=u))
chk("per-user cooldown applies", "Fictional demo" not in t, t[:200])

cb_id = [0]


def tap(user, data):
    cb_id[0] += 1
    SENT.clear()
    bot.process(bot.load_state(), {"callback_query": {"id": "cb%d" % cb_id[0], "from": {"id": user, "first_name": "T"},
                                                      "data": data, "message": gmsg("/tools", user, 55)}})
    return list(SENT)


sent = tap(779401, "copycat:how")
t = reply(sent).get("text", "")
chk("menu tap -> Copycat Radar usage", "/copycat <ticker>" in t, t[:200] or [c["method"] for c in sent])
chk("menu tap answered", any(c["method"] == "answerCallbackQuery" for c in sent), [c["method"] for c in sent])
chk("menu tap reply in same topic", reply(sent).get("message_thread_id") == 55, reply(sent))
chk("menu tap offers copy button", any((b.get("copy_text") or {}).get("text") == "/copycat "
                                      for b in buttons(reply(sent))), buttons(reply(sent)))
MODE["mode"] = "off"
sent = tap(779402, "copycat:how")
chk("menu tap ignored while off", not reply(sent), [c["method"] for c in sent])
MODE["mode"] = "public"

p = reply(run("/tools"))
kb = __import__("tools_menu_testutil").expand((p.get("reply_markup") or {}).get("inline_keyboard", []))
flat = [b for row_ in kb for b in row_]
chk("/tools shows Copycat Radar button", any(b.get("callback_data") == "copycat:how" for b in flat), flat)
chk("/tools Copycat Radar button label",
    any(b.get("text") == "\U0001F46F Copycat Radar (/copycat)" for b in flat), [b.get("text") for b in flat])
for name, data in (("Link X-Ray", "linkxray:how"), ("Portfolio Rug Scan", "portscan:how"),
                   ("Rent Reclaim", "rentreclaim:how"), ("Crypto First-Aid", "firstaid:how"),
                   ("Sign Decoder", "signdecoder:how")):
    chk("/tools still shows %s button" % name, any(b.get("callback_data") == data for b in flat), flat)
mt = p.get("text", "")
chk("/tools text has no extra Copycat line (button only)", "Copycat" not in mt, mt[-400:])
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
chk("Copycat Radar button hidden while copycat_radar is off",
    not any(b.get("callback_data") == "copycat:how" for b in flat), flat)
MODE["mode"] = "public"

live = json.load(open(os.path.join(HERE, "config.json")))
chk("config copycat_radar.mode is public", live.get("copycat_radar", {}).get("mode") == "public")
chk("config dry_run is false", live.get("dry_run") is False)

print("RESULT: %s (%d checks, %d failed)" % ("ALL PASS" if not fails else "FAILED: " + ", ".join(fails),
                                           checks[0], len(fails)))
shutil.rmtree(tmp, ignore_errors=True)
sys.exit(1 if fails else 0)
