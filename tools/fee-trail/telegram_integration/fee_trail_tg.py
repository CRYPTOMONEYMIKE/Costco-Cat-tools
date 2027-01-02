#!/usr/bin/env python3
"""/feetrail <coin mint> (alias /feetrace) for the Costco Cat group (Dec 25 2026).

Runs Fee Trail (/workspace/tools/fee-trail): answers "who gets paid the creator fees on this Pump.fun coin?" by reading
the Pump.fun bonding curve, the creator field, the Pump Fees sharing-config (split + admin revoked or not) and the
creator vault balance minus rent (unclaimed fees). Ported from the fee-trail web v2 that Kepler #2 APPROVED on
Dec 23 2026, keeping its fixes.

/fees is NOT used: bare /fees is the SOL/ETH gas check and /fees <CA> is the older Market Safety Board creator-fee
routing check.

Public coin addresses only: seed phrases (incl. numbered, 13-word, leading prose and prefixed), private keys
(incl. 64-hex / 0x 32-byte seeds), keypair files (incl. quoted numbers) and PEM/xprv/nsec1 secrets are refused before any
network call, never echoed or logged, and the pasted message is deleted when possible. Label-safe: no @ mentions, no links.
Config: config.json -> "fee_trail": {"mode": "off|admins|public", "user_cooldown_seconds": 20}. Edit live, no restart.
"""
import json
import os
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
FT_DIR = os.environ.get("FEE_TRAIL_DIR") or "/workspace/tools/fee-trail"
if FT_DIR not in sys.path:
    sys.path.insert(0, FT_DIR)
from ft import render as R  # noqa: E402
from ft.check import run_check  # noqa: E402
from ft.guard import inspect_fee_trail_input  # noqa: E402
from ft.net import FeeTrailClient  # noqa: E402

CFG_PATH = os.path.join(HERE, "config.json")
DEFAULTS = {"mode": "off", "user_cooldown_seconds": 20}
COMMANDS = ("feetrail", "feetrace")
MENU_BUTTON = {"text": "\U0001F9FE Fee Trail (/feetrail)", "callback_data": "feetrail:how"}
SYNC = False          # tests set True to run inline
MAX_CONCURRENT_CHECKS = 4
CLIENT_FACTORY = FeeTrailClient   # tests swap in a fake
_cool = {}
_lock = threading.Lock()
_checks = threading.BoundedSemaphore(MAX_CONCURRENT_CHECKS)


def cfg():
    c = dict(DEFAULTS)
    try:
        with open(CFG_PATH, encoding="utf-8") as f:
            c.update(json.load(f).get("fee_trail") or {})
    except Exception as e:
        sys.stderr.write("fee_trail config read failed: %s\n" % type(e).__name__)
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
    """Return (text, secret_refused). Each call has its own result; nothing is shared between requests."""
    rest = (rest or "").strip()
    if rest:
        g = inspect_fee_trail_input(rest[:4000])
        if not g["ok"] and g["refused_private"]:
            # Refuse secrets before anything else (no semaphore wait, no network call).
            return R.render({"status": "secret", "message": g["reason"]}), True
    if not _checks.acquire(timeout=60):
        return ("\U0001F9FE Fee Trail is busy with other checks right now. Please try again in a minute. " + R.NFA), False
    try:
        res = run_check(rest[:4000], CLIENT_FACTORY())
    finally:
        _checks.release()
    text = R.render(res)
    if len(text) > 4096:
        text = text[:3900].rsplit("\n", 1)[0] + "\n\n(Shortened.) " + R.NFA
    return text, res.get("status") == "secret"


def _work(B, msg, cmd, rest, tid):
    secret = False
    try:
        text, secret = build(rest)
    except Exception as e:
        # Log only the error type: the pasted text may be sensitive and is never logged.
        B.log("fee_trail_error", error=B.redact(type(e).__name__))
        text = "\U0001F9FE Couldn't run Fee Trail right now. Please try again shortly. " + R.NFA
    if secret:
        # A seed phrase / private key was pasted after /feetrail: remove it from the group if we can. Never quote it.
        try:
            if not getattr(B, "DRY_RUN", False):
                B.act("deleteMessage", "feetrail_secret_paste", chat_id=B.CHAT_ID, message_id=int(msg.get("message_id")))
            else:
                B.log("WOULD_deleteMessage", why="feetrail_secret_paste", message_id=msg.get("message_id"))
        except Exception:
            sys.stderr.write("fee_trail: could not delete secret paste\n")
        B.log("fee_trail_secret_refused", cmd=cmd)
    B.send(text, "command:/%s" % cmd, reply_to=None if secret else msg.get("message_id"), thread=tid)


def on_command(B, st, msg, cmd, rest):
    """Returns False while mode is off (or admins-only for a non-admin) so the bot treats it as an unknown command."""
    m = mode()
    if m == "off" or (m == "admins" and not B.is_privileged(msg)):
        return False
    uid = (msg.get("from") or {}).get("id") or 0
    if _cooldown("user:%s" % uid, float(cfg().get("user_cooldown_seconds", 20))) and not B.is_privileged(msg):
        B.log("command_cooldown", cmd=cmd, key="fee_trail")
        return True
    tid = B.msg_thread(msg)
    if SYNC:
        _work(B, msg, cmd, rest, tid)
    else:
        threading.Thread(target=_work, args=(B, msg, cmd, rest, tid), daemon=True).start()
    return True


def on_menu_callback(B, cb):
    """Tap on the /tools menu 'Fee Trail' button: answer the tap and post how to use it in the same topic."""
    try:
        B.act("answerCallbackQuery", "feetrail_menu_ack", callback_query_id=cb.get("id"),
              text="Type /feetrail then a Pump.fun coin mint")
    except Exception:
        sys.stderr.write("fee_trail: could not answer menu tap\n")
    m = mode()
    if m == "off" or (m == "admins" and not B.is_privileged({"from": cb.get("from") or {}})):
        return False
    uid = (cb.get("from") or {}).get("id") or 0
    if _cooldown("menu:%s" % uid, 20):
        return True
    msg = cb.get("message") or {}
    tid = B.msg_thread(msg) if msg else None
    markup = {"inline_keyboard": [[{"text": "\U0001F4CB Copy /feetrail ", "copy_text": {"text": "/feetrail "}}]]}
    B.send(usage_text(), "command:/feetrail:menu", reply_to=msg.get("message_id"), thread=tid, reply_markup=markup)
    return True


if __name__ == "__main__":
    print(build(" ".join(sys.argv[1:]))[0])
