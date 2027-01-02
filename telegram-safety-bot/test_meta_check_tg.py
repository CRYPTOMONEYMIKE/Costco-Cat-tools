#!/usr/bin/env python3
"""Offline checks for /metacheck /namechange (Name & Logo Change Check) inside bot.py.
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
tmp = tempfile.mkdtemp(prefix="meta_check_tg_test_")
SC = os.environ.get("META_CHECK_DIR") or "/workspace/tools/meta-check"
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
import meta_check_tg as PC_TG  # noqa: E402

PC_TG.SYNC = True
MODE = {"mode": "public", "user_cooldown_seconds": 0}
PC_TG.cfg = lambda: dict(MODE)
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


chk("bot imported meta_check_tg", getattr(bot, "meta_check_tg", None) is not None)

t = reply(run("/metacheck")).get("text", "")
chk("/metacheck alone -> usage", "Name & Logo Change Check" in t and "/metacheck demo immutable" in t, t[:300])
t = reply(run("/namechange")).get("text", "")
chk("/namechange alias -> usage", "Name & Logo Change Check" in t and "Alias: /namechange" in t, t[:300])
t = reply(run("/metacheck@CostcopussycatCCAT_bot")).get("text", "")
chk("/metacheck@bot -> usage", "Name & Logo Change Check" in t, t[:200])

t = reply(run("/metacheck demo")).get("text", "")
chk("/metacheck demo -> demo list", all(x in t for x in ("demo immutable", "demo mutable-dev", "demo mutable-other",
                                                       "demo token2022-null", "demo changed")), t)
for arg, want in (("demo immutable", "NAME & LOGO LOCKED"), ("demo mutable-dev", "CAN STILL BE CHANGED"),
                  ("demo mutable-other", "CAN STILL BE CHANGED"), ("demo token2022-null", "NAME & LOGO LOCKED"),
                  ("demo changed", "CHANGED RECENTLY")):
    p = reply(run("/metacheck " + arg))
    t = p.get("text", "")
    chk("/metacheck %s -> %s" % (arg, want), "DEMO" in t and want in t and label_safe(t) and u16(t) <= 4096, t[:400])
    chk("/metacheck %s read-only + NFA" % arg, "Read-only" in t and "NFA" in t and "not a buy or sell signal" in t, t[-300:])
t = reply(run("/namechange demo mutable-dev")).get("text", "")
chk("alias demo mutable-dev says the creator can change it", "DEMO" in t and "creator wallet" in t, t[:400])
t = reply(run("/metacheck demo mutable-other")).get("text", "")
chk("mutable-other demo names a different wallet", "different wallet" in t and "not the creator" in t, t[:600])
t = reply(run("/metacheck demo token2022-null")).get("text", "")
chk("token2022-null demo shows given-up authority", "Token-2022 metadata" in t and "none (given up)" in t, t[:900])
t = reply(run("/metacheck demo changed")).get("text", "")
chk("changed demo lists the change", "UpdateMetadataAccountV2" in t and "after launch" in t, t[:900])
t = reply(run("/metacheck demo immutable")).get("text", "")
chk("locked demo does not say someone can change it", "Who can change it" not in t and "is_mutable: no" in t, t[:900])
t = reply(run("/metacheck demo nope")).get("text", "")
chk("unknown demo -> demo list", "demo immutable" in t, t[:200])
for d in ("demo immutable", "demo mutable-dev", "demo changed"):
    t = reply(run("/metacheck " + d)).get("text", "")
    chk("%s links defanged, no @ or http" % d, "http" not in t and not re.search(r"@[A-Za-z0-9_]", t), t[:600])

t = reply(run("/metacheck not-an-address")).get("text", "")
chk("invalid input -> friendly message", "not a Solana token address" in t and "ONE CLEAR MAIN POOL" not in t, t[:300])
t = reply(run("/metacheck https://example.com/claim")).get("text", "")
chk("unknown link -> friendly message", "not a Solana token address" in t and "LINK POINTS AT A SIDE OR QUOTE POOL" not in t, t[:300])

src = open(os.path.join(HERE, "bot.py"), encoding="utf-8").read()
chk("META_CHECK regex present once", src.count("META_CHECK_CMD_RE = re.compile") == 1)
chk("HIJACK regex still present once", src.count("HIJACK_CMD_RE = re.compile") == 1)
chk("SWEEPER regex still present once", src.count("SWEEPER_CMD_RE = re.compile") == 1)
for other in ("hijack_check_tg", "sweeper_check_tg", "entry_map_tg", "pnl_helper_tg", "same_dev_tg", "excess_rent_tg",
              "crypto_first_aid_tg", "safety_hub_tg"):
    mod = __import__(other) if os.path.exists(os.path.join(HERE, other + ".py")) else None
    if mod is not None and hasattr(mod, "handles"):
        chk("%s does not claim /metacheck or /namechange" % other,
            not mod.handles("metacheck") and not mod.handles("namechange"))
chk("Name & Logo Change Check claims only its commands", PC_TG.handles("metacheck") and PC_TG.handles("namechange")
    and not PC_TG.handles("liqdrain") and not PC_TG.handles("lpwatch") and not PC_TG.handles("hijackcheck") and not PC_TG.handles("sweepcheck") and not PC_TG.handles("gradcheck"))
t = any_text(run("/hijackcheck demo clean"))
chk("/hijackcheck still Token-Account Hijack Check", "Token-Account Hijack Check" in t and "Name & Logo Change Check" not in t, t[:300])
t = any_text(run("/sweepcheck demo clean"))
chk("/sweepcheck still Sweeper-Bot Detector", "Sweeper-Bot Detector" in t and "Name & Logo Change Check" not in t, t[:300])
t = any_text(run("/entrymap demo organic"))
chk("/entrymap still Holder Entry Map", "Holder Entry Map" in t and "Name & Logo Change Check" not in t, t[:200])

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
    sent = run("/metacheck " + s)
    t = any_text(sent)
    chk("secret refused: %s..." % s[:14], "STOP" in t and "seed phrase or private key" in t, t[:200])
    chk("secret not echoed: %s..." % s[:14], s[:20] not in t and SEED not in t, t[:200])
    chk("secret: delete attempted: %s..." % s[:14],
        any(a == "WOULD_deleteMessage" and kw.get("why") == "meta_check_secret_paste" for a, kw in LOGS)
        or any(c["method"] == "deleteMessage" for c in sent), LOGS[-5:])
    red = PC_TG.redact_for_log("/metacheck " + s)
    chk("secret redacted for log: %s..." % s[:14], red == "/metacheck [redacted potential secret]", red)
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
chk("public mint is not a secret", not PC_TG.is_secret(MINT))
chk("dexscreener link is not a secret", not PC_TG.is_secret("https://dexscreener.com/solana/" + MINT))
chk("redact leaves public mint alone", PC_TG.redact_for_log("/namechange " + MINT) == "/namechange " + MINT)
chk("redact ignores other commands", PC_TG.redact_for_log("/entrymap " + SEED) is None)
chk("alias secret redacted", PC_TG.redact_for_log("/namechange " + SEED) == "/namechange [redacted potential secret]")

MODE["mode"] = "admins"
t = any_text(run("/metacheck demo immutable"))
chk("admins mode: normal member ignored", "Name & Logo Change Check" not in t, t[:200])
t = any_text(run("/metacheck demo immutable", user=ADMIN))
chk("admins mode: admin answered", "DEMO" in t, t[:200])
MODE["mode"] = "off"
t = any_text(run("/metacheck demo immutable", user=ADMIN))
chk("off mode: /metacheck not answered by Name & Logo Change Check", "Name & Logo Change Check" not in t, t[:200])


def tap(user, data):
    SENT.clear()
    bot.process(bot.load_state(), {"callback_query": {
        "id": "cbq%d" % mid[0], "from": {"id": user, "first_name": "Tester", "is_bot": False},
        "data": data, "message": gmsg("/tools", user, 55)}})
    return list(SENT)


sent = tap(779302, "metacheck:how")
chk("menu tap ignored while off", "Name & Logo Change Check" not in any_text(sent), [c["method"] for c in sent])
MODE["mode"] = "public"
uid[0] += 1
sent = tap(uid[0], "metacheck:how")
chk("menu tap -> usage", "Name & Logo Change Check" in any_text(sent) and "/metacheck" in any_text(sent), any_text(sent)[:200])
chk("menu tap acknowledged", any(c["method"] == "answerCallbackQuery" for c in sent), [c["method"] for c in sent])

p = reply(run("/tools"))
kb = __import__("tools_menu_testutil").expand((p.get("reply_markup") or {}).get("inline_keyboard", []))
flat = [b for row_ in kb for b in row_]
chk("/tools shows Name & Logo Change Check button", any(b.get("callback_data") == "metacheck:how" for b in flat), flat)
chk("/tools Name & Logo Change Check button label",
    any(b.get("text") == "\U0001F3F7\uFE0F Name & Logo Change Check (/metacheck)" for b in flat), flat)
for name, data in (("Dev Cash-Out Trace", "devcashout:how"), ("LP Owner Check", "lpowners:how"), ("Bought or Gifted Check", "giftcheck:how"), ("Liquidity Drain Watch", "lpwatch:how"), ("Token Hijack Check", "hijackcheck:how"), ("Sweeper Check", "sweepcheck:how"),
                   ("Graduation Health Check", "gradcheck:how"), ("Holder Entry Map", "entrymap:how"), ("Year-End PnL", "taxpnl:how"), ("Same-Dev", "samedev:how"),
                   ("Excess Rent", "excessrent:how")):
    chk("/tools still shows %s button" % name, any(b.get("callback_data") == data for b in flat),
        [b.get("callback_data") for b in flat])
mt = p.get("text", "")
chk("/tools text has no extra meta-check line (button only)", "Sell Pressure" not in mt and "metacheck" not in mt, mt[-700:])
chk("/tools text was not lengthened (button only)", len(mt) <= 3889 and u16(mt) <= 3916,
    (len(mt), u16(mt)))
print("INFO /tools text length: %d chars, %d UTF-16 units, spare %d" % (len(mt), u16(mt), 4096 - u16(mt)))
MODE["mode"] = "off"
p = reply(run("/tools"))
flat = [b for row_ in __import__("tools_menu_testutil").expand((p.get("reply_markup") or {}).get("inline_keyboard", [])) for b in row_]
chk("Name & Logo Change Check button hidden while meta_check is off",
    not any(b.get("callback_data") == "metacheck:how" for b in flat), flat)
MODE["mode"] = "public"

t = reply(run("/help")).get("text", "")
chk("/help still answered", bool(t), t[:100])
live = json.load(open(os.path.join(HERE, "config.json")))
chk("config meta_check.mode is public", live.get("meta_check", {}).get("mode") == "public")
chk("config dev_cashout.mode is public", live.get("dev_cashout", {}).get("mode") == "public")
chk("config lp_owners.mode is public", live.get("lp_owners", {}).get("mode") == "public")
chk("config gift_check.mode is public", live.get("gift_check", {}).get("mode") == "public")
chk("config pair_check.mode is public", live.get("pair_check", {}).get("mode") == "public")
chk("config grad_check.mode is public", live.get("grad_check", {}).get("mode") == "public")
chk("config lp_watch.mode is public", live.get("lp_watch", {}).get("mode") == "public")
chk("config hijack_check.mode is public", live.get("hijack_check", {}).get("mode") == "public")
chk("config dry_run is false", live.get("dry_run") is False)

if os.environ.get("META_CHECK_LIVE") == "1":
    KNOWN = ("NAME & LOGO LOCKED", "ON-CHAIN NAME LOCKED", "CAN STILL BE CHANGED", "CHANGED RECENTLY",
             "CHANGED AFTER LAUNCH", "LINKS LOOK RISKY", "NO METADATA FOUND", "COULD NOT CHECK")
    for label, mint, want in (
            ("USELESS locked Metaplex", "Dz9mQ9NzkBcCsuGPFJ3r1bS4wgqKMHBPiVuniW8Mbonk", ("NAME & LOGO LOCKED",)),
            ("BIRB changed", "G7vQWurMkMMm2dU3iZpXYFTHT9Biio4F4gZCrwFpKNwG", ("CHANGED",)),
            ("JESUS Token-2022 locked", "5gXkGQd3oEagc7gkRi2m19gpn9zNnkJyxqu5k2w6pump", ("NAME & LOGO LOCKED",)),
            ("HELP locked, web file", "2is7HzXNGndkc2zRVC4GbUJRqtnUGPiVCSSdv1BJjzgG", ("ON-CHAIN NAME LOCKED",)),
            ("BONK mutable", "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263", ("CAN STILL BE CHANGED",)),
            ("alias BONK", "/namechange DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263", ("CAN STILL BE CHANGED",)),
            ("link JESUS", "https://dexscreener.com/solana/5gXkGQd3oEagc7gkRi2m19gpn9zNnkJyxqu5k2w6pump",
             ("NAME & LOGO LOCKED",)),
            ("ticker BONK", "$BONK", KNOWN)):
        t0 = time.time()
        t = reply(run(mint if mint.startswith("/") else "/metacheck " + mint)).get("text", "")
        dt = time.time() - t0
        chk("live %s lookup answered" % label, "Name & Logo Change Check" in t and any(v in t for v in KNOWN), t[:400])
        chk("live %s verdict as expected" % label, any(v in t for v in want), t[:400])
        chk("live %s reply label-safe and short" % label, label_safe(t) and u16(t) <= 4096, (u16(t), t[:200]))
        chk("live %s under 60 s" % label, dt < 60, dt)
        vl = [x for x in t.split("\n") if x[:1] in ("🟢", "🟡", "🔴", "⚪")]
        print("INFO live %s %.1fs: %s" % (label, dt, vl[0][:240] if vl else t[:240]))
    t = reply(run("/giftcheck demo bought")).get("text", "")
    chk("/giftcheck still Bought or Gifted Check", "Bought or Gifted Check" in t, t[:200])
    t = reply(run("/lpowners demo burned")).get("text", "")
    chk("/lpowners still LP Owner Check", "LP Owner Check" in t, t[:200])
    t = reply(run("/devcashout demo holding")).get("text", "")
    chk("/devcashout still Dev Cash-Out Trace", "Dev Cash-Out Trace" in t, t[:200])
    t = reply(run("/solname demo")).get("text", "")
    chk("/solname still answered (not captured by /namechange)", "Name & Logo Change Check" not in t, t[:200])

print("RESULT: %s (%d checks, %d failed)" % ("ALL PASS" if not fails else "FAILED: " + ", ".join(fails),
                                           checks[0], len(fails)))
shutil.rmtree(tmp, ignore_errors=True)
sys.exit(1 if fails else 0)
