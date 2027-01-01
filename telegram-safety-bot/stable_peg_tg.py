#!/usr/bin/env python3
"""/peg [ticker or mint] (alias /stablepeg) for the Costco Cat group (Dec 25 2026).

Runs stable-peg (/workspace/tools/stable-peg): shows a Solana stablecoin's live price vs $1 (EURC vs 1 euro),
says on peg / a little off / warning / depeg, and lists other tokens that use the same ticker.
No argument = all main stablecoins at once. Read-only free public price APIs (Jupiter, DefiLlama, Frankfurter).
Label-safe: no @ mentions, no links, dots in token names shown as [.].
Config: config.json -> "stable_peg": {"mode": "off|admins|public", "user_cooldown_seconds": 20, "copies": true}.
Edit live, no restart.
"""
import json
import os
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
SP_DIR = os.environ.get("STABLE_PEG_DIR") or "/workspace/tools/stable-peg"
if SP_DIR not in sys.path:
    sys.path.insert(0, SP_DIR)
from speg.check import check as run_check  # noqa: E402
from speg import fmt as FMT  # noqa: E402

CFG_PATH = os.path.join(HERE, "config.json")
DEFAULTS = {"mode": "off", "user_cooldown_seconds": 20, "copies": True}
COMMANDS = ("peg", "stablepeg")
MENU_BUTTON = {"text": "\U0001F4B5 Stablecoin Peg (/peg)", "callback_data": "peg:how"}
SYNC = False          # tests set True to run inline
_cool = {}
_lock = threading.Lock()


def cfg():
    c = dict(DEFAULTS)
    try:
        with open(CFG_PATH, encoding="utf-8") as f:
            c.update(json.load(f).get("stable_peg") or {})
    except Exception as e:
        sys.stderr.write("stable_peg config read failed: %s\n" % type(e).__name__)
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
    rest = (rest or "").strip()
    res = run_check(rest[:100], copies=bool(cfg().get("copies", True)))
    text = FMT.render(res)
    return text[:4000] if len(text) > 4096 else text


def _work(B, msg, cmd, rest, tid):
    try:
        text = build(rest)
    except Exception as e:
        B.log("stable_peg_error", error=B.redact("%s: %s" % (type(e).__name__, e)))
        text = "\U0001F4B5 Couldn't run the stablecoin peg check right now. Please try again shortly. " + FMT.NFA
    B.send(text, "command:/%s" % cmd, reply_to=msg.get("message_id"), thread=tid)


def on_command(B, st, msg, cmd, rest):
    """Returns False while mode is off (or admins-only for a non-admin) so the bot treats it as an unknown command."""
    m = mode()
    if m == "off" or (m == "admins" and not B.is_privileged(msg)):
        return False
    uid = (msg.get("from") or {}).get("id") or 0
    if _cooldown("user:%s" % uid, float(cfg().get("user_cooldown_seconds", 20))) and not B.is_privileged(msg):
        B.log("command_cooldown", cmd=cmd, key="stable_peg")
        return True
    tid = B.msg_thread(msg)
    if SYNC:
        _work(B, msg, cmd, rest, tid)
    else:
        threading.Thread(target=_work, args=(B, msg, cmd, rest, tid), daemon=True).start()
    return True


def on_menu_callback(B, cb):
    """Tap on the /tools menu 'Stablecoin Peg' button: answer the tap and post how to use it in the same topic."""
    try:
        B.act("answerCallbackQuery", "peg_menu_ack", callback_query_id=cb.get("id"),
              text="Type /peg USDC, or just /peg for all stablecoins")
    except Exception:
        sys.stderr.write("stable_peg: could not answer menu tap\n")
    m = mode()
    if m == "off" or (m == "admins" and not B.is_privileged({"from": cb.get("from") or {}})):
        return False
    uid = (cb.get("from") or {}).get("id") or 0
    if _cooldown("menu:%s" % uid, 20):
        return True
    msg = cb.get("message") or {}
    tid = B.msg_thread(msg) if msg else None
    markup = {"inline_keyboard": [[{"text": "\U0001F4CB Copy /peg ", "copy_text": {"text": "/peg "}}]]}
    B.send(usage_text(), "command:/peg:menu", reply_to=msg.get("message_id"), thread=tid, reply_markup=markup)
    return True


if __name__ == "__main__":
    print(build(" ".join(sys.argv[1:])))
