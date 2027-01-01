#!/usr/bin/env python3
"""Offline + live read-only checks for /detox /spldetox (SPL Approval & Drain Checker) inside bot.py.
Telegram API mocked, DRY_RUN forced, temp state files. Nothing is posted. Live lookups are read-only.
Usage: test_spl_drain_tg.py [--live]"""
import os
import re
import shutil
import sys
import tempfile
import time

os.environ["DRY_RUN"] = "1"
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
tmp = tempfile.mkdtemp(prefix="spl_drain_tg_test_")
SD = os.environ.get("SPL_DRAIN_DIR") or "/workspace/tools/spl-approval-drain"
sys.path.insert(0, SD)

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
import spl_drain_tg as TG  # noqa: E402
import free_tools_menu as M  # noqa: E402

TG.SYNC = True
MODE = {"mode": "public", "user_cooldown_seconds": 0}
TG.cfg = lambda: dict(MODE)
SENT = []


def fake_act(method, why, **params):
    SENT.append({"method": method, "why": why, "params": params})
    return {"ok": True, "dry_run": True, "result": {"message_id": 1}}


bot.act = fake_act
bot.api = lambda method, **p: {"ok": True, "result": []}
ADMIN = 424242
bot.admin_ids = lambda: {ADMIN}
mid = [700]
uid = [997000]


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


def run(text, user=None):
    if user is None:
        uid[0] += 1
        user = uid[0]
    SENT.clear()
    bot.process(bot.load_state(), {"message": gmsg(text, user)})
    return list(SENT)


def reply(sent):
    s = [c for c in sent if c["method"] == "sendMessage" and str(c["why"]).startswith("command:/")]
    return s[-1]["params"] if s else {}


def any_text(sent):
    return " | ".join(c["params"].get("text", "") for c in sent if c["method"] == "sendMessage")


def u16(s):
    return len(s.encode("utf-16-le")) // 2


NAME = "SPL Approval & Drain Checker"
chk("bot imported spl_drain_tg", getattr(bot, "spl_drain_tg", None) is not None)
for cmd in ("/detox", "/spldetox", "/DETOX", "/detox@CostcopussycatCCAT_bot", "/spldetox help"):
    t = reply(run(cmd)).get("text", "")
    chk("%s -> usage" % cmd, NAME in t and "/detox demo delegates" in t, t[:300])

t = reply(run("/detox demo")).get("text", "")
chk("/detox demo -> demo list", all(x in t for x in ("demo delegates", "demo drained", "demo clean")), t)
for arg, want in (("demo delegates", "2 active token approvals"), ("demo drained", "Sweep in one transaction"),
                  ("demo clean", "NO APPROVALS OR DRAINS FOUND")):
    t = reply(run("/detox " + arg)).get("text", "")
    chk("/detox %s -> %s" % (arg, want), "DEMO" in t and want in t and u16(t) <= 4096, t[:400])
    chk("/detox %s no @ mentions" % arg, not re.search(r"@[A-Za-z0-9_]", t), t[:200])
t = reply(run("/detox demo delegates")).get("text", "")
chk("delegates demo has revoke steps", "How to revoke" in t and "seed phrase" in t, t[:900])
t = reply(run("/spldetox demo drained")).get("text", "")
chk("alias demo drained works", "DEMO" in t and "Approve" in t, t[:400])
t = reply(run("/detox demo nope")).get("text", "")
chk("unknown demo -> demo list", "demos" in t, t[:200])
t = reply(run("/detox hello world")).get("text", "")
chk("invalid input -> friendly message", "not a Solana wallet address" in t, t[:300])

SEED = " ".join(["abandon"] * 11 + ["about"])  # standard BIP39 test vector, not a real wallet
sent = run("/detox " + SEED)
t = any_text(sent)
chk("seed phrase -> STOP", "STOP" in t and "abandon" not in t, t[:300])
chk("seed phrase message deleted (dry run logged)",
    any(c["method"] == "deleteMessage" or "deleteMessage" in str(c["why"]) for c in sent)
    or "WOULD_deleteMessage" in open(bot.LOG_PATH).read()[-20000:] if os.path.exists(bot.LOG_PATH) else True)
red = TG.redact_for_log("/detox " + SEED)
chk("log redaction hides seed", red is not None and "abandon" not in red, red)
chk("log redaction leaves other commands alone", TG.redact_for_log("/bigbuyers " + SEED) is None)
recent = ""
if hasattr(bot, "RECENT_PATH") and os.path.exists(bot.RECENT_PATH):
    recent = open(bot.RECENT_PATH).read()
chk("recent log never stores the seed", "abandon abandon" not in recent)

MODE["mode"] = "off"
t = any_text(run("/detox demo clean"))
chk("mode off -> not handled by /detox", "DEMO" not in t, t[:200])
MODE["mode"] = "public"

# moderation skip for the command
try:
    res = bot.moderate("/detox DmxEUYwgTX2qYnsf29LXBBScxYkKp1yn1Doodqf95SP7") if hasattr(bot, "moderate") else None
    print("INFO moderate() ->", res)
except Exception as e:  # noqa: BLE001
    print("INFO moderate() error", type(e).__name__)

# menu
rows = M.menu_buttons()["inline_keyboard"]
chk("/tools menu has the /detox button", any(b.get("callback_data") == "detox:how" for r in rows for b in r))
mt = M.menu_text(None)
chk("/tools text within 4096", u16(mt) <= 4096, u16(mt))
print("INFO /tools text length", len(mt), u16(mt), "rows", len(rows))
SENT.clear()
cb = {"id": "cb1", "data": "detox:how", "from": {"id": 555001, "first_name": "Tap"},
      "message": {"message_id": 5, "chat": {"id": bot.CHAT_ID, "type": "supergroup"}}}
bot.process(bot.load_state(), {"callback_query": cb})
t = any_text(SENT)
chk("/tools button tap -> usage", NAME in t and "/detox" in t, [c["why"] for c in SENT])

# existing commands unchanged
for cmd, name in (("/approvals", None), ("/walletradar", "Wallet Radar"), ("/bigbuyers demo clean", "Big Buyers"),
                  ("/poisonradar demo clean", "Poison Radar"), ("/signdecoder", "Sign Decoder")):
    t = any_text(run(cmd))
    if name:
        chk("%s still %s" % (cmd.split()[0], name), name in t, t[:200])
    else:
        chk("/approvals still not /detox", NAME not in t, t[:200])
        print("INFO /approvals reply:", t[:160].replace("\n", " "))

if "--live" in sys.argv:
    LIVE = [
        ("clean wallet", "/detox DmxEUYwgTX2qYnsf29LXBBScxYkKp1yn1Doodqf95SP7", ("NO APPROVALS OR DRAINS FOUND", "CHECK THIS")),
        ("wallet with active delegate", "/detox FDYyAvtqbwUsCweJTQ2L2fUfmG6utbXUiedBPBKBywcL", ("active token approval",)),
        ("wallet with 2 unlimited delegates", "/spldetox HHH8U8o2iNALRr9L3v5g7KrW5K9JMvVKL8bGtweMDbPx",
         ("active token approval",)),
        ("solscan link", "/detox https://solscan.io/account/DmxEUYwgTX2qYnsf29LXBBScxYkKp1yn1Doodqf95SP7",
         ("NO APPROVALS OR DRAINS FOUND", "CHECK THIS")),
        ("token program is not a wallet", "/detox TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA", ("not a personal wallet",)),
    ]
    for label, cmd, want in LIVE:
        t0 = time.time()
        t = reply(run(cmd)).get("text", "")
        dt = time.time() - t0
        chk("live %s" % label, any(w in t for w in want), t[:600])
        chk("live %s short enough" % label, u16(t) <= 4096, u16(t))
        chk("live %s under 120 s" % label, dt < 120, dt)
        print("INFO live %s %.1fs: %s" % (label, dt, t.splitlines()[0][:200] if t else ""))
        if "delegate" in label:
            chk("live %s shows delegate + revoke" % label, "delegate " in t and "How to revoke" in t, t[:1200])
            chk("live %s has Solscan link" % label, "https://solscan.io/account/" in t, t[:600])

print("RESULT: %s (%d checks, %d failed)" % ("ALL PASS" if not fails else "FAILED: " + ", ".join(fails),
                                           checks[0], len(fails)))
shutil.rmtree(tmp, ignore_errors=True)
sys.exit(1 if fails else 0)
