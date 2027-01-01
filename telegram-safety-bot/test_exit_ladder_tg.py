#!/usr/bin/env python3
"""Offline checks for /exitladder /ladder (Exit Ladder) inside bot.py.
Telegram API mocked, DRY_RUN forced, temp state files, no network. Nothing is posted."""
import json
import os
import shutil
import sys
import tempfile
import time

os.environ["DRY_RUN"] = "1"
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
tmp = tempfile.mkdtemp(prefix="exitladder_tg_test_")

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
import exit_ladder_tg as EL  # noqa: E402
import fee_trail_tg as FT  # noqa: E402

EL.SYNC = True
FT.SYNC = True
MODE = {"mode": "public", "user_cooldown_seconds": 10}
EL.cfg = lambda: dict(MODE)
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
uid = [970000]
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


def any_text(sent):
    return " | ".join(c["params"].get("text", "") for c in sent if c["method"] == "sendMessage")


def label_safe(t):
    import re
    return not re.search(r"@[A-Za-z0-9_]", t) and "http" not in t and "Not financial advice" in t


def moderated(sent):
    return any(c["method"] in ("deleteMessage", "banChatMember") for c in sent)


def u16(s):
    return len(s.encode("utf-16-le")) // 2


p = reply(run("/exitladder", thread=55))
t = p.get("text", "")
chk("/exitladder -> how to use", "Exit Ladder" in t and "/exitladder 2000 3" in t and "/exitladder micro" in t, t[:300])
chk("/exitladder label-safe", label_safe(t), t)
chk("/exitladder replies in same topic", p.get("message_thread_id") == 55, p)
chk("/exitladder replies to the asker", (p.get("reply_parameters") or {}).get("message_id") == mid[0], p)

t = reply(run("/ladder")).get("text", "")
chk("/ladder alias -> how to use", "/exitladder 2000 3" in t, t[:200])

for cmdname in ("/exitladder", "/ladder", "/exitladder@CostcopussycatCCAT_bot"):
    t = reply(run(cmdname + " micro")).get("text", "")
    chk(cmdname + " micro -> micro-cap plan", "Micro-Cap Memecoin Launch" in t and "Position size: $59.70" in t
        and "house money" in t, t[:400])

t = reply(run("/exitladder swing")).get("text", "")
chk("/exitladder swing -> 25% stop plan", "Mid-Cap Swing Trade" in t and "25% stop-loss" in t, t[:300])
t = reply(run("/exitladder fomo")).get("text", "")
chk("/exitladder fomo -> red over-size warning", "Over-sized position" in t and "\U0001F534" in t, t[:400])

sent = run("/exitladder 2000 3 stop=25")
t = reply(sent).get("text", "")
chk("/exitladder 2000 3 stop=25 -> custom plan", "Your plan" in t and "25% stop-loss" in t
    and "Position size: $203.04" in t, t[:500])
chk("custom plan not moderated", bool(t) and not moderated(sent), [c["method"] for c in sent])
chk("reply under Telegram limit", 0 < u16(t) <= 4096, u16(t))

t = reply(run("/exitladder 2000 $60 rug scalper")).get("text", "")
chk("dollar max loss + scalper ladder", "$60.00 max loss" in t and "Conservative Scalper" in t, t[:400])
t = reply(run("/exitladder 1000 2 2x:50 5x:25 10x:15")).get("text", "")
chk("custom rungs", "Custom ladder" in t and "sell 50% at 2x" in t and "sell 15% at 10x" in t, t[:600])
t = reply(run("/exitladder 1000 2 2x:80 3x:40")).get("text", "")
chk("rungs over 100% -> validation error shown", "must not exceed 100%" in t, t[:600])
t = reply(run("/exitladder hello")).get("text", "")
chk("bad input -> friendly hint + how to use", "couldn't read the bankroll" in t and "How to use" in t, t[:200])
t = reply(run("/exitladder 2000 3 degen initial")).get("text", "")
chk("two ladders -> friendly hint", "Pick one ladder" in t, t[:200])

seed = " ".join(["abandon"] * 11 + ["about"])
for label, secret in (("seed phrase", seed), ("seed phrase with leading prose", "my seed phrase is " + seed),
                      ("numbered seed phrase", " ".join("%d. abandon" % i for i in range(1, 12)) + " 12. about"),
                      ("15-word phrase", " ".join(["abandon"] * 14 + ["about"])),
                      ("13-word phrase", " ".join(["abandon"] * 13)),
                      ("64-hex seed", "a" * 64), ("0x 64-hex", "0x" + "b" * 64),
                      ("JSON keypair", json.dumps(list(range(64)))),
                      ("PEM private key", "-" * 5 + "BEGIN OPENSSH PRIVATE KEY" + "-" * 5),
                      ("xprv", "xprv9s21ZrQH143K3QTDL4LXw2F7HEK3wJUD2nW2nRk4stbPy6cq3jPPqjiChkVvvNKmPGJxWUtg6LnF5kejMRNNU3TGtRBeJgk33yuGBxrMPHi"),
                      ("base58 private key", "5" + "Kq9x" * 21 + "abc")):
    for cmdname in ("/exitladder", "/ladder"):
        LOGS.clear()
        SENT.clear()
        bot.process(bot.load_state(), {"message": gmsg(cmdname + " " + secret, 981000 + mid[0])})
        sent = list(SENT)
        t = reply(sent).get("text", "")
        tag = "%s after %s" % (label, cmdname)
        # KEP-591b (Dec 30 2026): in the group, Group Scam Guard now deletes a seed/key paste first and warns the
        # poster by private DM (gsg_seed_notice_dm); no STOP / refusal reply is posted in the group.
        chk(tag + " refused", any(c["method"] == "deleteMessage" and "gsg_seed" in str(c["why"]) for c in sent)
            and any(c["method"] == "sendMessage" and "gsg_seed_notice" in str(c["why"]) for c in sent)
            and not any(c["method"] == "sendMessage" and str(c["why"]).startswith("command:") for c in sent), [(c["method"], c["why"]) for c in sent])
        chk(tag + " never echoed", secret.split()[0] not in t and secret[:16] not in t, t[:200])
        chk(tag + " pasted message delete attempted",
            any(a == "WOULD_deleteMessage" and kw.get("why") == "exitladder_secret_paste" for a, kw in LOGS)
            or any(c["method"] == "deleteMessage" and c["why"] == "exitladder_secret_paste" for c in sent)
            or any(a == "GSG_SEED_DELETED" and kw.get("deleted") for a, kw in LOGS), LOGS[-5:])
        chk(tag + " not written to logs", secret.split()[0] not in json.dumps(LOGS, default=str), "")
        chk(tag + " reply does not point back to the secret message",
            not (reply(sent).get("reply_parameters") or {}).get("message_id"), reply(sent))

# Existing commands must be unchanged.
sent = run("/exit")
chk("bare /exit is NOT taken over by Exit Ladder", "Exit Ladder" not in any_text(sent), any_text(sent)[:200])
t = any_text(run("/feetrail"))
chk("/feetrail still answered by Fee Trail", "FEE TRAIL" in t, t[:200])
t = reply(run("/tools")).get("text", "")
chk("/tools still answered", "FREE COSTCO CAT TOOLS" in t, t[:100])

u = 223399
reply(run("/exitladder micro", user=u))
again = reply(run("/exitladder micro", user=u))
chk("per-user cooldown suppresses rapid repeat", again == {}, again)
a1 = reply(run("/exitladder micro", user=ADMIN))
a2 = reply(run("/exitladder micro", user=ADMIN))
chk("admins skip cooldown", bool(a1) and bool(a2))

MODE["mode"] = "off"
chk("mode off -> /exitladder ignored (unknown command)", reply(run("/exitladder micro")) == {})
chk("mode off -> /ladder ignored", reply(run("/ladder micro")) == {})
MODE["mode"] = "admins"
chk("mode admins -> member ignored", reply(run("/exitladder micro")) == {})
chk("mode admins -> admin served", "Micro-Cap" in reply(run("/exitladder micro", user=ADMIN)).get("text", ""))
MODE["mode"] = "public"

SENT.clear()
bot.process(bot.load_state(), {"callback_query": {"id": "cb1", "from": {"id": 555001, "first_name": "T"},
            "data": "exitladder:how", "message": gmsg("/tools", 555001, 55)}})
texts = [c["params"].get("text", "") for c in SENT if c["method"] == "sendMessage"]
chk("/tools button tap -> how-to posted", any("/exitladder 2000 3" in x for x in texts), SENT)
chk("button tap answered", any(c["method"] == "answerCallbackQuery" for c in SENT), SENT)
chk("button tap posts in same topic", any(c["params"].get("message_thread_id") == 55 for c in SENT
                                          if c["method"] == "sendMessage"), SENT)
SENT.clear()
bot.process(bot.load_state(), {"callback_query": {"id": "cb2", "from": {"id": 555002, "first_name": "T"},
            "data": "feetrail:how", "message": gmsg("/tools", 555002, 55)}})
texts = [c["params"].get("text", "") for c in SENT if c["method"] == "sendMessage"]
chk("Fee Trail /tools button still works", any("/feetrail" in x for x in texts), SENT)

p = reply(run("/tools"))
kb = __import__("tools_menu_testutil").expand((p.get("reply_markup") or {}).get("inline_keyboard", []))
flat = [b for row in kb for b in row]
chk("/tools shows Exit Ladder button", any(b.get("callback_data") == "exitladder:how" for b in flat), flat)
chk("/tools still shows Fee Trail button", any(b.get("callback_data") == "feetrail:how" for b in flat), flat)
chk("/tools still shows Volume X-Ray button", any(b.get("callback_data") == "volxray:how" for b in flat), flat)
mt = p.get("text", "")
chk("/tools text mentions /exitladder", "Exit Ladder: /exitladder" in mt, mt[-700:])
chk("/tools text mentions /feetrail", "Fee Trail: /feetrail" in mt, mt[-700:])
chk("/tools text under 4,096 (chars)", len(mt) <= 4096, len(mt))
chk("/tools text under 4,096 (UTF-16 units, Telegram's count)", u16(mt) <= 4096, u16(mt))
chk("/tools text cleanly under limit (>= 150 UTF-16 units spare)", u16(mt) <= 4096 - 150, u16(mt))
chk("/tools header keeps the seed-phrase warning", "never share your seed phrase" in mt, mt[:300])
print("INFO /tools text length: %d chars, %d UTF-16 units" % (len(mt), u16(mt)))
MODE["mode"] = "off"
p = reply(run("/tools"))
flat = [b for row in __import__("tools_menu_testutil").expand((p.get("reply_markup") or {}).get("inline_keyboard", [])) for b in row]
chk("button hidden while exit_ladder is off", not any(b.get("callback_data") == "exitladder:how" for b in flat), flat)
chk("menu text hidden while exit_ladder is off", "Exit Ladder: /exitladder" not in p.get("text", ""))
MODE["mode"] = "public"

t = reply(run("/help")).get("text", "")
chk("/help still answered", bool(t), t[:100])
chk("live config exit_ladder.mode is public", json.load(open(os.path.join(HERE, "config.json"))).get(
    "exit_ladder", {}).get("mode") == "public")

print("RESULT: %s (%d checks, %d failed)" % ("ALL PASS" if not fails else "FAILED: " + ", ".join(fails),
                                           checks[0], len(fails)))
shutil.rmtree(tmp, ignore_errors=True)
sys.exit(1 if fails else 0)
