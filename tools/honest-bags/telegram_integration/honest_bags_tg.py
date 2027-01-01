#!/usr/bin/env python3
"""/bags <public wallet> (aliases /honestbags, /realvalue) for the Costco Cat group (Dec 25 2026).

Runs honest-bags (/workspace/tools/honest-bags): "Your wallet says $X on paper. How much could you really walk
away with if you sold?" Reads a PUBLIC wallet's SOL + token balances (read-only public RPC), prices them
(DexScreener cross-checked with Jupiter price), asks Jupiter for live sell quotes into SOL, and shows paper value
vs real exit value, the gap, and a label per coin (Cash, Easy Exit, Costly Exit, Trapped).
Ported from the honest-bags web v2 that Kepler #2 approved on Dec 23 2026, with all v1 review items carried over.

Public wallet only: seed phrases, private keys (incl. 64-hex seeds), keypair files and PEM/xprv/nsec1 secrets are
refused before any network call, never echoed or logged, and the pasted message is deleted when possible.
Label-safe: no @ mentions, no links, dots in token names shown as [.].
Config: config.json -> "honest_bags": {"mode": "off|admins|public", "user_cooldown_seconds": 30}. Edit live, no restart.
"""
import json
import os
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
HB_DIR = os.environ.get("HONEST_BAGS_DIR") or "/workspace/tools/honest-bags"
if HB_DIR not in sys.path:
    sys.path.insert(0, HB_DIR)
from hb import fmt as FMT  # noqa: E402
from hb.guard import inspect_wallet_input  # noqa: E402
from hb.scan import scan_wallet  # noqa: E402

CFG_PATH = os.path.join(HERE, "config.json")
DEFAULTS = {"mode": "off", "user_cooldown_seconds": 30}
COMMANDS = ("bags", "honestbags", "realvalue")
MENU_BUTTON = {"text": "\U0001F392 Honest Bags (/bags)", "callback_data": "bags:how"}
SYNC = False          # tests set True to run inline
MAX_CONCURRENT_SCANS = 3
_cool = {}
_lock = threading.Lock()
_scans = threading.BoundedSemaphore(MAX_CONCURRENT_SCANS)


def cfg():
    c = dict(DEFAULTS)
    try:
        with open(CFG_PATH, encoding="utf-8") as f:
            c.update(json.load(f).get("honest_bags") or {})
    except Exception as e:
        sys.stderr.write("honest_bags config read failed: %s\n" % type(e).__name__)
    return c


def mode():
    return str(cfg().get("mode", "off")).lower()


def is_on():
    """True while the tool is public (the /tools menu shows its button only then)."""
    return mode() == "public"


def handles(cmd):
    return cmd in COMMANDS


def _cooldown(key, seconds):
    now = time.time()
    with _lock:
        if now - _cool.get(key, 0) < seconds:
            return True
        _cool[key] = now
        if len(_cool) > 5000:
            for k in sorted(_cool, key=_cool.get)[:2500]:
                _cool.pop(k, None)
    return False


def usage_text():
    return FMT.usage()


def build(rest):
    """Return (text, secret_refused). Each call has its own result; nothing is shared between requests."""
    rest = (rest or "").strip()
    if not rest:
        return usage_text(), False
    g = inspect_wallet_input(rest[:4000])
    if not g["ok"]:
        res = {"status": "bad_input", "reason": g["reason"], "refused_private": g["refused_private"],
               "usage": g.get("usage", False)}
        return FMT.render(res), bool(g["refused_private"])
    if not _scans.acquire(timeout=60):
        return ("\U0001F392 Honest Bags is busy with other wallet scans right now. Please try again in a minute. "
                + FMT.NFA), False
    try:
        res = scan_wallet(g["wallet"])
    finally:
        _scans.release()
    text = FMT.render(res)
    return (text[:4000] if len(text) > 4096 else text), False


def _work(B, msg, cmd, rest, tid):
    secret = False
    try:
        text, secret = build(rest)
    except Exception as e:
        # Log only the error type: the pasted text may be sensitive and is never logged.
        B.log("honest_bags_error", error=B.redact(type(e).__name__))
        text = "\U0001F392 Couldn't run Honest Bags right now. Please try again shortly. " + FMT.NFA
    if secret:
        # A seed phrase / private key was pasted after /bags: remove it from the group if we can. Never quote it.
        try:
            if not getattr(B, "DRY_RUN", False):
                B.act("deleteMessage", "bags_secret_paste", chat_id=B.CHAT_ID, message_id=int(msg.get("message_id")))
            else:
                B.log("WOULD_deleteMessage", why="bags_secret_paste", message_id=msg.get("message_id"))
        except Exception:
            sys.stderr.write("honest_bags: could not delete secret paste\n")
        B.log("honest_bags_secret_refused", cmd=cmd)
    B.send(text, "command:/%s" % cmd, reply_to=None if secret else msg.get("message_id"), thread=tid)


def on_command(B, st, msg, cmd, rest):
    """Returns False while mode is off (or admins-only for a non-admin) so the bot treats it as an unknown command."""
    m = mode()
    if m == "off" or (m == "admins" and not B.is_privileged(msg)):
        return False
    uid = (msg.get("from") or {}).get("id") or 0
    if _cooldown("user:%s" % uid, float(cfg().get("user_cooldown_seconds", 30))) and not B.is_privileged(msg):
        B.log("command_cooldown", cmd=cmd, key="honest_bags")
        return True
    tid = B.msg_thread(msg)
    if SYNC:
        _work(B, msg, cmd, rest, tid)
    else:
        threading.Thread(target=_work, args=(B, msg, cmd, rest, tid), daemon=True).start()
    return True


def on_menu_callback(B, cb):
    """Tap on the /tools menu 'Honest Bags' button: answer the tap and post how to use it in the same topic."""
    try:
        B.act("answerCallbackQuery", "bags_menu_ack", callback_query_id=cb.get("id"),
              text="Type /bags then a PUBLIC wallet address")
    except Exception:
        sys.stderr.write("honest_bags: could not answer menu tap\n")
    m = mode()
    if m == "off" or (m == "admins" and not B.is_privileged({"from": cb.get("from") or {}})):
        return False
    uid = (cb.get("from") or {}).get("id") or 0
    if _cooldown("menu:%s" % uid, 20):
        return True
    msg = cb.get("message") or {}
    tid = B.msg_thread(msg) if msg else None
    markup = {"inline_keyboard": [[{"text": "\U0001F4CB Copy /bags ", "copy_text": {"text": "/bags "}}]]}
    B.send(usage_text(), "command:/bags:menu", reply_to=msg.get("message_id"), thread=tid, reply_markup=markup)
    return True


if __name__ == "__main__":
    print(build(" ".join(sys.argv[1:]))[0])
