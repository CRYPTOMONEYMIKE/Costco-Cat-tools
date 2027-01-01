#!/usr/bin/env python3
"""Offline checks for /feetrail /feetrace (Fee Trail) inside bot.py.
Telegram API mocked, DRY_RUN forced, temp state files, fake RPC/market data (no network). Nothing is posted."""
import json
import os
import shutil
import sys
import tempfile
import time

os.environ["DRY_RUN"] = "1"
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
tmp = tempfile.mkdtemp(prefix="feetrail_tg_test_")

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
import fee_trail_tg as FT  # noqa: E402
import volume_xray_tg as VX  # noqa: E402
VX.SYNC = True
sys.path.insert(0, "/workspace/tools/fee-trail/tests")
sys.path.insert(0, "/workspace/tools/fee-trail")
import test_fee_trail as U  # noqa: E402
from ft.net import FeeTrailClient  # noqa: E402
from ft.pda import bonding_curve_pda, creator_vault_pda, sharing_config_pda  # noqa: E402
from ft.constants import DEFAULT_PUBKEY, PUMP_FEES_PROGRAM_ID, PUMP_PROGRAM_ID  # noqa: E402

FT.SYNC = True
MODE = {"mode": "public", "user_cooldown_seconds": 20}
FT.cfg = lambda: dict(MODE)
SENT, LOGS, NET_CALLS = [], [], []
STATE = {"down": False}

MINT = U.MINT
CREATOR = U.CREATOR
SHARE_MINT = U.key(13)
SP = sharing_config_pda(SHARE_MINT)[0]
ACCOUNTS = {
    bonding_curve_pda(MINT)[0]: U.acct(U.build_curve(166, CREATOR), PUMP_PROGRAM_ID, 2_000_000),
    creator_vault_pda(CREATOR)[0]: U.acct(b"", DEFAULT_PUBKEY, 1_284_000_000 + 329_600, space=0),
    bonding_curve_pda(SHARE_MINT)[0]: U.acct(U.build_curve(206, SP, complete=True), PUMP_PROGRAM_ID, 1),
    SP: U.acct(U.build_sharing(SHARE_MINT, U.key(33), False, [(U.key(31), 6000), (U.key(32), 4000)]),
               PUMP_FEES_PROGRAM_ID, 1_000_000),
}


def factory():
    f = U.Fake(ACCOUNTS, down=STATE["down"],
               market=[{"baseToken": {"address": MINT, "name": "Trail", "symbol": "TRL"},
                        "quoteToken": {"address": U.WSOL}, "priceUsd": "0.01", "priceNative": "0.0001",
                        "liquidity": {"usd": 1000}}])

    def spy(url, payload, timeout):
        NET_CALLS.append(url)
        return f(url, payload, timeout)
    return FeeTrailClient(transport=spy)


FT.CLIENT_FACTORY = factory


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


p = reply(run("/feetrail", thread=55))
t = p.get("text", "")
chk("/feetrail -> usage", "FEE TRAIL" in t and "/feetrail <coin mint>" in t, t[:300])
chk("/feetrail label-safe", label_safe(t), t)
chk("/feetrail replies in same topic", p.get("message_thread_id") == 55, p)
chk("/feetrail replies to the asker", (p.get("reply_parameters") or {}).get("message_id") == mid[0], p)

sent = run("/feetrail " + MINT)
t = reply(sent).get("text", "")
chk("/feetrail <mint> -> single creator", "100% of creator fees go to one wallet" in t and "$TRL" in t, t[:400])
chk("/feetrail <mint> unclaimed minus rent", "Unclaimed in creator vault: 1.284 SOL" in t, t[:600])
chk("/feetrail <mint> answered, mint not moderated", bool(t) and not moderated(sent), [c["method"] for c in sent])
chk("reply under Telegram limit", 0 < len(t) <= 4096, len(t))

for alias in ("/feetrace", "/feetrail@CostcopussycatCCAT_bot"):
    t = reply(run(alias + " " + MINT)).get("text", "")
    chk(alias + " <mint> answered", "100% of creator fees go to one wallet" in t, t[:200])

t = reply(run("/feetrail " + SHARE_MINT)).get("text", "")
chk("/feetrail sharing coin -> 60/40 split, admin active", "60%" in t and "40%" in t
    and "Admin is still active" in t, t[:500])

for link in ("https://pump.fun/coin/" + MINT, "https://dexscreener.com/solana/" + MINT,
             "https://solscan.io/token/" + MINT):
    sent = run("/feetrail " + link)
    chk("/feetrail + link works, not moderated: " + link.split("/")[2],
        "100% of creator fees go to one wallet" in reply(sent).get("text", "") and not moderated(sent),
        [c["method"] for c in sent])

for q, want in (("demo single", "100% of creator fees go to one wallet"), ("demo sharing", "split can still change"),
                ("demo locked", "locked split")):
    NET_CALLS.clear()
    t = reply(run("/feetrail " + q)).get("text", "")
    chk("/feetrail " + q + " -> " + want, want in t and "DEMO" in t and NET_CALLS == [], t[:300])
t = reply(run("/feetrail demo")).get("text", "")
chk("/feetrail demo -> demo list", "offline demos" in t, t[:200])

t = reply(run("/feetrail hello there")).get("text", "")
chk("invalid input -> friendly hint", "not a coin address" in t, t[:200])
t = reply(run("/feetrail " + U.WSOL)).get("text", "")
chk("non-pump mint -> Not a Pump.fun bonding-curve token", "Not a Pump.fun bonding-curve token" in t, t[:300])

STATE["down"] = True
t = reply(run("/feetrail " + MINT)).get("text", "")
chk("RPC down -> honest error, never fake $0", "Couldn't read this coin right now" in t and "$0" not in t
    and "no fees" not in t.lower(), t[:300])
STATE["down"] = False

seed = " ".join(["abandon"] * 11 + ["about"])
for label, secret in (("seed phrase", seed), ("seed phrase with leading prose", "my seed phrase is " + seed),
                      ("numbered seed phrase", " ".join("%d. abandon" % i for i in range(1, 12)) + " 12. about"),
                      ("15-word phrase", " ".join(["abandon"] * 14 + ["about"])),
                      ("13-word phrase", " ".join(["abandon"] * 13)),
                      ("prefixed phrase", "seed: " + seed),
                      ("64-hex seed", "a" * 64), ("0x 64-hex", "0x" + "b" * 64),
                      ("128-hex keypair", "c" * 128), ("JSON keypair", json.dumps(list(range(64)))),
                      ("JSON keypair quoted numbers", json.dumps([str(i) for i in range(64)])),
                      ("PEM private key", "-" * 5 + "BEGIN OPENSSH PRIVATE KEY" + "-" * 5),
                      ("xprv", "xprv9s21ZrQH143K3QTDL4LXw2F7HEK3wJUD2nW2nRk4stbPy6cq3jPPqjiChkVvvNKmPGJxWUtg6LnF5kejMRNNU3TGtRBeJgk33yuGBxrMPHi"),
                      ("nsec1", "nsec1vl029mgpspedva04g90vltkh6fvh240zqtv9k0t9af8935ke9laqsnlfe5"),
                      ("64-hex inside Solscan link", "https://solscan.io/token/" + "a" * 64)):
    for cmdname in ("/feetrail", "/feetrace"):
        NET_CALLS.clear()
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
        chk(tag + " never echoed", secret.split()[0] not in t and secret[:16] not in t, t)
        chk(tag + " refused before any network call", NET_CALLS == [], NET_CALLS)
        chk(tag + " pasted message delete attempted",
            any(a == "WOULD_deleteMessage" and kw.get("why") == "feetrail_secret_paste" for a, kw in LOGS)
            or any(c["method"] == "deleteMessage" for c in sent), LOGS[-5:])
        chk(tag + " not written to logs", secret.split()[0] not in json.dumps(LOGS, default=str), "")
        chk(tag + " reply does not point back to the secret message",
            not (reply(sent).get("reply_parameters") or {}).get("message_id"), reply(sent))

# Existing /fees commands must be unchanged by this build.
t = any_text(run("/fees"))
chk("bare /fees still answered by the existing gas-fee command (not Fee Trail)", bool(t) and "FEE TRAIL" not in t, t[:200])

u = 223399
reply(run("/feetrail " + MINT, user=u))
again = reply(run("/feetrail " + MINT, user=u))
chk("per-user cooldown suppresses rapid repeat", again == {}, again)
a1 = reply(run("/feetrail " + MINT, user=ADMIN))
a2 = reply(run("/feetrail " + MINT, user=ADMIN))
chk("admins skip cooldown", bool(a1) and bool(a2))

MODE["mode"] = "off"
chk("mode off -> /feetrail ignored (unknown command)", reply(run("/feetrail " + MINT)) == {})
MODE["mode"] = "admins"
chk("mode admins -> member ignored", reply(run("/feetrail " + MINT)) == {})
chk("mode admins -> admin served", "FEE TRAIL" in reply(run("/feetrail " + MINT, user=ADMIN)).get("text", ""))
MODE["mode"] = "public"

SENT.clear()
bot.process(bot.load_state(), {"callback_query": {"id": "cb1", "from": {"id": 555001, "first_name": "T"},
            "data": "feetrail:how", "message": gmsg("/tools", 555001, 55)}})
texts = [c["params"].get("text", "") for c in SENT if c["method"] == "sendMessage"]
chk("/tools button tap -> how-to posted", any("/feetrail <coin mint>" in x for x in texts), SENT)
chk("button tap answered", any(c["method"] == "answerCallbackQuery" for c in SENT), SENT)
chk("button tap posts in same topic", any(c["params"].get("message_thread_id") == 55 for c in SENT
                                          if c["method"] == "sendMessage"), SENT)

p = reply(run("/tools"))
kb = __import__("tools_menu_testutil").expand((p.get("reply_markup") or {}).get("inline_keyboard", []))
flat = [b for row in kb for b in row]
chk("/tools shows Fee Trail button", any(b.get("callback_data") == "feetrail:how" for b in flat), flat)
chk("/tools still shows Volume X-Ray button", any(b.get("callback_data") == "volxray:how" for b in flat), flat)
chk("/tools still shows Stake Check button", any(b.get("callback_data") == "stakecheck:how" for b in flat), flat)
chk("/tools text mentions /feetrail", "Fee Trail: /feetrail" in p.get("text", ""), p.get("text", "")[-700:])
chk("/tools text under Telegram limit", len(p.get("text", "")) <= 4096, len(p.get("text", "")))
print("INFO /tools text length:", len(p.get("text", "")))
MODE["mode"] = "off"
p = reply(run("/tools"))
flat = [b for row in __import__("tools_menu_testutil").expand((p.get("reply_markup") or {}).get("inline_keyboard", [])) for b in row]
chk("button hidden while fee_trail is off", not any(b.get("callback_data") == "feetrail:how" for b in flat), flat)
chk("menu text hidden while fee_trail is off", "Fee Trail: /feetrail" not in p.get("text", ""))
MODE["mode"] = "public"

t = reply(run("/help")).get("text", "")
chk("/help still answered", bool(t), t[:100])
chk("live config fee_trail.mode is public", json.load(open(os.path.join(HERE, "config.json"))).get(
    "fee_trail", {}).get("mode") == "public")

print("RESULT: %s (%d checks, %d failed)" % ("ALL PASS" if not fails else "FAILED: " + ", ".join(fails),
                                           checks[0], len(fails)))
shutil.rmtree(tmp, ignore_errors=True)
sys.exit(1 if fails else 0)
