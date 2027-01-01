#!/usr/bin/env python3
"""Phase 16 wiring suite: /nonce (+ aliases /nonces, /noncecheck) in the live Costco Cat bot.

Offline only: safety_tools.nonce_reply is stubbed for routing tests, and bot sends/deletes are captured,
so nothing is posted to Telegram. Run: python3 test_phase16_tools.py
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import bot
import features
import phase9a_tools
import safety_tools
import watch_bot

PASS = FAIL = 0


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
    else:
        FAIL += 1
        print(f"FAIL: {name}" + (f" ({detail})" if detail else ""))


SEED = "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about"
WALLET = "11111111111111111111111111111111"
STOP = safety_tools.NONCE_STOP_PREFIX


def run_all():
    # --- package + wrappers ---
    check("nonce_reply usage on bare /nonce", "/nonce" in safety_tools.nonce_reply(""))
    r = safety_tools.nonce_reply(SEED)
    check("nonce_reply seed -> STOP", r.startswith(STOP), r[:60])
    check("nonce_reply STOP never echoes seed", "abandon" not in r)
    r = safety_tools.nonce_reply("x", raw="/nonces " + SEED + " extra")
    check("nonce_reply raw full text seed -> STOP", r.startswith(STOP) and "abandon" not in r)
    long_pad = "word " * 300
    check("nonce_reply secret after long padding still STOP (no truncation)",
          safety_tools.nonce_reply(long_pad + SEED).startswith(STOP))
    check("nonce_secret_pasted seed", safety_tools.nonce_secret_pasted(SEED))
    check("nonce_secret_pasted public wallet false", not safety_tools.nonce_secret_pasted(WALLET))

    # --- registration ---
    check("features.NET_CMDS has nonce", "nonce" in features.NET_CMDS)
    check("features.TOOL_CMDS has nonce", "nonce" in features.TOOL_CMDS)
    check("features.handles nonce", features.handles("nonce"))
    for c in ("/nonce", "/nonces", "/noncecheck", "/nonce@CostcopussycatCCAT_bot " + SEED, "/nonce " + SEED):
        check(f"bot.CMD_SHAPE treats {c[:24]!r} as a command", bool(bot.CMD_SHAPE.match(c)))
    check("watch_bot USAGE lists /nonce", "/nonce" in watch_bot.USAGE)
    with open(os.path.join(HERE, "config.json"), encoding="utf-8") as fh:
        h = json.load(fh)["text"]["help"]
    check("config.json /help lists /nonce", "/nonce" in h)

    # --- recent.jsonl redaction ---
    for t in ("/nonce " + SEED, "/nonces " + SEED, "/noncecheck@CostcopussycatCCAT_bot " + SEED):
        rr = phase9a_tools.redact_secrets_for_log(t)
        check(f"recent.jsonl redacts {t[:14]!r}", "abandon" not in rr and "redacted" in rr, rr)
    check("recent.jsonl keeps public /nonce wallet", phase9a_tools.redact_secrets_for_log("/nonce " + WALLET) == "/nonce " + WALLET)
    check("bot._recent_safe_text redacts /nonce seed", "abandon" not in bot._recent_safe_text("/nonce " + SEED))

    # --- group routing (captured sends, stubbed reply) ---
    sent, deleted, calls = [], [], []
    orig = {k: getattr(bot, k) for k in ("send", "act", "log")}
    o_forum, o_scans, o_priv, o_reply, o_sync = bot.forum_on, bot.in_scans, bot.is_privileged, safety_tools.nonce_reply, features.SYNC
    o_redirect = features.tool_redirect
    redirects = []
    state = {"scans": True}
    try:
        bot.send = lambda text, why, reply_to=None, **kw: sent.append((text, why)) or {"ok": True, "result": {"message_id": 1}}
        bot.act = lambda method, why, **kw: deleted.append((method, why, kw)) or {"ok": True}
        bot.log = lambda *a, **kw: None
        bot.forum_on = lambda: True
        bot.in_scans = lambda msg: state["scans"]
        bot.is_privileged = lambda msg: False
        features.tool_redirect = lambda b, msg, cmd: redirects.append(cmd)
        features.SYNC = True

        def fake_reply(arg="", raw=None):
            calls.append(arg)
            return (STOP + " stub") if safety_tools.nonce_secret_pasted(arg) else "NONCE_OK " + arg
        safety_tools.nonce_reply = fake_reply

        mid = [1000]

        def group(text, uid):
            mid[0] += 1
            msg = {"message_id": mid[0], "text": text, "from": {"id": uid, "first_name": "T"},
                   "chat": {"id": bot.CHAT_ID, "type": "supergroup"}}
            return bot.handle_command({}, msg)

        state["scans"] = True
        check("/nonce <wallet> in Contract Scans handled", group("/nonce " + WALLET, 501) is True)
        check("/nonce reply sent", any(t == "NONCE_OK " + WALLET and w == "command:/nonce" for t, w in sent), sent)
        sent.clear()
        group("/nonces " + WALLET, 502)
        check("/nonces alias routed to /nonce", any(w == "command:/nonce" for _, w in sent), sent)
        sent.clear()
        group("/noncecheck " + WALLET, 503)
        check("/noncecheck alias routed to /nonce", any(w == "command:/nonce" for _, w in sent), sent)
        sent.clear(); deleted.clear()
        group("/nonce " + SEED, 504)
        check("group seed paste -> STOP reply", any(t.startswith(STOP) for t, _ in sent), sent)
        check("group STOP never echoes seed", all("abandon" not in t for t, _ in sent))
        check("group seed paste -> user message deleted", any(m == "deleteMessage" and kw.get("message_id") == mid[0] for m, _, kw in deleted), deleted)
        sent.clear(); deleted.clear()
        group("/nonce " + WALLET, 505)
        check("normal /nonce reply does not delete user message", not any(m == "deleteMessage" for m, _, _ in deleted))

        state["scans"] = False
        sent.clear(); redirects.clear()
        group("/nonce " + WALLET, 506)
        check("/nonce outside Contract Scans -> redirect", redirects == ["nonce"], redirects)
        sent.clear(); deleted.clear(); redirects.clear()
        group("/nonce " + SEED, 507)
        check("seed paste outside Contract Scans -> STOP (not redirect)", any(t.startswith(STOP) for t, _ in sent) and not redirects, (sent, redirects))
        check("seed paste outside Contract Scans -> deleted", any(m == "deleteMessage" for m, _, _ in deleted))

        state["scans"] = True
        sent.clear()
        group("/nonce " + WALLET, 508)
        n1 = len(sent)
        group("/nonce " + WALLET, 508)
        check("per-user 20 s gap still applies to normal /nonce", len(sent) == n1, sent)
        sent.clear()
        group("/nonce " + SEED, 508)
        check("seed paste during gap still gets STOP", any(t.startswith(STOP) for t, _ in sent), sent)
    finally:
        for k, v in orig.items():
            setattr(bot, k, v)
        bot.forum_on, bot.in_scans, bot.is_privileged = o_forum, o_scans, o_priv
        safety_tools.nonce_reply = o_reply
        features.SYNC = o_sync
        features.tool_redirect = o_redirect

    # --- DM routing (captured sends) ---
    dm = []
    o_send, o_log, o_dry, o_reply = bot.send, bot.log, getattr(bot, "DRY_RUN", False), safety_tools.nonce_reply
    try:
        bot.send = lambda text, why, reply_to=None, chat_id=None, **kw: dm.append((text, why, chat_id)) or {"ok": True, "result": {"message_id": 1}}
        bot.log = lambda *a, **kw: None
        bot.DRY_RUN = True   # run DM jobs inline

        def fake_reply(arg="", raw=None):
            return (STOP + " stub") if safety_tools.nonce_secret_pasted(arg) else "NONCE_OK " + arg
        safety_tools.nonce_reply = fake_reply

        def private(text, uid):
            return watch_bot.handle_private(bot, {"message_id": 5, "text": text, "from": {"id": uid, "first_name": "T"},
                                                  "chat": {"id": uid, "type": "private"}})
        check("DM /nonce handled", private("/nonce " + WALLET, 601) is True)
        check("DM /nonce reply sent", any(t == "NONCE_OK " + WALLET and w == "private:/nonce" and c == 601 for t, w, c in dm), dm)
        dm.clear()
        check("DM /noncecheck alias handled", private("/noncecheck " + WALLET, 602) is True)
        check("DM alias reply sent", any(w == "private:/nonce" for _, w, _ in dm), dm)
        dm.clear()
        private("/nonces " + SEED, 603)
        check("DM seed paste -> STOP, no echo", any(t.startswith(STOP) for t, _, _ in dm) and all("abandon" not in t for t, _, _ in dm), dm)
    finally:
        bot.send, bot.log, bot.DRY_RUN = o_send, o_log, o_dry
        safety_tools.nonce_reply = o_reply

    total = PASS + FAIL
    print(f"test_phase16_tools.py: {PASS}/{total} passed — FAILS: {FAIL}")
    sys.exit(0 if FAIL == 0 else 1)


if __name__ == "__main__":
    run_all()
