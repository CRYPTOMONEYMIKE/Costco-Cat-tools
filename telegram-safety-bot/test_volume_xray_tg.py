#!/usr/bin/env python3
"""Offline checks for /vol /volxray /wash (Volume X-Ray) inside bot.py.
Telegram API mocked, DRY_RUN forced, temp state files, fixture market/trade data (no network). Nothing is posted."""
import json
import os
import shutil
import sys
import tempfile
import time

os.environ["DRY_RUN"] = "1"
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
tmp = tempfile.mkdtemp(prefix="volxray_tg_test_")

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
import volume_xray_tg as VX  # noqa: E402
import stake_check_tg as SC  # noqa: E402
SC.SYNC = True
sys.path.insert(0, "/workspace/tools/volume-xray/tests")
import test_volume_xray as U  # noqa: E402

VX.SYNC = True
MODE = {"mode": "public", "user_cooldown_seconds": 20}
VX.cfg = lambda: dict(MODE)
SENT, LOGS, NET_CALLS = [], [], []
STATE = {"fail": False, "trades_fail": False}


def factory():
    f = U.Fake(fail=STATE["fail"], trades_fail=STATE["trades_fail"])

    class Wrap:
        def __getattr__(self, name):
            fn = getattr(f, name)

            def call(*a, **k):
                NET_CALLS.append((name, a[0] if a else None))
                return fn(*a, **k)
            return call
    return Wrap()


VX.CLIENT_FACTORY = factory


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
JUP = U.JUP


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
    return list(SENT)


def reply(sent):
    s = [c for c in sent if c["method"] == "sendMessage" and str(c["why"]).startswith("command:/")]
    return s[-1]["params"] if s else {}


def label_safe(t):
    import re
    return not re.search(r"@[A-Za-z0-9_]", t) and "http" not in t and "Not financial advice" in t


def moderated(sent):
    return any(c["method"] in ("deleteMessage", "banChatMember") for c in sent)


p = reply(run("/vol", thread=55))
t = p.get("text", "")
chk("/vol -> usage", "VOLUME X-RAY" in t and "/vol <token mint>" in t, t[:300])
chk("/vol label-safe", label_safe(t), t)
chk("/vol replies in same topic", p.get("message_thread_id") == 55, p)
chk("/vol replies to the asker", (p.get("reply_parameters") or {}).get("message_id") == mid[0], p)

sent = run("/vol " + JUP)
t = reply(sent).get("text", "")
chk("/vol <mint> -> ORGANIC for JUP fixture", "ORGANIC VOLUME" in t and "$JUP" in t, t[:400])
chk("/vol <mint> answered, mint not moderated", bool(t) and not moderated(sent), [c["method"] for c in sent])
chk("reply under Telegram limit", 0 < len(t) <= 4096, len(t))

for alias in ("/volxray", "/wash", "/vol@CostcopussycatCCAT_bot"):
    t = reply(run(alias + " " + JUP)).get("text", "")
    chk(alias + " <mint> answered", "ORGANIC VOLUME" in t, t[:200])

sent = run("/vol BONK")
t = reply(sent).get("text", "")
chk("/vol BONK ticker -> real BONK mint", U.BONK in t and "Jupiter-verified" in t, t[:400])
sent = run("/vol $bonk")
chk("/vol $bonk ticker works", U.BONK in reply(sent).get("text", ""), reply(sent).get("text", "")[:300])

sent = run("/vol https://dexscreener.com/solana/" + JUP)
chk("/vol + DexScreener link works, not moderated", "ORGANIC VOLUME" in reply(sent).get("text", "")
    and not moderated(sent), reply(sent).get("text", "")[:200])
sent = run("/vol https://solscan.io/token/" + JUP)
chk("/vol + Solscan link works, not moderated", "ORGANIC VOLUME" in reply(sent).get("text", "")
    and not moderated(sent), reply(sent).get("text", "")[:200])

for q, want in (("demo wash", "LIKELY WASH-TRADED"), ("demo mixed", "MIXED / WATCH CLOSELY"),
                ("demo organic", "ORGANIC VOLUME")):
    NET_CALLS.clear()
    t = reply(run("/vol " + q)).get("text", "")
    chk("/vol " + q + " -> " + want, want in t and "DEMO" in t and NET_CALLS == [], t[:300])

t = reply(run("/vol hello there")).get("text", "")
chk("invalid input -> friendly hint", "not a token mint or ticker" in t, t[:200])
t = reply(run("/vol ZZZZQQ")).get("text", "")
chk("unknown ticker -> not found hint", "No Solana token with the ticker" in t, t[:200])

STATE["fail"] = True
t = reply(run("/vol " + JUP)).get("text", "")
chk("market source down -> unavailable, no verdict", "did not answer" in t and "ORGANIC VOLUME \u2014" not in t
    and "LIKELY WASH" not in t, t[:300])
STATE["fail"] = False
STATE["trades_fail"] = True
t = reply(run("/vol " + JUP)).get("text", "")
chk("trades feed down -> NOT ENOUGH TRADES, never wash", "NOT ENOUGH TRADES YET" in t and "LIKELY WASH" not in t
    and "recent-trades feed did not answer" in t, t[:400])
STATE["trades_fail"] = False

seed = " ".join(["abandon"] * 11 + ["about"])
for label, secret in (("seed phrase", seed), ("seed phrase with leading prose", "my seed phrase is " + seed),
                      ("13-word phrase", " ".join(["abandon"] * 13)),
                      ("prefixed phrase", "seed: " + seed),
                      ("64-hex seed", "a" * 64), ("0x 64-hex", "0x" + "b" * 64),
                      ("128-hex keypair", "c" * 128), ("JSON keypair", json.dumps(list(range(64)))),
                      ("JSON keypair quoted numbers", json.dumps([str(i) for i in range(64)])),
                      ("PEM private key", "-" * 5 + "BEGIN OPENSSH PRIVATE KEY" + "-" * 5),
                      ("xprv", "xprv9s21ZrQH143K3QTDL4LXw2F7HEK3wJUD2nW2nRk4stbPy6cq3jPPqjiChkVvvNKmPGJxWUtg6LnF5kejMRNNU3TGtRBeJgk33yuGBxrMPHi"),
                      ("nsec1", "nsec1vl029mgpspedva04g90vltkh6fvh240zqtv9k0t9af8935ke9laqsnlfe5"),
                      ("64-hex inside Solscan link", "https://solscan.io/token/" + "a" * 64)):
    for cmdname in ("/vol", "/wash"):
        NET_CALLS.clear()
        LOGS.clear()
        SENT.clear()
        bot.process(bot.load_state(), {"message": gmsg(cmdname + " " + secret, 981000 + mid[0])})
        sent = list(SENT)
        t = reply(sent).get("text", "")
        tag = "%s after %s" % (label, cmdname)
        chk(tag + " refused", "NOT checked" in t, t)
        chk(tag + " never echoed", secret.split()[0] not in t and secret[:16] not in t, t)
        chk(tag + " refused before any network call", NET_CALLS == [], NET_CALLS)
        chk(tag + " pasted message delete attempted",
            any(a == "WOULD_deleteMessage" and kw.get("why") == "volxray_secret_paste" for a, kw in LOGS)
            or any(c["method"] == "deleteMessage" for c in sent), LOGS[-5:])
        chk(tag + " not written to logs", secret.split()[0] not in json.dumps(LOGS, default=str), "")
        chk(tag + " reply does not point back to the secret message",
            not (reply(sent).get("reply_parameters") or {}).get("message_id"), reply(sent))

u = 223388
reply(run("/vol " + JUP, user=u))
again = reply(run("/vol " + JUP, user=u))
chk("per-user cooldown suppresses rapid repeat", again == {}, again)
a1 = reply(run("/vol " + JUP, user=ADMIN))
a2 = reply(run("/vol " + JUP, user=ADMIN))
chk("admins skip cooldown", bool(a1) and bool(a2))

MODE["mode"] = "off"
chk("mode off -> /vol ignored (unknown command)", reply(run("/vol " + JUP)) == {})
MODE["mode"] = "admins"
chk("mode admins -> member ignored", reply(run("/vol " + JUP)) == {})
chk("mode admins -> admin served", "ORGANIC VOLUME" in reply(run("/vol " + JUP, user=ADMIN)).get("text", ""))
MODE["mode"] = "public"

SENT.clear()
bot.process(bot.load_state(), {"callback_query": {"id": "cb1", "from": {"id": 555001, "first_name": "T"},
            "data": "volxray:how", "message": gmsg("/tools", 555001, 55)}})
texts = [c["params"].get("text", "") for c in SENT if c["method"] == "sendMessage"]
chk("/tools button tap -> how-to posted", any("/vol <token mint>" in x for x in texts), SENT)
chk("button tap answered", any(c["method"] == "answerCallbackQuery" for c in SENT), SENT)
chk("button tap posts in same topic", any(c["params"].get("message_thread_id") == 55 for c in SENT
                                          if c["method"] == "sendMessage"), SENT)

p = reply(run("/tools"))
kb = __import__("tools_menu_testutil").expand((p.get("reply_markup") or {}).get("inline_keyboard", []))
flat = [b for row in kb for b in row]
chk("/tools shows Volume X-Ray button", any(b.get("callback_data") == "volxray:how" for b in flat), flat)
chk("/tools still shows Stake Check button", any(b.get("callback_data") == "stakecheck:how" for b in flat), flat)
chk("/tools still shows LST Peg button", any(b.get("callback_data") == "lstpeg:how" for b in flat), flat)
chk("/tools text mentions /vol", "Volume X-Ray: /vol" in p.get("text", ""), p.get("text", "")[-700:])
chk("/tools text under Telegram limit", len(p.get("text", "")) <= 4096, len(p.get("text", "")))
print("INFO /tools text length:", len(p.get("text", "")))
MODE["mode"] = "off"
p = reply(run("/tools"))
flat = [b for row in __import__("tools_menu_testutil").expand((p.get("reply_markup") or {}).get("inline_keyboard", [])) for b in row]
chk("button hidden while volume_xray is off", not any(b.get("callback_data") == "volxray:how" for b in flat), flat)
MODE["mode"] = "public"

t = reply(run("/help")).get("text", "")
chk("/help still answered", bool(t), t[:100])
chk("live config volume_xray.mode is public", json.load(open(os.path.join(HERE, "config.json"))).get(
    "volume_xray", {}).get("mode") == "public")

print("RESULT: %s (%d checks, %d failed)" % ("ALL PASS" if not fails else "FAILED: " + ", ".join(fails),
                                           sum(1 for _ in [0]), len(fails)))
shutil.rmtree(tmp, ignore_errors=True)
sys.exit(1 if fails else 0)
