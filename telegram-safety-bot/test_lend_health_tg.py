#!/usr/bin/env python3
"""Offline checks for /lendhealth /liquidation (Lend Health Check) inside bot.py.
Telegram API mocked, DRY_RUN forced, temp state files, saved Jupiter Lend samples (no network). Nothing is posted."""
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
tmp = tempfile.mkdtemp(prefix="lend_tg_test_")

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
import lend_health_tg as LH  # noqa: E402
import stable_peg_tg as SP  # noqa: E402
import sol_name_check_tg as SN  # noqa: E402
from lh import net as NET  # noqa: E402

LH.SYNC = True
SP.SYNC = True
SN.SYNC = True
MODE = {"mode": "public", "user_cooldown_seconds": 0}
LH.cfg = lambda: dict(MODE)
SENT = []
SAMPLES = "/workspace/tools/lend-health/samples"
W_SOL = "HQYw7QyYPgx89KpQCPQpMqxacJbMfyyekx6hcTLsR91T"
W_LOOP = "7FjhNkeoyDy9oVT56oMYFZMJniPfHEmk1G36wiCQtsQp"
W_NONE = "So11111111111111111111111111111111111111112"
DOWN = {"down": False}
CALLS = []


def fake_fetch(wallet):
    CALLS.append(wallet)
    if DOWN["down"]:
        raise NET.NetError("down")
    path = os.path.join(SAMPLES, "pos_%s.json" % wallet)
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as f:
        return json.load(f)


NET.fetch_positions = fake_fetch


def fake_act(method, why, **params):
    SENT.append({"method": method, "why": why, "params": params})
    return {"ok": True, "dry_run": True, "result": {"message_id": 1}}


bot.act = fake_act
bot.api = lambda method, **p: {"ok": True, "result": []}
ADMIN = 424242
bot.admin_ids = lambda: {ADMIN}
mid = [500]
uid = [960000]
fails = []
checks = [0]


def gmsg(text, user, thread=None):
    mid[0] += 1
    m = {"message_id": mid[0], "date": int(time.time()), "chat": {"id": bot.CHAT_ID, "type": "supergroup"},
         "from": {"id": user, "first_name": "Tester", "is_bot": False}, "text": text}
    if thread:
        m["message_thread_id"] = thread
        m["is_topic_message"] = True
    return m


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


def moderated(sent):
    return any(c["method"] in ("deleteMessage", "banChatMember") for c in sent)


def label_safe(t):
    return not re.search(r"@[A-Za-z0-9_]", t) and "http" not in t and "Not financial advice" in t


p = reply(run("/lendhealth " + W_SOL, thread=77))
t = p.get("text", "")
chk("/lendhealth <wallet> -> Safe Cushion", "Safe Cushion" in t and "SOL would have to fall about 33.61%" in t, t[:400])
chk("/lendhealth shows penalty 1.00% (bps scale)", "a 1.00% penalty" in t, t)
chk("/lendhealth label-safe", label_safe(t), t)
chk("/lendhealth replies in same topic", p.get("message_thread_id") == 77, p)
chk("/lendhealth replies to the asker", (p.get("reply_parameters") or {}).get("message_id") == mid[0], p)
chk("/lendhealth wallet not moderated", not moderated(SENT), [c["method"] for c in SENT])

t = reply(run("/liquidation " + W_LOOP)).get("text", "")
chk("/liquidation alias -> Danger Zone loop", "Danger Zone" in t and "correlated" in t, t[:400])

t = reply(run("/lendhealth@" + str(getattr(bot, "BOT_USER", "bot")) + " " + W_SOL)).get("text", "")
chk("/lendhealth@bot works", "Safe Cushion" in t, t[:120])

t = reply(run("/lendhealth")).get("text", "")
chk("/lendhealth alone -> usage", "Type: /lendhealth <public wallet address>" in t, t[:200])

t = reply(run("/lendhealth " + W_NONE)).get("text", "")
chk("wallet with no loans -> no active borrows", "No active Jupiter Lend borrow positions" in t, t[:300])

t = reply(run("/lendhealth notawallet")).get("text", "")
chk("invalid address -> friendly error", "not a valid public Solana wallet" in t, t[:300])

CALLS.clear()
seed = " ".join(["abandon"] * 11 + ["about"])
sent = run("/lendhealth " + seed)
t = reply(sent).get("text", "")
# KEP-591b (Dec 30 2026): in the group, Group Scam Guard now deletes a seed/key paste first and warns the
# poster by private DM (gsg_seed_notice_dm); no STOP / refusal reply is posted in the group.
chk("seed phrase refused", any(c["method"] == "deleteMessage" and "gsg_seed" in str(c["why"]) for c in sent)
    and any(c["method"] == "sendMessage" and "gsg_seed_notice" in str(c["why"]) for c in sent)
    and not any(c["method"] == "sendMessage" and str(c["why"]).startswith("command:") for c in sent), [(c["method"], c["why"]) for c in sent])
chk("seed phrase not echoed", "abandon" not in t, t[:300])
chk("seed phrase never sent to network", CALLS == [], CALLS)
# KEP-591b: no group reply any more; the private DM notice must not echo the seed.
chk("seed phrase reply label-safe", any(c["why"] == "gsg_seed_notice_dm" for c in sent)
    and not any("abandon" in c["params"].get("text", "") for c in sent), [(c["method"], c["why"]) for c in sent])

CALLS.clear()
t = reply(run("/lendhealth " + "5" * 88)).get("text", "")
sent = list(SENT)
chk("base58 private key refused", any(c["method"] == "deleteMessage" and "gsg_seed" in str(c["why"]) for c in sent)
    and any(c["method"] == "sendMessage" and "gsg_seed_notice" in str(c["why"]) for c in sent)
    and not any(c["method"] == "sendMessage" and str(c["why"]).startswith("command:") for c in sent) and CALLS == [], [(c["method"], c["why"]) for c in sent])
CALLS.clear()
t = reply(run("/lendhealth " + "a" * 64)).get("text", "")
sent = list(SENT)
chk("hex private key refused", any(c["method"] == "deleteMessage" and "gsg_seed" in str(c["why"]) for c in sent)
    and any(c["method"] == "sendMessage" and "gsg_seed_notice" in str(c["why"]) for c in sent)
    and not any(c["method"] == "sendMessage" and str(c["why"]).startswith("command:") for c in sent) and CALLS == [], [(c["method"], c["why"]) for c in sent])

DOWN["down"] = True
t = reply(run("/lendhealth " + W_SOL)).get("text", "")
chk("upstream down -> try again message", "Couldn't read Jupiter Lend" in t, t[:200])
DOWN["down"] = False

# existing commands must keep working
t = reply(run("/peg")).get("text", "")
chk("/peg still replies (Stablecoin Peg)", "STABLECOIN PEG CHECK" in t, t[:200])
scans = bot.topic_id("contract_scans")
sent = run("/pegs", thread=scans)
msgs = [c for c in sent if c["method"] == "sendMessage"]
t = msgs[-1]["params"].get("text", "") if msgs else ""
chk("/pegs still replies in Contract Scans (Market Safety Board, not captured by /peg)",
    bool(t) and "STABLECOIN PEG CHECK" not in t and "LEND HEALTH" not in t and "Contract Scans" not in t, (scans, [c["method"] for c in sent], t[:200]))
chk("/pegs answer is the Stablecoin Peg Check board", "Stablecoin Peg Check" in t or "peg" in t.lower(), t[:300])
chk("/pegs not treated as /peg", not SP.handles("pegs") and not LH.handles("pegs"))
t = reply(run("/solname bonfida.sol")).get("text", "")
chk("/solname still replies", ".SOL NAME CHECK" in t, t[:200])
t = reply(run("/help")).get("text", "")
chk("/help still replies", bool(t))

p = reply(run("/tools"))
t = p.get("text", "")
cbs = [b.get("callback_data") for row in __import__("tools_menu_testutil").expand((p.get("reply_markup") or {}).get("inline_keyboard", [])) for b in row]
chk("/tools shows Lend Health button", "lendhealth:how" in cbs, cbs)
chk("/tools still shows Stablecoin Peg and .SOL buttons", "peg:how" in cbs and "solname:how" in cbs, cbs)
chk("/tools text mentions /lendhealth", "/lendhealth" in t, t[-600:])
chk("/tools text under Telegram limit", len(t) <= 4096, len(t))

MODE["mode"] = "off"
chk("mode off: /lendhealth ignored", not reply(run("/lendhealth " + W_SOL)))
p = reply(run("/tools"))
cbs = [b.get("callback_data") for row in __import__("tools_menu_testutil").expand((p.get("reply_markup") or {}).get("inline_keyboard", [])) for b in row]
chk("/tools hides Lend Health button when off", "lendhealth:how" not in cbs, cbs)
MODE["mode"] = "admins"
chk("mode admins: non-admin ignored", not reply(run("/lendhealth " + W_SOL)))
chk("mode admins: admin answered", "Safe Cushion" in reply(run("/lendhealth " + W_SOL, user=ADMIN)).get("text", ""))
MODE["mode"] = "public"

SENT.clear()
cb = {"id": "cb1", "from": {"id": 778001}, "data": "lendhealth:how",
      "message": {"message_id": 42, "chat": {"id": bot.CHAT_ID}, "message_thread_id": 9, "is_topic_message": True}}
bot.process(bot.load_state(), {"callback_query": cb})
acks = [c for c in SENT if c["method"] == "answerCallbackQuery"]
msgs = [c for c in SENT if c["method"] == "sendMessage"]
chk("menu tap answered", len(acks) == 1)
chk("menu tap posts how-to in same topic", msgs and "LEND HEALTH CHECK" in msgs[-1]["params"]["text"]
    and msgs[-1]["params"].get("message_thread_id") == 9, msgs)

SENT.clear()
cb = {"id": "cb2", "from": {"id": 778002}, "data": "peg:how",
      "message": {"message_id": 43, "chat": {"id": bot.CHAT_ID}, "message_thread_id": 9, "is_topic_message": True}}
bot.process(bot.load_state(), {"callback_query": cb})
msgs = [c for c in SENT if c["method"] == "sendMessage"]
chk("Stablecoin Peg menu tap still works", msgs and "STABLECOIN PEG CHECK" in msgs[-1]["params"]["text"], msgs)

SENT.clear()
bot.process(bot.load_state(), {"message": gmsg("guaranteed profit, dm me", 555002)})
chk("plain scam message without command still moderated", moderated(SENT), [c["method"] for c in SENT])

SENT.clear()
bot.process(bot.load_state(), {"message": gmsg(W_SOL, 555003)})
chk("bare wallet without command is not answered by lend-health",
    not any("LEND HEALTH" in str(c["params"].get("text", "")) for c in SENT), [c["method"] for c in SENT])

# per-user cooldown
MODE["user_cooldown_seconds"] = 20
LH._cool.clear()
u = 991111
run("/lendhealth " + W_SOL, user=u)
second = reply(run("/lendhealth " + W_SOL, user=u))
chk("per-user cooldown suppresses immediate repeat", not second, second)
MODE["user_cooldown_seconds"] = 0

print("\n%d checks, %d failure(s)" % (checks[0], len(fails)))
shutil.rmtree(tmp, ignore_errors=True)
sys.exit(1 if fails else 0)
