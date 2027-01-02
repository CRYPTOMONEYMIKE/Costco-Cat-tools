#!/usr/bin/env python3
"""/exitladder (alias /ladder) Exit Ladder for the Costco Cat group (Dec 25 2026).

Runs Exit Ladder (/workspace/tools/exit-ladder): position sizing from bankroll + risk, stop-loss or rug-zero mode,
round-trip fee drag, take-profit ladder with the house-money rung, drawdown recovery and rug survival.
Ported from the Exit-Ladder Trade Planner web v2 that Kepler #2 APPROVED / GOOD TO PUBLISH on Dec 23 2026, keeping
its fixes. Offline: it works only from the numbers typed, makes no network calls, and never needs a wallet or address.

/exit is NOT used: /exit <CA> is the existing exit-liquidity check.

Seed phrases (incl. numbered, 13-word, leading prose and prefixed), private keys (incl. 64-hex / 0x 32-byte seeds),
keypair files (incl. quoted numbers) and PEM/xprv/nsec1 secrets are refused, never echoed or logged, and the pasted
message is deleted when possible. Label-safe: no @ mentions, no links.
Config: config.json -> "exit_ladder": {"mode": "off|admins|public", "user_cooldown_seconds": 10}. Edit live, no restart.
"""
import json
import os
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
EL_DIR = os.environ.get("EXIT_LADDER_DIR") or "/workspace/tools/exit-ladder"
if EL_DIR not in sys.path:
    sys.path.insert(0, EL_DIR)
from el import render as R  # noqa: E402
from el.check import run  # noqa: E402

CFG_PATH = os.path.join(HERE, "config.json")
DEFAULTS = {"mode": "off", "user_cooldown_seconds": 10}
COMMANDS = ("exitladder", "ladder")
MENU_BUTTON = {"text": "\U0001FA9C Exit Ladder (/exitladder)", "callback_data": "exitladder:how"}
SYNC = False          # tests set True to run inline
_cool = {}
_lock = threading.Lock()


def cfg():
    c = dict(DEFAULTS)
    try:
        with open(CFG_PATH, encoding="utf-8") as f:
            c.update(json.load(f).get("exit_ladder") or {})
    except Exception as e:
        sys.stderr.write("exit_ladder config read failed: %s\n" % type(e).__name__)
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
    return R.usage()


def build(rest):
    """Return (text, secret_refused)."""
    text, secret = run((rest or "")[:4000])
    if len(text) > 4096:
        text = text[:3900].rsplit("\n", 1)[0] + "\n\n(Shortened.) " + R.NFA
    return text, secret


def _work(B, msg, cmd, rest, tid):
    secret = False
    try:
        text, secret = build(rest)
    except Exception as e:
        # Log only the error type: the pasted text may be sensitive and is never logged.
        B.log("exit_ladder_error", error=B.redact(type(e).__name__))
        text = "\U0001FA9C Couldn't build that Exit Ladder plan right now. Please try again shortly. " + R.NFA
    if secret:
        # A seed phrase / private key was pasted after the command: remove it from the group if we can. Never quote it.
        try:
            if not getattr(B, "DRY_RUN", False):
                B.act("deleteMessage", "exitladder_secret_paste", chat_id=B.CHAT_ID, message_id=int(msg.get("message_id")))
            else:
                B.log("WOULD_deleteMessage", why="exitladder_secret_paste", message_id=msg.get("message_id"))
        except Exception:
            sys.stderr.write("exit_ladder: could not delete secret paste\n")
        B.log("exit_ladder_secret_refused", cmd=cmd)
    B.send(text, "command:/%s" % cmd, reply_to=None if secret else msg.get("message_id"), thread=tid)


def on_command(B, st, msg, cmd, rest):
    """Returns False while mode is off (or admins-only for a non-admin) so the bot treats it as an unknown command."""
    m = mode()
    if m == "off" or (m == "admins" and not B.is_privileged(msg)):
        return False
    uid = (msg.get("from") or {}).get("id") or 0
    if _cooldown("user:%s" % uid, float(cfg().get("user_cooldown_seconds", 10))) and not B.is_privileged(msg):
        B.log("command_cooldown", cmd=cmd, key="exit_ladder")
        return True
    tid = B.msg_thread(msg)
    if SYNC:
        _work(B, msg, cmd, rest, tid)
    else:
        threading.Thread(target=_work, args=(B, msg, cmd, rest, tid), daemon=True).start()
    return True


def on_menu_callback(B, cb):
    """Tap on the /tools menu 'Exit Ladder' button: answer the tap and post how to use it in the same topic."""
    try:
        B.act("answerCallbackQuery", "exitladder_menu_ack", callback_query_id=cb.get("id"),
              text="Type /exitladder then your bankroll and risk %")
    except Exception:
        sys.stderr.write("exit_ladder: could not answer menu tap\n")
    m = mode()
    if m == "off" or (m == "admins" and not B.is_privileged({"from": cb.get("from") or {}})):
        return False
    uid = (cb.get("from") or {}).get("id") or 0
    if _cooldown("menu:%s" % uid, 20):
        return True
    msg = cb.get("message") or {}
    tid = B.msg_thread(msg) if msg else None
    markup = {"inline_keyboard": [[{"text": "\U0001F4CB Copy /exitladder ", "copy_text": {"text": "/exitladder "}}]]}
    B.send(usage_text(), "command:/exitladder:menu", reply_to=msg.get("message_id"), thread=tid, reply_markup=markup)
    return True


if __name__ == "__main__":
    print(build(" ".join(sys.argv[1:]))[0])
