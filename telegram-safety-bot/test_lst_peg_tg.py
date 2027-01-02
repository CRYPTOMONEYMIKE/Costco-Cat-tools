#!/usr/bin/env python3
"""Offline checks for /lst /lstpeg (LST Peg Check) inside bot.py.
Telegram API mocked, DRY_RUN forced, temp state files, fake chain/price data (no network). Nothing is posted."""
import json
import os
import sys
import tempfile
import time

os.environ["DRY_RUN"] = "1"
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
tmp = tempfile.mkdtemp(prefix="lstpeg_tg_test_")

import bot  # noqa: E402
import shutil  # noqa: E402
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
import lst_peg_tg as LP  # noqa: E402
import stable_peg_tg as SP  # noqa: E402
SP.SYNC = True
sys.path.insert(0, "/workspace/tools/lst-peg/tests")
import test_lst_peg as U  # noqa: E402  (fixture helpers)
from lp.catalog import CURATED_LSTS  # noqa: E402

LP.SYNC = True
MODE = {"mode": "public", "user_cooldown_seconds": 20}
LP.cfg = lambda: dict(MODE)
SENT = []
LOGS = []
NET_CALLS = []
STATE = {"fail": False, "client": None}


def factory():
    c = U.curated_client()
    c.fail = STATE["fail"]
    orig_calls = c.calls

    class Wrap:
        def __getattr__(self, name):
            fn = getattr(c, name)

            def call(*a, **k):
                NET_CALLS.append((name, a[0] if a else None))
                return fn(*a, **k)
            return call
    STATE["client"] = orig_calls
    return Wrap()


LP.CLIENT_FACTORY = factory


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
uid = [960000]
fails = []
JITO_MINT = CURATED_LSTS[0]["mint"]
JITO_POOL = CURATED_LSTS[0]["pool"]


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


p = reply(run("/lst", thread=55))
t = p.get("text", "")
chk("/lst -> overview of all curated LSTs", "All curated LSTs" in t and "JitoSOL" in t and "mSOL" in t and "INF" in t, t[:300])
chk("/lst label-safe", label_safe(t), t)
chk("/lst replies in same topic", p.get("message_thread_id") == 55, p)
chk("/lst replies to the asker", (p.get("reply_parameters") or {}).get("message_id") == mid[0], p)
chk("/lst reply under Telegram limit", 0 < len(t) <= 4096, len(t))

t = reply(run("/lst JitoSOL")).get("text", "")
chk("/lst JitoSOL -> Healthy / Normal", "JitoSOL" in t and "Healthy / Normal" in t, t[:300])
t = reply(run("/lst mSOL 10")).get("text", "")
chk("/lst mSOL 10 -> Sell Now vs Unstake", "Sell Now vs Unstake for 10 mSOL" in t, t[:600])
sent = run("/lstpeg bSOL")
chk("/lstpeg alias works", "bSOL" in reply(sent).get("text", ""), reply(sent).get("text", "")[:200])
sent = run("/lst " + JITO_MINT)
chk("/lst <mint> answered, mint not moderated", "JitoSOL" in reply(sent).get("text", "") and
    not any(c["method"] in ("deleteMessage", "banChatMember") for c in sent), [c["method"] for c in sent])
sent = run("/lstpeg https://solscan.io/account/" + JITO_POOL)
chk("/lstpeg + Solscan pool link works, not moderated", "JitoSOL" in reply(sent).get("text", "") and
    not any(c["method"] in ("deleteMessage", "banChatMember") for c in sent), [c["method"] for c in sent])
t = reply(run("/lst@CostcopussycatCCAT_bot INF")).get("text", "")
chk("/lst@bot INF -> Market Price Only", "Market Price Only" in t, t[:300])
t = reply(run("/lst hello")).get("text", "")
chk("invalid input -> friendly hint", "not a known LST ticker" in t, t)

STATE["fail"] = True
t = reply(run("/lst JitoSOL")).get("text", "")
chk("RPC failure -> Couldn't Check, never Healthy", "Couldn't Check" in t and "Healthy" not in t, t)
STATE["fail"] = False

seed = " ".join(["abandon"] * 11 + ["about"])
for label, secret in (("seed phrase", seed), ("seed phrase with leading prose", "my seed phrase is " + seed),
                      ("13-word phrase", " ".join(["abandon"] * 13)),
                      ("64-hex seed", "a" * 64), ("0x 64-hex", "0x" + "b" * 64),
                      ("128-hex keypair", "c" * 128), ("JSON keypair", json.dumps(list(range(64)))),
                      ("JSON keypair quoted numbers", json.dumps([str(i) for i in range(64)])),
                      ("PEM private key", "-" * 5 + "BEGIN OPENSSH PRIVATE KEY" + "-" * 5),
                      ("xprv", "xprv9s21ZrQH143K3QTDL4LXw2F7HEK3wJUD2nW2nRk4stbPy6cq3jPPqjiChkVvvNKmPGJxWUtg6LnF5kejMRNNU3TGtRBeJgk33yuGBxrMPHi"),
                      ("nsec1", "nsec1vl029mgpspedva04g90vltkh6fvh240zqtv9k0t9af8935ke9laqsnlfe5")):
    NET_CALLS.clear()
    LOGS.clear()
    SENT.clear()
    bot.process(bot.load_state(), {"message": gmsg("/lst " + secret, 981000 + mid[0])})
    sent = list(SENT)
    t = reply(sent).get("text", "")
    # KEP-591b (Dec 30 2026): in the group, Group Scam Guard now deletes a seed/key paste first and warns the
    # poster by private DM (gsg_seed_notice_dm); no STOP / refusal reply is posted in the group.
    chk(label + " refused", any(c["method"] == "deleteMessage" and "gsg_seed" in str(c["why"]) for c in sent)
        and any(c["method"] == "sendMessage" and "gsg_seed_notice" in str(c["why"]) for c in sent)
        and not any(c["method"] == "sendMessage" and str(c["why"]).startswith("command:") for c in sent), [(c["method"], c["why"]) for c in sent])
    chk(label + " never echoed", secret.split()[0] not in t and secret[:16] not in t, t)
    chk(label + " refused before any network call", NET_CALLS == [], NET_CALLS)
    chk(label + " pasted message delete attempted", any(a == "WOULD_deleteMessage" and kw.get("why") == "lstpeg_secret_paste"
                                                        for a, kw in LOGS) or
        any(c["method"] == "deleteMessage" for c in sent), LOGS[-5:])
    chk(label + " not written to logs", secret.split()[0] not in json.dumps(LOGS, default=str), "")
    chk(label + " reply does not point back to the secret message",
        not (reply(sent).get("reply_parameters") or {}).get("message_id"), reply(sent))

u = 223377
reply(run("/lst JitoSOL", user=u))
again = reply(run("/lst JitoSOL", user=u))
chk("per-user cooldown suppresses rapid repeat", again == {}, again)
a1 = reply(run("/lst JitoSOL", user=ADMIN))
a2 = reply(run("/lst JitoSOL", user=ADMIN))
chk("admins skip cooldown", bool(a1) and bool(a2))

MODE["mode"] = "off"
chk("mode off -> /lst ignored (unknown command)", reply(run("/lst JitoSOL")) == {})
MODE["mode"] = "admins"
chk("mode admins -> member ignored", reply(run("/lst JitoSOL")) == {})
chk("mode admins -> admin served", "JitoSOL" in reply(run("/lst JitoSOL", user=ADMIN)).get("text", ""))
MODE["mode"] = "public"

SENT.clear()
bot.process(bot.load_state(), {"callback_query": {"id": "cb1", "from": {"id": 555001, "first_name": "T"},
            "data": "lstpeg:how", "message": gmsg("/tools", 555001, 55)}})
texts = [c["params"].get("text", "") for c in SENT if c["method"] == "sendMessage"]
chk("/tools button tap -> how-to posted", any("/lst JitoSOL" in x for x in texts), SENT)
chk("button tap answered", any(c["method"] == "answerCallbackQuery" for c in SENT), SENT)

p = reply(run("/tools"))
kb = __import__("tools_menu_testutil").expand((p.get("reply_markup") or {}).get("inline_keyboard", []))
flat = [b for row in kb for b in row]
chk("/tools shows LST Peg button", any(b.get("callback_data") == "lstpeg:how" for b in flat), flat)
chk("/tools still shows Program Guard button", any(b.get("callback_data") == "pguard:how" for b in flat), flat)
chk("/tools still shows Honest Bags button", any(b.get("callback_data") == "bags:how" for b in flat), flat)
chk("/tools text mentions /lst", "/lst [ticker or mint]" in p.get("text", ""), p.get("text", "")[-700:])
chk("/tools text under Telegram limit", len(p.get("text", "")) <= 4096, len(p.get("text", "")))
print("INFO /tools text length:", len(p.get("text", "")))
MODE["mode"] = "off"
p = reply(run("/tools"))
flat = [b for row in __import__("tools_menu_testutil").expand((p.get("reply_markup") or {}).get("inline_keyboard", [])) for b in row]
chk("button hidden while lst_peg is off", not any(b.get("callback_data") == "lstpeg:how" for b in flat), flat)
MODE["mode"] = "public"

t = reply(run("/help")).get("text", "")
chk("/help still answered", bool(t), t[:100])
t = reply(run("/peg")).get("text", "")
chk("/peg (Stablecoin Peg) still answered separately", bool(t) and "LST PEG" not in t, t[:200])
chk("only read calls used", all(c[0] in ("get_account", "get_multiple_accounts", "get_epoch", "get_prices")
                                for c in NET_CALLS), NET_CALLS)

print("RESULT: %s" % ("ALL PASS" if not fails else "FAILED: " + ", ".join(fails)))
sys.exit(1 if fails else 0)
