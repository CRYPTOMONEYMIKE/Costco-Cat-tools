#!/usr/bin/env python3
"""Offline checks for /giftcheck /boughtor (Bought or Gifted Check) inside bot.py.
Telegram API mocked, DRY_RUN forced, temp state files. Nothing is posted. Live lookups are read-only."""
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
tmp = tempfile.mkdtemp(prefix="gift_check_tg_test_")
SC = os.environ.get("GIFT_CHECK_DIR") or "/workspace/tools/gift-check"
sys.path.insert(0, SC)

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
import gift_check_tg as GC_TG  # noqa: E402

GC_TG.SYNC = True
MODE = {"mode": "public", "user_cooldown_seconds": 0}
GC_TG.cfg = lambda: dict(MODE)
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


def label_safe(t):
    return not re.search(r"@[A-Za-z0-9_]", t) and "http" not in t and "NFA" in t


def u16(s):
    return len(s.encode("utf-16-le")) // 2


chk("bot imported gift_check_tg", getattr(bot, "gift_check_tg", None) is not None)

t = reply(run("/giftcheck")).get("text", "")
chk("/giftcheck alone -> usage", "Bought or Gifted Check" in t and "/giftcheck demo bought" in t, t[:300])
t = reply(run("/boughtor")).get("text", "")
chk("/boughtor alias -> usage", "Bought or Gifted Check" in t and "Alias: /boughtor" in t, t[:300])
t = reply(run("/giftcheck@CostcopussycatCCAT_bot")).get("text", "")
chk("/giftcheck@bot -> usage", "Bought or Gifted Check" in t, t[:200])

t = reply(run("/giftcheck demo")).get("text", "")
chk("/giftcheck demo -> demo list", all(x in t for x in ("demo bought", "demo gifted", "demo devgift", "demo spam", "demo partial")), t)
for arg, want in (("demo bought", "MOSTLY BOUGHT"), ("demo gifted", "SOME GIFTS"),
                  ("demo devgift", "GIFTED BY THE CREATOR"), ("demo spam", "ONLY JUNK GIFTS"),
                  ("demo partial", "could not be checked")):
    p = reply(run("/giftcheck " + arg))
    t = p.get("text", "")
    chk("/giftcheck %s -> %s" % (arg, want), "DEMO" in t and want in t and label_safe(t) and u16(t) <= 4096, t[:400])
    chk("/giftcheck %s read-only + NFA" % arg, "Read-only" in t and "NFA" in t and "Not a buy or sell signal" in t, t[-300:])
t = reply(run("/boughtor demo devgift")).get("text", "")
chk("alias demo devgift", "DEMO" in t and "GIFTED BY THE CREATOR" in t, t[:200])
t = reply(run("/giftcheck demo-gifted")).get("text", "")
chk("dash demo gifted", "DEMO" in t and "SOME GIFTS" in t, t[:200])
t = reply(run("/giftcheck demo nope")).get("text", "")
chk("unknown demo -> demo list", "demo bought" in t, t[:200])

t = reply(run("/giftcheck not-an-address")).get("text", "")
chk("invalid input -> friendly message", "not a Solana wallet address" in t and "MOSTLY BOUGHT" not in t, t[:300])
t = reply(run("/giftcheck https://example.com/claim")).get("text", "")
chk("unknown link -> friendly message", "not a Solana wallet address" in t, t[:300])
t = reply(run("/giftcheck https://solscan.io/token/5gXkGQd3oEagc7gkRi2m19gpn9zNnkJyxqu5k2w6pump")).get("text", "")
chk("token link alone -> asks for a wallet", "points at a coin, not a wallet" in t, t[:300])

src = open(os.path.join(HERE, "bot.py"), encoding="utf-8").read()
chk("GIFT_CHECK regex present once", src.count("GIFT_CHECK_CMD_RE = re.compile") == 1)
chk("HIJACK regex still present once", src.count("HIJACK_CMD_RE = re.compile") == 1)
chk("SWEEPER regex still present once", src.count("SWEEPER_CMD_RE = re.compile") == 1)
for other in ("hijack_check_tg", "sweeper_check_tg", "entry_map_tg", "pnl_helper_tg", "same_dev_tg", "excess_rent_tg",
              "crypto_first_aid_tg", "safety_hub_tg"):
    mod = __import__(other) if os.path.exists(os.path.join(HERE, other + ".py")) else None
    if mod is not None and hasattr(mod, "handles"):
        chk("%s does not claim /giftcheck or /boughtor" % other,
            not mod.handles("giftcheck") and not mod.handles("boughtor"))
chk("pair check claims only its commands", GC_TG.handles("giftcheck") and GC_TG.handles("boughtor")
    and not GC_TG.handles("liqdrain") and not GC_TG.handles("lpwatch") and not GC_TG.handles("hijackcheck") and not GC_TG.handles("sweepcheck") and not GC_TG.handles("gradcheck"))
t = any_text(run("/hijackcheck demo clean"))
chk("/hijackcheck still Token-Account Hijack Check", "Token-Account Hijack Check" in t and "Bought or Gifted Check" not in t, t[:300])
t = any_text(run("/sweepcheck demo clean"))
chk("/sweepcheck still Sweeper-Bot Detector", "Sweeper-Bot Detector" in t and "Bought or Gifted Check" not in t, t[:300])
t = any_text(run("/entrymap demo organic"))
chk("/entrymap still Holder Entry Map", "Holder Entry Map" in t and "Bought or Gifted Check" not in t, t[:200])

SEED = " ".join(["abandon"] * 11 + ["about"])
kp = base64.b64encode(bytes(range(64))).decode()
plus = None
for i in range(2000):
    cand = base64.b64encode(bytes([(i * 7 + j * 13) % 256 for j in range(64)])).decode()
    if "+" in cand and "/" in cand:
        plus = cand
        break
secrets = [SEED, ",".join(SEED.split()), kp, "a3" * 32,
           "https://solscan.io/account/" + kp.replace("+", "%2B"),
           "https://solscan.io/token/" + plus, "https://solscan.io/token/" + plus.replace("+", "%2B"),
           "https://solscan.io/token/" + plus.replace("/", "%2F")]
for s in secrets:
    LOGS.clear()
    sent = run("/giftcheck " + s)
    t = any_text(sent)
    chk("secret refused: %s..." % s[:14], "STOP" in t and "seed phrase or private key" in t, t[:200])
    chk("secret not echoed: %s..." % s[:14], s[:20] not in t and SEED not in t, t[:200])
    chk("secret: delete attempted: %s..." % s[:14],
        any(a == "WOULD_deleteMessage" and kw.get("why") == "gift_check_secret_paste" for a, kw in LOGS)
        or any(c["method"] == "deleteMessage" for c in sent), LOGS[-5:])
    red = GC_TG.redact_for_log("/giftcheck " + s)
    chk("secret redacted for log: %s..." % s[:14], red == "/giftcheck [redacted potential secret]", red)
recent = bot.RECENT_PATH
if os.path.exists(recent):
    blob = open(recent, encoding="utf-8").read()
    chk("recent.jsonl has no seed phrase", SEED not in blob)
    chk("recent.jsonl has no base64 keypair", kp not in blob)
    chk("recent.jsonl has no plus keypair", plus not in blob)
    chk("recent.jsonl has no hex key", "a3" * 32 not in blob)
else:
    chk("recent.jsonl exists for secret check", False, recent)
MINT = "DfitXCXLbaNx9QKv7LNtmrEJLJUypYtGgod1jN1F12PP"
ONCURVE = os.environ.get("SELL_PRESSURE_ONCURVE") or "GqsebcABYibztkTQVth9rfXZqiZmMfgk1h4X6zy5pump"
chk("public mint is not a secret", not GC_TG.is_secret(MINT))
chk("dexscreener link is not a secret", not GC_TG.is_secret("https://dexscreener.com/solana/" + MINT))
chk("redact leaves public mint alone", GC_TG.redact_for_log("/boughtor " + MINT) == "/boughtor " + MINT)
chk("redact ignores other commands", GC_TG.redact_for_log("/entrymap " + SEED) is None)
chk("alias secret redacted", GC_TG.redact_for_log("/boughtor " + SEED) == "/boughtor [redacted potential secret]")

MODE["mode"] = "admins"
t = any_text(run("/giftcheck demo bought"))
chk("admins mode: normal member ignored", "Bought or Gifted Check" not in t, t[:200])
t = any_text(run("/giftcheck demo bought", user=ADMIN))
chk("admins mode: admin answered", "DEMO" in t, t[:200])
MODE["mode"] = "off"
t = any_text(run("/giftcheck demo bought", user=ADMIN))
chk("off mode: /giftcheck not answered by Bought or Gifted Check", "Bought or Gifted Check" not in t, t[:200])


def tap(user, data):
    SENT.clear()
    bot.process(bot.load_state(), {"callback_query": {
        "id": "cbq%d" % mid[0], "from": {"id": user, "first_name": "Tester", "is_bot": False},
        "data": data, "message": gmsg("/tools", user, 55)}})
    return list(SENT)


sent = tap(779302, "giftcheck:how")
chk("menu tap ignored while off", "Bought or Gifted Check" not in any_text(sent), [c["method"] for c in sent])
MODE["mode"] = "public"
uid[0] += 1
sent = tap(uid[0], "giftcheck:how")
chk("menu tap -> usage", "Bought or Gifted Check" in any_text(sent) and "/giftcheck" in any_text(sent), any_text(sent)[:200])
chk("menu tap acknowledged", any(c["method"] == "answerCallbackQuery" for c in sent), [c["method"] for c in sent])

p = reply(run("/tools"))
kb = __import__("tools_menu_testutil").expand((p.get("reply_markup") or {}).get("inline_keyboard", []))
flat = [b for row_ in kb for b in row_]
chk("/tools shows Bought or Gifted Check button", any(b.get("callback_data") == "giftcheck:how" for b in flat), flat)
chk("/tools Bought or Gifted Check button label",
    any(b.get("text") == "\U0001F381 Bought or Gifted? (/giftcheck)" for b in flat), flat)
for name, data in (("Liquidity Drain Watch", "lpwatch:how"), ("Token Hijack Check", "hijackcheck:how"), ("Sweeper Check", "sweepcheck:how"),
                   ("Graduation Health Check", "gradcheck:how"), ("Holder Entry Map", "entrymap:how"), ("Year-End PnL", "taxpnl:how"), ("Same-Dev", "samedev:how"),
                   ("Excess Rent", "excessrent:how"), ("Real Pool Check", "paircheck:how"), ("Sell Pressure", "sellpressure:how")):
    chk("/tools still shows %s button" % name, any(b.get("callback_data") == data for b in flat),
        [b.get("callback_data") for b in flat])
mt = p.get("text", "")
chk("/tools text has no extra gift-check line (button only)", "Sell Pressure" not in mt and "giftcheck" not in mt, mt[-700:])
chk("/tools text was not lengthened (button only)", len(mt) <= 3889 and u16(mt) <= 3916,
    (len(mt), u16(mt)))
print("INFO /tools text length: %d chars, %d UTF-16 units, spare %d" % (len(mt), u16(mt), 4096 - u16(mt)))
MODE["mode"] = "off"
p = reply(run("/tools"))
flat = [b for row_ in __import__("tools_menu_testutil").expand((p.get("reply_markup") or {}).get("inline_keyboard", [])) for b in row_]
chk("Bought or Gifted Check button hidden while gift_check is off",
    not any(b.get("callback_data") == "giftcheck:how" for b in flat), flat)
MODE["mode"] = "public"

t = reply(run("/help")).get("text", "")
chk("/help still answered", bool(t), t[:100])
live = json.load(open(os.path.join(HERE, "config.json")))
chk("config gift_check.mode is public", live.get("gift_check", {}).get("mode") == "public")
chk("config grad_check.mode is public", live.get("grad_check", {}).get("mode") == "public")
chk("config lp_watch.mode is public", live.get("lp_watch", {}).get("mode") == "public")
chk("config hijack_check.mode is public", live.get("hijack_check", {}).get("mode") == "public")
chk("config dry_run is false", live.get("dry_run") is False)

if os.environ.get("GIFT_CHECK_LIVE") == "1":
    VERDICTS = ("MOSTLY BOUGHT", "SOME GIFTS", "GIFTED BY THE CREATOR", "ONLY JUNK GIFTS", "EXCHANGE WALLET")
    for label, arg in (("DY9R", "DY9RKPbpY3Ygt5NqyUGeyWMAzcSyHDBUnWnx5MsBzj5G"),
                       ("7yDM", "7yDMgrdZaFGegFBEeA6iRjKQPW1N8z9rFhwZv1pFZ4h9"),
                       ("link", "https://solscan.io/account/A3NtZQsG7LnL6iAsCBHvsYWS84KmsYY2hHNDqRaU9jr8"),
                       ("single bought", "7yDMgrdZaFGegFBEeA6iRjKQPW1N8z9rFhwZv1pFZ4h9 7aSRFYVupn5cS5ebNSnNf9PoJY94RbXje3hV6uzppump"),
                       ("single creator gift", "7yDMgrdZaFGegFBEeA6iRjKQPW1N8z9rFhwZv1pFZ4h9 9TKbd3VFaMSXsEAicD9JVQWpWwAoLi4fSgWmZL2cpump"),
                       ("guard-flagged pair", "BKEwouDHZtT3X2JxDxQJKtcJHBXSS5CAzBhyK2rwAyan XspzcW1PRtgf6Wj92HCiZdjzKCyFekVD8P5Ueh3dRMX")):
        t0 = time.time()
        t = reply(run("/giftcheck " + arg)).get("text", "")
        dt = time.time() - t0
        ok = "Bought or Gifted Check" in t and "COULD NOT CHECK" not in t and "STOP" not in t and (
            any(v in t for v in VERDICTS) or "BOUGHT." in t or "GIFTED" in t)
        chk("live %s lookup answered" % label, ok, t[:400])
        chk("live %s reply label-safe and short" % label, label_safe(t) and u16(t) <= 4096, (u16(t), t[:200]))
        chk("live %s under 45 s" % label, dt < 45, dt)
        print("INFO live %s %.1fs: %s" % (label, dt, t.split(chr(10))[2][:220] if t.count(chr(10)) >= 2 else t[:220]))
    t = reply(run("/paircheck demo single")).get("text", "")
    chk("/paircheck still Real Pool / Side-Pool Check", "Real Pool / Side-Pool Check" in t and "ONE CLEAR MAIN POOL" in t, t[:200])
    t = reply(run("/sellpressure demo")).get("text", "")
    chk("/sellpressure still Sell Pressure Check", "Sell Pressure Check" in t, t[:200])
    t = reply(run("/gradcheck demo dumped")).get("text", "")
    chk("/gradcheck still Graduation Health Check", "Graduation Health Check" in t and "GRADUATED AND DUMPED" in t, t[:200])
    t = reply(run("/lpwatch demo steady")).get("text", "")
    chk("/lpwatch still Liquidity Drain Watch", "Liquidity Drain Watch" in t, t[:200])

print("RESULT: %s (%d checks, %d failed)" % ("ALL PASS" if not fails else "FAILED: " + ", ".join(fails),
                                           checks[0], len(fails)))
shutil.rmtree(tmp, ignore_errors=True)
sys.exit(1 if fails else 0)
