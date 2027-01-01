#!/usr/bin/env python3
"""Offline checks for /sellpressure /bigsells (Sell Pressure Check) inside bot.py.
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
tmp = tempfile.mkdtemp(prefix="sell_pressure_tg_test_")
SC = os.environ.get("SELL_PRESSURE_DIR") or "/workspace/tools/sell-pressure"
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
import sell_pressure_tg as SP_TG  # noqa: E402

SP_TG.SYNC = True
MODE = {"mode": "public", "user_cooldown_seconds": 0}
SP_TG.cfg = lambda: dict(MODE)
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


chk("bot imported sell_pressure_tg", getattr(bot, "sell_pressure_tg", None) is not None)

t = reply(run("/sellpressure")).get("text", "")
chk("/sellpressure alone -> usage", "Sell Pressure Check" in t and "/sellpressure demo buyers" in t, t[:300])
t = reply(run("/bigsells")).get("text", "")
chk("/bigsells alias -> usage", "Sell Pressure Check" in t and "Alias: /bigsells" in t, t[:300])
t = reply(run("/sellpressure@CostcopussycatCCAT_bot")).get("text", "")
chk("/sellpressure@bot -> usage", "Sell Pressure Check" in t, t[:200])

t = reply(run("/sellpressure demo")).get("text", "")
chk("/sellpressure demo -> demo list", all(x in t for x in ("demo buyers", "demo mixed", "demo dev-dump", "demo thin")), t)
for arg, want in (("demo buyers", "BUYERS IN CHARGE"), ("demo mixed", "SELLING PICKING UP"),
                  ("demo dev-dump", "BIG WALLETS DUMPING"), ("demo thin", "TOO FEW TRADES")):
    p = reply(run("/sellpressure " + arg))
    t = p.get("text", "")
    chk("/sellpressure %s -> %s" % (arg, want), "DEMO" in t and want in t and label_safe(t) and u16(t) <= 4096, t[:400])
    chk("/sellpressure %s read-only + NFA" % arg, "Read-only" in t and "NFA" in t and "not a buy or sell signal" in t, t[-300:])
t = reply(run("/bigsells demo dev-dump")).get("text", "")
chk("alias demo dev-dump", "DEMO" in t and "BIG WALLETS DUMPING" in t, t[:200])
t = reply(run("/sellpressure demo dev-dump")).get("text", "")
chk("dev-dump demo names the dev", "The dev sold $4,300" in t and "(dev)" in t, t[:600])
t = reply(run("/sellpressure demo mixed")).get("text", "")
chk("mixed demo shows 15-minute selling", "Last 15 minutes: 12 buys" in t, t[:600])
t = reply(run("/sellpressure demo nope")).get("text", "")
chk("unknown demo -> demo list", "demo buyers" in t, t[:200])

t = reply(run("/sellpressure not-an-address")).get("text", "")
chk("invalid input -> friendly message", "not a Solana token address" in t and "BUYERS IN CHARGE" not in t, t[:300])
t = reply(run("/sellpressure https://example.com/claim")).get("text", "")
chk("unknown link -> friendly message", "not a Solana token address" in t and "BIG WALLETS DUMPING" not in t, t[:300])

src = open(os.path.join(HERE, "bot.py"), encoding="utf-8").read()
chk("SELL_PRESSURE regex present once", src.count("SELL_PRESSURE_CMD_RE = re.compile") == 1)
chk("HIJACK regex still present once", src.count("HIJACK_CMD_RE = re.compile") == 1)
chk("SWEEPER regex still present once", src.count("SWEEPER_CMD_RE = re.compile") == 1)
for other in ("hijack_check_tg", "sweeper_check_tg", "entry_map_tg", "pnl_helper_tg", "same_dev_tg", "excess_rent_tg",
              "crypto_first_aid_tg", "safety_hub_tg"):
    mod = __import__(other) if os.path.exists(os.path.join(HERE, other + ".py")) else None
    if mod is not None and hasattr(mod, "handles"):
        chk("%s does not claim /sellpressure or /bigsells" % other,
            not mod.handles("sellpressure") and not mod.handles("bigsells"))
chk("sell pressure claims only its commands", SP_TG.handles("sellpressure") and SP_TG.handles("bigsells")
    and not SP_TG.handles("liqdrain") and not SP_TG.handles("lpwatch") and not SP_TG.handles("hijackcheck") and not SP_TG.handles("sweepcheck") and not SP_TG.handles("gradcheck"))
t = any_text(run("/hijackcheck demo clean"))
chk("/hijackcheck still Token-Account Hijack Check", "Token-Account Hijack Check" in t and "Sell Pressure Check" not in t, t[:300])
t = any_text(run("/sweepcheck demo clean"))
chk("/sweepcheck still Sweeper-Bot Detector", "Sweeper-Bot Detector" in t and "Sell Pressure Check" not in t, t[:300])
t = any_text(run("/entrymap demo organic"))
chk("/entrymap still Holder Entry Map", "Holder Entry Map" in t and "Sell Pressure Check" not in t, t[:200])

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
    sent = run("/sellpressure " + s)
    t = any_text(sent)
    chk("secret refused: %s..." % s[:14], "STOP" in t and "seed phrase or private key" in t, t[:200])
    chk("secret not echoed: %s..." % s[:14], s[:20] not in t and SEED not in t, t[:200])
    chk("secret: delete attempted: %s..." % s[:14],
        any(a == "WOULD_deleteMessage" and kw.get("why") == "sell_pressure_secret_paste" for a, kw in LOGS)
        or any(c["method"] == "deleteMessage" for c in sent), LOGS[-5:])
    red = SP_TG.redact_for_log("/sellpressure " + s)
    chk("secret redacted for log: %s..." % s[:14], red == "/sellpressure [redacted potential secret]", red)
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
chk("public mint is not a secret", not SP_TG.is_secret(MINT))
chk("dexscreener link is not a secret", not SP_TG.is_secret("https://dexscreener.com/solana/" + MINT))
chk("redact leaves public mint alone", SP_TG.redact_for_log("/bigsells " + MINT) == "/bigsells " + MINT)
chk("redact ignores other commands", SP_TG.redact_for_log("/entrymap " + SEED) is None)
chk("alias secret redacted", SP_TG.redact_for_log("/bigsells " + SEED) == "/bigsells [redacted potential secret]")

MODE["mode"] = "admins"
t = any_text(run("/sellpressure demo buyers"))
chk("admins mode: normal member ignored", "Sell Pressure Check" not in t, t[:200])
t = any_text(run("/sellpressure demo buyers", user=ADMIN))
chk("admins mode: admin answered", "DEMO" in t, t[:200])
MODE["mode"] = "off"
t = any_text(run("/sellpressure demo buyers", user=ADMIN))
chk("off mode: /sellpressure not answered by Sell Pressure Check", "Sell Pressure Check" not in t, t[:200])


def tap(user, data):
    SENT.clear()
    bot.process(bot.load_state(), {"callback_query": {
        "id": "cbq%d" % mid[0], "from": {"id": user, "first_name": "Tester", "is_bot": False},
        "data": data, "message": gmsg("/tools", user, 55)}})
    return list(SENT)


sent = tap(779302, "sellpressure:how")
chk("menu tap ignored while off", "Sell Pressure Check" not in any_text(sent), [c["method"] for c in sent])
MODE["mode"] = "public"
uid[0] += 1
sent = tap(uid[0], "sellpressure:how")
chk("menu tap -> usage", "Sell Pressure Check" in any_text(sent) and "/sellpressure" in any_text(sent), any_text(sent)[:200])
chk("menu tap acknowledged", any(c["method"] == "answerCallbackQuery" for c in sent), [c["method"] for c in sent])

p = reply(run("/tools"))
kb = __import__("tools_menu_testutil").expand((p.get("reply_markup") or {}).get("inline_keyboard", []))
flat = [b for row_ in kb for b in row_]
chk("/tools shows Sell Pressure Check button", any(b.get("callback_data") == "sellpressure:how" for b in flat), flat)
chk("/tools Sell Pressure Check button label",
    any(b.get("text") == "\U0001F4C9 Sell Pressure Check (/sellpressure)" for b in flat), flat)
for name, data in (("Liquidity Drain Watch", "lpwatch:how"), ("Token Hijack Check", "hijackcheck:how"), ("Sweeper Check", "sweepcheck:how"),
                   ("Graduation Health Check", "gradcheck:how"), ("Holder Entry Map", "entrymap:how"), ("Year-End PnL", "taxpnl:how"), ("Same-Dev", "samedev:how"),
                   ("Excess Rent", "excessrent:how")):
    chk("/tools still shows %s button" % name, any(b.get("callback_data") == data for b in flat),
        [b.get("callback_data") for b in flat])
mt = p.get("text", "")
chk("/tools text has no extra Sell Pressure line (button only)", "Sell Pressure" not in mt and "sellpressure" not in mt, mt[-700:])
# Dec 31 2026: the exact 3,889 / 3,916 pin went stale as /tools text changed; require under Telegram's 4,096 limit with >= 150 spare.
chk("/tools text under 4,096 with >= 150 UTF-16 units spare (was exact 3,889 / 3,916 pin)", bool(mt.strip()) and len(mt) <= 4096 and u16(mt) <= 4096 - 150,
    (len(mt), u16(mt)))
print("INFO /tools text length: %d chars, %d UTF-16 units, spare %d" % (len(mt), u16(mt), 4096 - u16(mt)))
MODE["mode"] = "off"
p = reply(run("/tools"))
flat = [b for row_ in __import__("tools_menu_testutil").expand((p.get("reply_markup") or {}).get("inline_keyboard", [])) for b in row_]
chk("Sell Pressure Check button hidden while sell_pressure is off",
    not any(b.get("callback_data") == "sellpressure:how" for b in flat), flat)
MODE["mode"] = "public"

t = reply(run("/help")).get("text", "")
chk("/help still answered", bool(t), t[:100])
live = json.load(open(os.path.join(HERE, "config.json")))
chk("config sell_pressure.mode is public", live.get("sell_pressure", {}).get("mode") == "public")
chk("config grad_check.mode is public", live.get("grad_check", {}).get("mode") == "public")
chk("config lp_watch.mode is public", live.get("lp_watch", {}).get("mode") == "public")
chk("config hijack_check.mode is public", live.get("hijack_check", {}).get("mode") == "public")
chk("config dry_run is false", live.get("dry_run") is False)

if os.environ.get("SELL_PRESSURE_LIVE") == "1":
    VERDICTS = ("BUYERS IN CHARGE", "SELLING PICKING UP", "BIG WALLETS DUMPING", "TOO FEW TRADES")
    for label, mint in (("JESUS", "5gXkGQd3oEagc7gkRi2m19gpn9zNnkJyxqu5k2w6pump"),
                        ("HELP", "2is7HzXNGndkc2zRVC4GbUJRqtnUGPiVCSSdv1BJjzgG"),
                        ("link", "https://dexscreener.com/solana/5gXkGQd3oEagc7gkRi2m19gpn9zNnkJyxqu5k2w6pump")):
        t0 = time.time()
        t = reply(run("/sellpressure " + mint)).get("text", "")
        dt = time.time() - t0
        chk("live %s lookup answered" % label, "Sell Pressure Check" in t and "COULD NOT CHECK" not in t
            and any(v in t for v in VERDICTS), t[:400])
        chk("live %s reply label-safe and short" % label, label_safe(t) and u16(t) <= 4096, (u16(t), t[:200]))
        chk("live %s under 20 s" % label, dt < 20, dt)
        print("INFO live %s %.1fs: %s" % (label, dt, t.split("\n")[2][:220] if t.count("\n") >= 2 else t[:220]))
    t = reply(run("/gradcheck demo dumped")).get("text", "")
    chk("/gradcheck still Graduation Health Check", "Graduation Health Check" in t and "GRADUATED AND DUMPED" in t, t[:200])
    t = reply(run("/lpwatch demo steady")).get("text", "")
    chk("/lpwatch still Liquidity Drain Watch", "Liquidity Drain Watch" in t, t[:200])

print("RESULT: %s (%d checks, %d failed)" % ("ALL PASS" if not fails else "FAILED: " + ", ".join(fails),
                                           checks[0], len(fails)))
shutil.rmtree(tmp, ignore_errors=True)
sys.exit(1 if fails else 0)
