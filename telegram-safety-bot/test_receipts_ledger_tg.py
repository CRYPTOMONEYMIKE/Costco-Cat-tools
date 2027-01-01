#!/usr/bin/env python3
"""Offline checks for /ledger /scorecard /receipts (Receipts Ledger Phase 1) inside bot.py.
Telegram API mocked, DRY_RUN forced, temp ledger DB built from synthetic fixtures. Nothing is posted."""
import os
import re
import sys
import tempfile
import time

os.environ["DRY_RUN"] = "1"
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
LEDGER_DIR = "/workspace/tools/receipts-ledger"
sys.path.insert(0, LEDGER_DIR)
sys.path.insert(0, os.path.join(LEDGER_DIR, "tests"))
tmp = tempfile.mkdtemp(prefix="rl_tg_test_")
import fixtures as FX  # noqa: E402
from rledger import db as RD  # noqa: E402
from rledger import ingest as RI  # noqa: E402
from rledger import scoring as RS  # noqa: E402

rf, rw = FX.build(tmp)
DB = os.path.join(tmp, "ledger.db")
_c = RD.connect(DB)
RI.ingest_all(_c, rf, rw)
RS.recompute(_c, now_ts=FX.T0 + 30 * 86400)
_c.close()

import bot  # noqa: E402
import shutil  # noqa: E402
for k in ("LOG_PATH", "STATE_PATH", "MOD_PATH", "QUEUE_PATH", "RECENT_PATH", "LOCK_PATH", "LADDER_PATH", "TOPICS_PATH"):
    if hasattr(bot, k):
        src = getattr(bot, k)
        setattr(bot, k, os.path.join(tmp, os.path.basename(src)))
        if k == "TOPICS_PATH" and os.path.exists(src):
            shutil.copy(src, getattr(bot, k))     # topic learning must never touch the live topics.json
import features as F  # noqa: E402
for k in ("CHECK_CACHE", "CHECK_STATE", "EXEMPT_PATH", "PAPER_PATH", "PAPER_HIST", "POINTS_PATH", "WATCH_PATH"):
    if hasattr(F, k):
        setattr(F, k, os.path.join(tmp, os.path.basename(getattr(F, k))))
F.SYNC = True
bot.DRY_RUN = True
import receipts_ledger_tg as RL  # noqa: E402
import caller_lookup  # noqa: E402

RL.SYNC = True
RL.DB_PATH = DB
MODE = {"mode": "public", "user_cooldown_seconds": 20}
RL.cfg = lambda: dict(MODE)
SENT = []


def fake_act(method, why, **params):
    SENT.append({"method": method, "why": why, "params": params})
    return {"ok": True, "dry_run": True, "result": {"message_id": 1}}


bot.act = fake_act
bot.api = lambda method, **p: {"ok": True, "result": []}
ADMIN = 424242
bot.admin_ids = lambda: {ADMIN}
mid = [500]
uid = [900000]
fails = []


def gmsg(text, user, thread=None):
    mid[0] += 1
    m = {"message_id": mid[0], "date": int(time.time()), "chat": {"id": bot.CHAT_ID, "type": "supergroup"},
         "from": {"id": user, "first_name": "Tester", "is_bot": False}, "text": text}
    if thread:
        m["message_thread_id"] = thread
        m["is_topic_message"] = True
    return m


def chk(name, cond, detail=""):
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else "  %s" % (detail,)))
    if not cond:
        fails.append(name)


def run(text, user=None, thread=None):
    if user is None:
        uid[0] += 1
        user = uid[0]
    SENT.clear()
    bot.process(bot.load_state(), {"message": gmsg(text, user, thread)})
    s = [c for c in SENT if c["method"] == "sendMessage"]
    return s[-1]["params"] if s else {}


def label_safe(t):
    return (not re.search(r"@[A-Za-z0-9_]", t) and not re.search(r"[1-9A-HJ-NP-Za-km-z]{32,44}", t)
            and not any(b in t.lower() for b in ("dexscreener", "pump.fun", "birdeye", "photon", "bullx", "gmgn", "axiom", "jup.ag"))
            and "NFA" in t)


p = run("/ledger @caller_one", thread=77)
t = p.get("text", "")
chk("/ledger replies with scorecard", "CALLER LEDGER: caller_one" in t and "3 of 3" in t, t[:300])
chk("/ledger label-safe", label_safe(t), t)
chk("/ledger replies in same topic", p.get("message_thread_id") == 77, p)
chk("/ledger replies to the asker", (p.get("reply_parameters") or {}).get("message_id") == mid[0], p)
t = run("/scorecard caller_one").get("text", "")
chk("/scorecard alias works", "CALLER LEDGER: caller_one" in t, t[:200])
t = run("/receipts $TOKA").get("text", "")
chk("/receipts replies with token receipts", "RECEIPTS: $TOKA" in t and "Coordinated push" in t and "Crashed" in t, t[:400])
chk("/receipts label-safe", label_safe(t), t)
t = run("/receipts " + FX.MINT_A).get("text", "")
chk("/receipts by full CA", "RECEIPTS: $TOKA" in t and FX.MINT_A not in t, t[:200])
t = run("/receipts $NOTHING").get("text", "")
chk("/receipts unknown token -> friendly no-record", "Nothing logged" in t and label_safe(t), t)
t = run("/ledger unknown_person").get("text", "")
chk("/ledger unknown caller -> no record, not a verdict", "No logged calls" in t and "does not mean safe or unsafe" in t, t)
t = run("/ledger").get("text", "")
chk("/ledger with no argument -> usage", "/ledger handle" in t and "/receipts" in t, t)
t = run("/ledger@CostcopussycatCCAT_bot caller_one").get("text", "")
chk("/ledger@bot works", "CALLER LEDGER" in t, t[:100])

u = 123456
run("/ledger caller_one", user=u)
again = run("/ledger caller_one", user=u)
chk("per-user cooldown suppresses rapid repeat", again == {}, again)
adm = run("/ledger caller_one", user=ADMIN)
adm2 = run("/ledger caller_one", user=ADMIN)
chk("admins skip cooldown", bool(adm) and bool(adm2))

MODE["mode"] = "off"
chk("mode off -> /ledger ignored (unknown command)", run("/ledger caller_one") == {})
MODE["mode"] = "admins"
chk("mode admins -> member ignored", run("/ledger caller_one") == {})
chk("mode admins -> admin served", "CALLER LEDGER" in run("/ledger caller_one", user=ADMIN).get("text", ""))
MODE["mode"] = "public"

# /caller must still route to the existing live caller lookup
called = []
orig = caller_lookup.on_command
caller_lookup.on_command = lambda B, msg, rest: called.append(rest) or True
run("/caller @someone")
caller_lookup.on_command = orig
chk("/caller still uses caller_lookup (unchanged)", called == ["@someone"], called)

# /tools menu shows the ledger button only while public
p = run("/tools")
kb = __import__("tools_menu_testutil").expand((p.get("reply_markup") or {}).get("inline_keyboard", []))
cbs = [b.get("callback_data") for row in kb for b in row if b.get("callback_data")]
chk("/tools shows Receipts Ledger button when public", "ledger:how" in cbs, cbs)
chk("/tools text mentions /ledger and /receipts", "/ledger" in p.get("text", "") and "/receipts" in p.get("text", ""))
urls = [b.get("url") for row in kb for b in row if b.get("url")]
chk("/tools keeps 6 web tool buttons", len(urls) == 6, urls)
MODE["mode"] = "off"
p = run("/tools")
cbs = [b.get("callback_data") for row in __import__("tools_menu_testutil").expand((p.get("reply_markup") or {}).get("inline_keyboard", [])) for b in row]
chk("/tools hides ledger button when off", "ledger:how" not in cbs, cbs)
MODE["mode"] = "public"

# menu tap
SENT.clear()
cb = {"id": "cb1", "from": {"id": 777001}, "data": "ledger:how",
      "message": {"message_id": 42, "chat": {"id": bot.CHAT_ID}, "message_thread_id": 9, "is_topic_message": True}}
bot.process(bot.load_state(), {"callback_query": cb})
acks = [c for c in SENT if c["method"] == "answerCallbackQuery"]
msgs = [c for c in SENT if c["method"] == "sendMessage"]
chk("menu tap answered", len(acks) == 1)
chk("menu tap posts how-to in same topic", msgs and "RECEIPTS LEDGER" in msgs[-1]["params"]["text"] and msgs[-1]["params"].get("message_thread_id") == 9, msgs)

# missing DB -> friendly message, never a crash
RL.DB_PATH = os.path.join(tmp, "missing.db")
t = run("/ledger caller_one").get("text", "")
chk("missing DB -> friendly updating message", "updating" in t, t)
RL.DB_PATH = DB


t = run("/leaderboard risk").get("text", "")
chk("/leaderboard risk replies with highest-risk callers", "Highest-risk callers" in t and label_safe(t), t[:400])
t = run("/leaderboard crashes").get("text", "")
chk("/leaderboard crashes sorts worst crash rates", "Worst crash rates" in t and label_safe(t), t[:400])
MODE["mode"] = "off"
t = run("/leaderboard risk").get("text", "")
chk("mode off -> /leaderboard risk does not show receipts board", "Highest-risk callers" not in t, t[:300])
MODE["mode"] = "public"
t = run("/leaderboard").get("text", "")
chk("bare /leaderboard stays paper-trading board", "Highest-risk callers" not in t and "Worst crash rates" not in t, t[:300])

print("\n%d failure(s)" % len(fails))
sys.exit(1 if fails else 0)
