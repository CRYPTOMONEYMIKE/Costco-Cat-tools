#!/usr/bin/env python3
"""Offline checks for /copyaudit /whaleaudit (Copy-Trader Wallet Audit) inside bot.py.
Telegram API, Solana RPC and DexScreener mocked, DRY_RUN forced, temp state files. Nothing is posted."""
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
tmp = tempfile.mkdtemp(prefix="copyaudit_tg_test_")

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
import copy_audit_tg as CA  # noqa: E402
from caudit import net, presets, solana_scan as SS  # noqa: E402

CA.SYNC = True
MODE = {"mode": "public", "user_cooldown_seconds": 20}
CA.cfg = lambda: dict(MODE)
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
NOW = int(time.time())

SCENARIO = {"mode": "ok"}


def tb(mint, owner, amt):
    return {"mint": mint, "owner": owner, "uiTokenAmount": {"uiAmount": amt, "decimals": 5}}


def mk(keys_wallet, pre_sol, post_sol, pre_tb, post_tb, slot, bt):
    return {"slot": slot, "blockTime": bt, "meta": {"err": None, "fee": 5000, "preBalances": [pre_sol],
                                                    "postBalances": [post_sol], "preTokenBalances": pre_tb,
                                                    "postTokenBalances": post_tb},
            "transaction": {"message": {"accountKeys": [keys_wallet]}}}


TXS = {}
SIGS = []
for i in range(6):
    b, s = "buy%d" % i, "sell%d" % i
    qty = 1000 * (i + 1)
    TXS[b] = mk(JUP, 10_000_000_000, 9_000_000_000, [], [tb(BONK, JUP, qty)], 1000 + i * 100, NOW - 86400 * (12 - i) - 7200)
    TXS[s] = mk(JUP, 9_000_000_000, 9_000_000_000 + int((1.1 + 0.05 * i) * 1e9), [tb(BONK, JUP, qty)], [],
                1000 + i * 100 + 50, NOW - 86400 * (12 - i))
    SIGS += [{"signature": s, "slot": 1000 + i * 100 + 50, "blockTime": NOW - 86400 * (12 - i), "err": None},
             {"signature": b, "slot": 1000 + i * 100, "blockTime": NOW - 86400 * (12 - i) - 7200, "err": None}]


def fake_post(url, payload):
    CALLS.append(("rpc", payload["method"]))
    mode = SCENARIO["mode"]
    if mode == "rate":
        return net.HttpResult(429)
    if mode == "down":
        return net.HttpResult(0, error="network")
    if payload["method"] == "getSignaturesForAddress":
        if mode == "nosigs":
            return net.HttpResult(200, {"result": []})
        return net.HttpResult(200, {"result": SIGS})
    if payload["method"] == "getTransaction":
        return net.HttpResult(200, {"result": TXS.get(payload["params"][0])})
    return net.HttpResult(200, {"result": None})


def fake_get(url):
    CALLS.append(("dex", url.rsplit("/", 1)[1]))
    return net.HttpResult(200, {"pairs": [
        {"chainId": "solana", "baseToken": {"address": BONK, "symbol": "BONK", "name": "Bonk"},
         "quoteToken": {"address": WSOL, "symbol": "SOL"}, "priceUsd": "0.00002", "marketCap": 900000,
         "liquidity": {"usd": 50000}},
        {"chainId": "solana", "baseToken": {"address": WSOL, "symbol": "SOL"}, "quoteToken": {"address": USDC},
         "priceUsd": "200", "liquidity": {"usd": 9000000}}]})


SS.RPC_IMPL = fake_post
SS.SLEEP_IMPL = lambda ms: None
from caudit import dexscreener as DX  # noqa: E402
DX.GET_IMPL = fake_get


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


chk("bot imported copy_audit_tg", getattr(bot, "copy_audit_tg", None) is not None)

p = reply(run("/copyaudit", thread=55))
t = p.get("text", "")
chk("/copyaudit -> usage", "Copy-Trader Wallet Audit" in t and "/copyaudit <public wallet>" in t, t[:300])
chk("/copyaudit usage label-safe", label_safe(t), t)
chk("/copyaudit replies in same topic", p.get("message_thread_id") == 55, p)
chk("/copyaudit replies to the asker", (p.get("reply_parameters") or {}).get("message_id") == mid[0], p)
chk("/copyaudit disables link previews", (p.get("link_preview_options") or {}).get("is_disabled") is True, p)
t = reply(run("/copyaudit@CostcopussycatCCAT_bot")).get("text", "")
chk("/copyaudit@bot -> usage", "Copy-Trader Wallet Audit" in t, t[:200])
t = reply(run("/whaleaudit")).get("text", "")
chk("/whaleaudit alias -> usage", "Copy-Trader Wallet Audit" in t, t[:200])
t = reply(run("/COPYAUDIT")).get("text", "")
chk("/COPYAUDIT uppercase -> usage", "Copy-Trader Wallet Audit" in t, t[:200])

t = any_text(run("/copytrap " + JUP))
chk("/copytrap is not taken over by Copy-Trader Audit", "Copy-Trader Wallet Audit" not in t, t[:200])
t = any_text(run("/copycat demo serial"))
chk("/copycat still Copycat Radar", "Fictional demo" in t, t[:200])
t = any_text(run("/launchradar demo high"))
chk("/launchradar still Launch Radar", "WASHL" in t, t[:200])
t = any_text(run("/bubblexray demo bundle"))
chk("/bubblexray still Bubble X-Ray", "(offline demo)" in t, t[:200])

CALLS.clear()
p = reply(run("/copyaudit " + JUP))
t = p.get("text", "")
chk("/copyaudit <wallet> shows audit", "Copy-Trader Wallet Audit" in t and "Realized PnL:" in t, t[:800])
chk("/copyaudit <wallet> shows win rate, strip-out, flags, copy replay",
    all(x in t for x in ("Win rate:", "PnL without best trade:", "Trap flags:", "Copy replay", "simulated copy PnL")), t[:1500])
chk("/copyaudit <wallet> label-safe", label_safe(t), t[:300])
chk("/copyaudit <wallet> calls RPC", any(c[0] == "rpc" for c in CALLS), CALLS)
chk("/copyaudit <wallet> under Telegram limit", u16(t) <= 4096, u16(t))
chk("/copyaudit <wallet> has NFA", "NFA" in t and "Not affiliated with Costco Wholesale." in t, t[-200:])
chk("/copyaudit <wallet> shows short wallet", "JUP" in t and JUP not in t, t[:300])

t = reply(run("/whaleaudit https://solscan.io/account/" + JUP)).get("text", "")
chk("Solscan account link works", "Realized PnL:" in t, t[:400])
t = reply(run("/copyaudit https://explorer.solana.com/address/" + JUP)).get("text", "")
chk("Solana Explorer address link works", "Realized PnL:" in t, t[:400])
t = reply(run("/copyaudit solscan.io/account/" + JUP)).get("text", "")
chk("bare solscan link works", "Realized PnL:" in t, t[:400])
t = reply(run("/copyaudit https://solana.fm/address/" + JUP)).get("text", "")
chk("SolanaFM link works", "Realized PnL:" in t, t[:400])
_sent = run("/copyaudit https://solscan.io/tx/" + "5" * 80)
t = reply(_sent).get("text", "")
# Dec 31 2026 fix check M1: a /tx/ link whose value is not a real 64-byte signature now fails CLOSED in Group Scam Guard
chk("transaction link explained (or refused as key-shaped)", "transaction link" in t or "STOP" in t
    or "deleted your message" in any_text(_sent), (t or any_text(_sent))[:300])
t = reply(run("/copyaudit https://etherscan.io/address/0x" + "1" * 40)).get("text", "")
chk("unsupported link explained", "Solscan" in t, t[:300])
t = reply(run("/copyaudit " + JUP + " 7d 15s")).get("text", "")
chk("window + delay options applied", "Window: 7d" in t and "delay 15 seconds" in t, t[:900])
t = reply(run("/copyaudit " + JUP + " 30d")).get("text", "")
chk("window option applied", "Window: 30d" in t, t[:900])

CALLS.clear()
t = reply(run("/copyaudit demo trap")).get("text", "")
chk("demo trap -> exit-liquidity trap demo", "Exit-Liquidity Trap" in t and "DEMO" in t and "copiers" in t, t[:500])
chk("demo skips network", CALLS == [], CALLS)
t = reply(run("/copyaudit demo lottery")).get("text", "")
chk("demo lottery -> one lucky trade", "Lottery" in t and "-$14,000" in t, t[:500])
t = reply(run("/whaleaudit demo dump")).get("text", "")
chk("demo dump -> transferred tokens", "never bought" in t, t[:500])
t = reply(run("/copyaudit demo swing")).get("text", "")
chk("demo swing -> copyable", "looks copyable" in t, t[:500])
t = reply(run("/copyaudit demo lottery 7d")).get("text", "")
chk("demo with window option", "Window: 7d" in t, t[:900])
t = reply(run("/copyaudit demo")).get("text", "")
chk("demo list", all(x in t for x in ("demo trap", "demo lottery", "demo dump", "demo swing")), t[:500])
t = reply(run("/copyaudit demo nope")).get("text", "")
chk("unknown demo shows demo list", "demo trap" in t, t[:300])
CALLS.clear()
t = reply(run("/copyaudit " + presets.PRESETS[3]["address"])).get("text", "")
chk("preset address typed directly -> demo, no network", "Steady Swing Trader" in t and CALLS == [], (t[:200], CALLS))

t = reply(run("/copyaudit hello")).get("text", "")
chk("invalid input -> clear message", "does not look like a public Solana wallet" in t, t[:300])
t = reply(run("/copyaudit " + "2" * 32)).get("text", "")
chk("base58 but not 32 bytes -> clear message", "does not look like a public Solana wallet" in t, t[:200])
SCENARIO["mode"] = "nosigs"
t = reply(run("/copyaudit " + JUP)).get("text", "")
chk("no recent transactions -> clear message", "No recent transactions" in t, t[:300])
SCENARIO["mode"] = "rate"
t = reply(run("/copyaudit " + JUP)).get("text", "")
chk("rate limited -> clear error", "rate-limited" in t, t[:300])
SCENARIO["mode"] = "down"
t = reply(run("/copyaudit " + JUP)).get("text", "")
chk("RPC down -> clear error", "could not be reached" in t, t[:300])
SCENARIO["mode"] = "ok"

for cmdname in ("copyaudit", "whaleaudit"):
    for secret, words in ((PHRASE, ["abandon"]), (PHRASE24, ["abandon"]), (HEX_KEY, [HEX_KEY[2:10]]),
                          (JSON_KEY, ["7,7,7"]), (B58_KEY, [B58_KEY[:12]]),
                          ("https://solscan.io/account/" + B58_KEY, [B58_KEY[:12]]),
                          (",".join(PHRASE.split()), ["abandon,abandon"]),
                          ('{"secretKey":[' + ",".join(["9"] * 64) + "]}", ["9,9,9"]),
                          ("https://explorer.solana.com/address/" + USDC + " " + PHRASE, ["abandon"]),
                          ("xprv9s21ZrQH143K3QTDL4LXw2F7HEK3wJUD2nW2nRk4stbPy6cq3jPPqjiChkVvvNKmPGJxWUtg6LnF5kejMRNNU3TGtRBeJgk33yuGBxrMPHi", ["xprv9s21"])):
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
            any(a == "WOULD_deleteMessage" and kw.get("why") == "copyaudit_secret_paste" for a, kw in LOGS)
            or any(c["method"] == "deleteMessage" for c in sent), LOGS[-3:])
        chk(tag + " not banned/moderated as something else",
            not any(c["method"] in ("banChatMember", "restrictChatMember") for c in sent),
            [(c["method"], c["why"]) for c in sent])
        stored = bot._recent_safe_text("/%s %s" % (cmdname, secret))
        chk(tag + " redacted before storing in recent log", not any(w in stored for w in words), stored[:80])
        stored2 = bot._recent_safe_text("/%s@CostcopussycatCCAT_bot %s" % (cmdname, secret))
        chk(tag + " redacted with @bot suffix too", not any(w in stored2 for w in words), stored2[:80])

chk("public wallet kept in recent log (not treated as secret)",
    bot._recent_safe_text("/copyaudit " + JUP) == "/copyaudit " + JUP, bot._recent_safe_text("/copyaudit " + JUP))
chk("USDC address kept in recent log", bot._recent_safe_text("/copyaudit " + USDC) == "/copyaudit " + USDC)
chk("Solscan account link kept in recent log",
    bot._recent_safe_text("/copyaudit https://solscan.io/account/" + JUP) == "/copyaudit https://solscan.io/account/" + JUP,
    bot._recent_safe_text("/copyaudit https://solscan.io/account/" + JUP))
chk("explorer.solana.com link kept in recent log",
    "explorer.solana.com" in bot._recent_safe_text("/whaleaudit https://explorer.solana.com/address/" + USDC),
    bot._recent_safe_text("/whaleaudit https://explorer.solana.com/address/" + USDC))
chk("Launch Radar log redaction still works", "abandon" not in bot._recent_safe_text("/launchradar " + PHRASE))
chk("Bubble X-Ray log redaction still works", "abandon" not in bot._recent_safe_text("/bubblexray " + PHRASE))

for c in ("/copyaudit", "/whaleaudit"):
    for arg in ("https://solscan.io/account/" + JUP, JUP, "https://explorer.solana.com/address/" + USDC):
        m = gmsg(c + " " + arg, 5)
        chk("moderation lets %s %s through" % (c, arg[:30]), bot.classify(m) == (None, None), bot.classify(m))

MODE["mode"] = "off"
t = any_text(run("/copyaudit demo trap"))
chk("mode off -> not handled by Copy-Trader Audit", "Exit-Liquidity" not in t, t[:200])
MODE["mode"] = "admins"
t = any_text(run("/copyaudit demo trap", user=123456))
chk("admins mode -> non-admin not handled", "Exit-Liquidity" not in t, t[:200])
t = reply(run("/copyaudit demo trap", user=ADMIN)).get("text", "")
chk("admins mode -> admin gets the tool", "Exit-Liquidity" in t, t[:200])
MODE["mode"] = "public"

u = 991100
run("/copyaudit demo trap", user=u)
t = any_text(run("/copyaudit demo trap", user=u))
chk("per-user cooldown applies", "Exit-Liquidity" not in t, t[:200])

cb_id = [0]


def tap(user, data):
    cb_id[0] += 1
    SENT.clear()
    bot.process(bot.load_state(), {"callback_query": {"id": "cb%d" % cb_id[0], "from": {"id": user, "first_name": "T"},
                                                      "data": data, "message": gmsg("/tools", user, 55)}})
    return list(SENT)


sent = tap(779401, "copyaudit:how")
t = reply(sent).get("text", "")
chk("menu tap -> Copy-Trader Audit usage", "/copyaudit <public wallet>" in t, t[:200] or [c["method"] for c in sent])
chk("menu tap answered", any(c["method"] == "answerCallbackQuery" for c in sent), [c["method"] for c in sent])
chk("menu tap reply in same topic", reply(sent).get("message_thread_id") == 55, reply(sent))
chk("menu tap offers copy button", any((b.get("copy_text") or {}).get("text") == "/copyaudit "
                                      for b in buttons(reply(sent))), buttons(reply(sent)))
MODE["mode"] = "off"
sent = tap(779402, "copyaudit:how")
chk("menu tap ignored while off", not reply(sent), [c["method"] for c in sent])
MODE["mode"] = "public"

p = reply(run("/tools"))
kb = __import__("tools_menu_testutil").expand((p.get("reply_markup") or {}).get("inline_keyboard", []))
flat = [b for row_ in kb for b in row_]
chk("/tools shows Copy-Trader Audit button", any(b.get("callback_data") == "copyaudit:how" for b in flat), flat)
chk("/tools Copy-Trader Audit button label",
    any(b.get("text") == "\U0001F575\uFE0F Copy-Trader Audit (/copyaudit)" for b in flat), [b.get("text") for b in flat])
for name, data in (("Launch Radar", "launchradar:how"), ("Bubble X-Ray", "bubblexray:how"), ("Copycat Radar", "copycat:how"),
                   ("Link X-Ray", "linkxray:how"), ("Portfolio Rug Scan", "portscan:how"), ("Rent Reclaim", "rentreclaim:how"),
                   ("Crypto First-Aid", "firstaid:how"), ("Sign Decoder", "signdecoder:how")):
    chk("/tools still shows %s button" % name, any(b.get("callback_data") == data for b in flat), flat)
mt = p.get("text", "")
chk("/tools text has no extra Copy-Trader Audit line (button only)", "Copy-Trader" not in mt, mt[-400:])
chk("/tools text under 4,096 (chars)", len(mt) <= 4096, len(mt))
chk("/tools text under 4,096 (UTF-16 units, Telegram's count)", u16(mt) <= 4096, u16(mt))
chk("/tools text cleanly under limit (>= 150 UTF-16 units spare, <= 3,916)", u16(mt) <= 3916, u16(mt))
# Dec 29 2026: /tools now opens with category buttons, so the old fixed length no longer applies.
chk("/tools opens with the category menu", all(str(b.get("callback_data") or "").startswith("tools:cat:") for row_ in (p.get("reply_markup") or {}).get("inline_keyboard", []) for b in row_),
    (p.get("reply_markup") or {}).get("inline_keyboard"))
chk("/tools text is shorter than the old flat menu and under the limit", u16(mt) <= 3916,
    (len(mt), u16(mt)))
print("INFO /tools text length: %d chars, %d UTF-16 units, spare %d" % (len(mt), u16(mt), 4096 - u16(mt)))
MODE["mode"] = "off"
p = reply(run("/tools"))
flat = [b for row_ in __import__("tools_menu_testutil").expand((p.get("reply_markup") or {}).get("inline_keyboard", [])) for b in row_]
chk("Copy-Trader Audit button hidden while copy_audit is off",
    not any(b.get("callback_data") == "copyaudit:how" for b in flat), flat)
MODE["mode"] = "public"

live = json.load(open(os.path.join(HERE, "config.json")))
chk("config copy_audit.mode is public", live.get("copy_audit", {}).get("mode") == "public")
chk("config dry_run is false", live.get("dry_run") is False)

print("RESULT: %s (%d checks, %d failed)" % ("ALL PASS" if not fails else "FAILED: " + ", ".join(fails),
                                           checks[0], len(fails)))
shutil.rmtree(tmp, ignore_errors=True)
sys.exit(1 if fails else 0)
