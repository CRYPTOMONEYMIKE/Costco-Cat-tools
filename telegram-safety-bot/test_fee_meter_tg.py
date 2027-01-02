#!/usr/bin/env python3
"""Offline checks for /feemeter (Fee Meter in chat) inside bot.py.
Telegram API mocked, DRY_RUN forced, temp state files, DexScreener replaced by a fake. Nothing is posted."""
import json
import os
import shutil
import sys
import tempfile
import time

os.environ["DRY_RUN"] = "1"
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
tmp = tempfile.mkdtemp(prefix="feemeter_tg_test_")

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
import fee_meter_tg as FM  # noqa: E402
from fmeter import solprice  # noqa: E402

FM.SYNC = True
MODE = {"mode": "public", "user_cooldown_seconds": 10}
FM.cfg = lambda: dict(MODE)
SENT, LOGS = [], []
NET = {"calls": 0, "price": "150"}


def fake_transport(url, timeout=7):
    NET["calls"] += 1
    if url != solprice.DEXSCREENER_SOL_URL:
        raise AssertionError("unexpected URL " + url)
    if NET["price"] is None:
        return 503, None
    return 200, {"pairs": [{"chainId": "solana", "priceUsd": NET["price"], "liquidity": {"usd": 9e6},
                            "baseToken": {"symbol": "SOL"}, "quoteToken": {"symbol": "USDC"}}]}


FM.TRANSPORT = fake_transport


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
uid = [993000]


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
    solprice._cache["price"] = None
    bot.process(bot.load_state(), {"message": gmsg(text, user, thread)})
    return list(SENT)


def reply(sent):
    s = [c for c in sent if c["method"] == "sendMessage" and str(c["why"]).startswith("command:/")]
    return s[-1]["params"] if s else {}


def any_text(sent):
    return " | ".join(c["params"].get("text", "") for c in sent if c["method"] == "sendMessage")


def urls(p):
    return [b.get("url") for row in __import__("tools_menu_testutil").expand((p.get("reply_markup") or {}).get("inline_keyboard", [])) for b in row if b.get("url")]


def label_safe(t):
    import re
    return not re.search(r"@[A-Za-z0-9_]", t) and "http" not in t and "Not financial advice" in t


def u16(s):
    return len(s.encode("utf-16-le")) // 2


p = reply(run("/feemeter", thread=55))
t = p.get("text", "")
chk("/feemeter -> in-chat how to use", "Fee Meter" in t and "/feemeter small-bag" in t and "Swap Fee Comparator" not in t, t[:300])
chk("/feemeter label-safe", label_safe(t), t)
chk("/feemeter replies in same topic", p.get("message_thread_id") == 55, p)
chk("/feemeter replies to the asker", (p.get("reply_parameters") or {}).get("message_id") == mid[0], p)
chk("/feemeter keeps the web app as one optional URL button", urls(p) == ["https://fee-meter.apps.grok.bot"], urls(p))
t = reply(run("/feemeter@CostcopussycatCCAT_bot")).get("text", "")
chk("/feemeter@bot -> how to use", "/feemeter small-bag" in t, t[:200])

for preset, title, venue in (("small-bag", "Small-Bag Memecoin Scalper", "Solana Trading Bots"),
                             ("casual", "Casual Weekly Swapper", "Phantom In-Wallet Swap"),
                             ("degen", "Active Degen Trencher", "Solana Trading Bots")):
    p = reply(run("/feemeter " + preset))
    t = p.get("text", "")
    chk("/feemeter %s -> approved example" % preset, title in t and ("Where you swap today: " + venue) in t
        and "Side-by-side" in t, t[:400])
    chk("/feemeter %s uses live SOL price" % preset, "live from DexScreener" in t and "$150.00" in t, t[:600])
    chk("/feemeter %s label-safe" % preset, label_safe(t), t)
    chk("/feemeter %s under 4096 UTF-16" % preset, u16(t) <= 4096, u16(t))

t = reply(run("/feemeter small-bag")).get("text", "")
chk("small-bag headline matches approved v2 wording", "Trading $25.00 per swap 5 times a day on a 1% bot + 0.002 SOL Jito tip quietly costs you" in t
    and "switching to Jupiter direct" in t, t[:300])
chk("small-bag ranks Jupiter first", "#1 Jupiter Direct" in t, t)

p = reply(run("/feemeter 250 4/week phantom"))
t = p.get("text", "")
chk("custom numbers + weekly + venue", "4 times a week" in t and "Where you swap today: Phantom In-Wallet Swap" in t, t[:400])
p = reply(run("/feemeter 25 5 bots sol=100"))
t = p.get("text", "")
chk("typed SOL price used", "the SOL price you typed" in t and "$100.00" in t, t[:600])
before = NET["calls"]
solprice._cache["price"] = None
FM.build("25 5 bots sol=100")
chk("typed SOL price makes no network call", NET["calls"] == before, NET["calls"] - before)

NET["price"] = None
t = reply(run("/feemeter casual")).get("text", "")
chk("quote failure -> v2 fallback $59.06", "fallback" in t and "$59.06" in t, t[:600])
NET["price"] = "150"

t = reply(run("/feemeter 1 1 custom cslip=80")).get("text", "")
chk("unrecoverable round trip -> 'Fees >= trade' (v2 must-fix)", "Fees >= trade" in t, t[:800])
t = reply(run("/feemeter 100 1 day phantom")).get("text", "")
chk("singular '1 time a day' (v2 nice-to-have)", "1 time a day" in t and "1 times" not in t, t[:300])

t = reply(run("/feemeter 25")).get("text", "")
chk("missing trade count -> friendly hint", "Add how many trades" in t, t[:300])
t = reply(run("/feemeter blah")).get("text", "")
chk("unknown input -> friendly hint", "didn't understand" in t, t[:300])

SEED = " ".join(["abandon", "ability", "able", "about", "above", "absent", "absorb", "abstract",
                 "absurd", "abuse", "access", "accident"])  # fixture words, not a real wallet
secrets = {
    "12-word seed": SEED,
    "24-word seed": SEED + " account accuse achieve acid acoustic acquire across act action actor actress actual",
    "numbered seed": " ".join("%d. %s" % (i + 1, w) for i, w in enumerate(SEED.split())),
    "numbered seed with dashes": " ".join("%d- %s" % (i + 1, w) for i, w in enumerate(SEED.split())),
    "seed with leading prose": "my seed phrase is " + SEED,
    "hex private key": "a" * 64,
    "0x hex seed": "0x" + "b" * 64,
    "PEM private key": "-" * 5 + "BEGIN PRIVATE KEY" + "-" * 5 + " MIIEvQIBADANBg " + "-" * 5 + "END PRIVATE KEY" + "-" * 5,
    "xprv": "xprv9s21ZrQH143K3QTDL4LXw2F7HEK3wJUD2nW2nRk4stbPy6cq3jPPqjiChkVvvNKmPGJxWUtg6LnF5kejMRNNU3TGtRBeJgk33yuGBxrMPHi",
    "JSON byte array": json.dumps(list(range(64))),
    "JSON secretKey object": json.dumps({"secretKey": [7] * 64}),
}
for label, secret in secrets.items():
    before = NET["calls"]
    LOGS.clear()
    solprice._cache["price"] = None
    sent = run("/feemeter " + secret)
    t = any_text(sent)
    tag = "/feemeter " + label
    chk(tag + " -> STOP refusal", "STOP" in t, t[:200] or [c["method"] for c in sent])
    words = [w for w in secret.replace(",", " ").split() if len(w) >= 8]
    chk(tag + " never echoed", not any(w in t for w in words), t[:200])
    chk(tag + " never logged", not any(w in json.dumps(LOGS, default=str) for w in words))
    chk(tag + " no network call", NET["calls"] == before, NET["calls"] - before)
    chk(tag + " refusal not a reply quoting the paste", (reply(sent).get("reply_parameters") or {}).get("message_id") is None,
        reply(sent))
    chk(tag + " delete attempted or logged in dry run",
        any(a == "WOULD_deleteMessage" and kw.get("why") == "feemeter_secret_paste" for a, kw in LOGS)
        or any(c["method"] == "deleteMessage" for c in sent), LOGS[-3:])
    chk(tag + " not banned/moderated as something else", not any(c["method"] == "banChatMember" for c in sent))
    stored = bot._recent_safe_text("/feemeter " + secret)
    chk(tag + " redacted before storing in recent log", not any(w in stored for w in words), stored[:80])
    stored2 = bot._recent_safe_text("/feemeter@CostcopussycatCCAT_bot " + secret)
    chk(tag + " redacted with @bot suffix too", not any(w in stored2 for w in words), stored2[:80])

chk("normal /feemeter text kept in recent log", bot._recent_safe_text("/feemeter 25 5 bots") == "/feemeter 25 5 bots")
chk("other commands' log text unchanged by Fee Meter hook", bot._recent_safe_text("/sandwichcheck demo clean") == "/sandwichcheck demo clean")
chk("Sandwich Check log redaction still works", "abandon" not in bot._recent_safe_text("/sandwichcheck " + SEED))

u = 558002
run("/feemeter casual", user=u)
sent = run("/feemeter " + SEED, user=u)
chk("secret during per-user cooldown still gets STOP", "STOP" in any_text(sent), any_text(sent)[:200])
u3 = 558003
run("/feemeter casual", user=u3)
sent = run("/feemeter degen", user=u3)
chk("per-user cooldown applies to repeat checks", "Fee Meter" not in any_text(sent), any_text(sent)[:200])

t = any_text(run("/fees"))
chk("/fees still the older gas / creator fee command", "Fee Meter" not in t, t[:200])
t = any_text(run("/feetrail"))
chk("/feetrail still answered by Fee Trail", "Fee Meter" not in t, t[:200])

MODE["mode"] = "off"
p = reply(run("/feemeter"))
chk("mode off -> old web-link shortcut", "Swap Fee Comparator" in p.get("text", "") and urls(p) == ["https://fee-meter.apps.grok.bot"],
    (p.get("text", "")[:200], urls(p)))
MODE["mode"] = "admins"
p = reply(run("/feemeter", user=123456))
chk("admins mode -> non-admin gets old web-link shortcut", "Swap Fee Comparator" in p.get("text", ""), p.get("text", "")[:200])
t = reply(run("/feemeter", user=ADMIN)).get("text", "")
chk("admins mode -> admin gets in-chat tool", "/feemeter small-bag" in t, t[:200])
MODE["mode"] = "public"

cb_id = [0]


def tap(user, data="feemeter:how"):
    cb_id[0] += 1
    SENT.clear()
    bot.process(bot.load_state(), {"callback_query": {"id": "cb%d" % cb_id[0], "from": {"id": user, "first_name": "T"},
                                   "data": data, "message": gmsg("/tools", user, 55)}})
    return list(SENT)


sent = tap(779002)
t = reply(sent).get("text", "")
chk("menu tap -> how to use", "/feemeter small-bag" in t, t[:200] or [c["method"] for c in sent])
chk("menu tap answered", any(c["method"] == "answerCallbackQuery" for c in sent), [c["method"] for c in sent])
chk("menu tap reply in same topic", reply(sent).get("message_thread_id") == 55, reply(sent))
chk("menu tap offers copy button + web app", any(b.get("copy_text") for row in (reply(sent).get("reply_markup") or {}).get("inline_keyboard", []) for b in row)
    and "https://fee-meter.apps.grok.bot" in urls(reply(sent)), reply(sent).get("reply_markup"))

p = reply(run("/tools"))
kb = __import__("tools_menu_testutil").expand((p.get("reply_markup") or {}).get("inline_keyboard", []))
flat = [b for row in kb for b in row]
chk("/tools shows Fee Meter in-chat button", any(b.get("callback_data") == "feemeter:how" for b in flat), flat)
chk("/tools keeps the Fee Meter web button", any(b.get("url") == "https://fee-meter.apps.grok.bot" for b in flat), flat)
for name, data in (("Sandwich Check", "sandwichcheck:how"), ("Unlock Watch", "unlockwatch:how"),
                   ("Nonce Guard", "nonceguard:how"), ("Exit Ladder", "exitladder:how")):
    if data == "nonceguard:how":   # Dec 31 2026: Nonce Guard button shows only while nonce_guard is public (off live)
        _ng_public = json.load(open(os.path.join(HERE, "config.json"))).get("nonce_guard", {}).get("mode") == "public"
        _has = any(b.get("callback_data") == data for b in flat)
        chk("/tools still shows Nonce Guard button (only while nonce_guard is public)", (not _ng_public) or _has, (_ng_public, flat))
        chk("/tools hides Nonce Guard button while nonce_guard is not public", _ng_public or not _has, (_ng_public, flat))
        continue
    chk("/tools still shows %s button" % name, any(b.get("callback_data") == data for b in flat), flat)
web = [b.get("url") for b in flat if b.get("url")]
chk("/tools still has the 6 web tool buttons", len(web) == 6, web)
mt = p.get("text", "")
chk("/tools text has no extra Fee Meter line (button only)", "Fee Meter in chat" not in mt, mt[-700:])
chk("/tools text under 4,096 (chars)", len(mt) <= 4096, len(mt))
chk("/tools text under 4,096 (UTF-16 units, Telegram's count)", u16(mt) <= 4096, u16(mt))
chk("/tools text cleanly under limit (>= 150 UTF-16 units spare, <= 3,916)", u16(mt) <= 3916, u16(mt))
chk("/tools header keeps the seed-phrase warning", "never share your seed phrase" in mt, mt[:300])
print("INFO /tools text length: %d chars, %d UTF-16 units, spare %d" % (len(mt), u16(mt), 4096 - u16(mt)))
MODE["mode"] = "off"
p = reply(run("/tools"))
flat = [b for row in __import__("tools_menu_testutil").expand((p.get("reply_markup") or {}).get("inline_keyboard", [])) for b in row]
chk("in-chat button hidden while fee_meter is off", not any(b.get("callback_data") == "feemeter:how" for b in flat), flat)
MODE["mode"] = "public"

t = reply(run("/help")).get("text", "")
chk("/help still answered", bool(t), t[:100])
live = json.load(open(os.path.join(HERE, "config.json")))
chk("live config fee_meter.mode is public", live.get("fee_meter", {}).get("mode") == "public")
chk("live config dry_run is false", live.get("dry_run") is False)

print("RESULT: %s (%d checks, %d failed)" % ("ALL PASS" if not fails else "FAILED: " + ", ".join(fails),
                                           checks[0], len(fails)))
shutil.rmtree(tmp, ignore_errors=True)
sys.exit(1 if fails else 0)
