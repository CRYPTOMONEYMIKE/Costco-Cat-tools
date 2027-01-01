#!/usr/bin/env python3
"""/lendhealth <public wallet> (alias /liquidation) for the Costco Cat group (Dec 25 2026).

Runs lend-health (/workspace/tools/lend-health): "How close am I to being liquidated?" Reads the wallet's live
Jupiter Lend borrow positions (read-only public API) and shows each loan's health band, liquidation price or ratio,
distance to liquidation, penalty, and a what-if table. Reuses the approved v2 web-app logic (Kepler #2 approved
Dec 23 2026), ported to Python with matching results on saved live samples.

Public wallet only: seed phrases, private keys and keypair files are refused before any network call and are never
echoed or logged. Label-safe: no @ mentions, no links, dots in token names shown as [.].
Config: config.json -> "lend_health": {"mode": "off|admins|public", "user_cooldown_seconds": 20}. Edit live, no restart.
"""
import json
import os
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
LH_DIR = os.environ.get("LEND_HEALTH_DIR") or "/workspace/tools/lend-health"
if LH_DIR not in sys.path:
    sys.path.insert(0, LH_DIR)
from lh import check as LHC  # noqa: E402
from lh import fmt as FMT  # noqa: E402

CFG_PATH = os.path.join(HERE, "config.json")
DEFAULTS = {"mode": "off", "user_cooldown_seconds": 20}
COMMANDS = ("lendhealth", "liquidation")
MENU_BUTTON = {"text": "\U0001F3E6 Lend Health (/lendhealth)", "callback_data": "lendhealth:how"}
SYNC = False          # tests set True to run inline
_cool = {}
_lock = threading.Lock()


def cfg():
    c = dict(DEFAULTS)
    try:
        with open(CFG_PATH, encoding="utf-8") as f:
            c.update(json.load(f).get("lend_health") or {})
    except Exception as e:
        sys.stderr.write("lend_health config read failed: %s\n" % type(e).__name__)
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
    if not rest:
        return usage_text()
    # Cap length so a huge paste can't tie up the checker; the guard still sees enough to spot a seed phrase.
    res = LHC.check(rest[:2000])
    text = FMT.render(res)
    return text[:4000] if len(text) > 4096 else text


def _work(B, msg, cmd, rest, tid):
    try:
        text = build(rest)
    except Exception as e:
        # Log only the error type: the pasted text may be sensitive and is never logged.
        B.log("lend_health_error", error=B.redact(type(e).__name__))
        text = "\U0001F3E6 Couldn't run the lend health check right now. Please try again shortly. " + FMT.NFA
    B.send(text, "command:/%s" % cmd, reply_to=msg.get("message_id"), thread=tid)


def on_command(B, st, msg, cmd, rest):
    """Returns False while mode is off (or admins-only for a non-admin) so the bot treats it as an unknown command."""
    m = mode()
    if m == "off" or (m == "admins" and not B.is_privileged(msg)):
        return False
    uid = (msg.get("from") or {}).get("id") or 0
    if _cooldown("user:%s" % uid, float(cfg().get("user_cooldown_seconds", 20))) and not B.is_privileged(msg):
        B.log("command_cooldown", cmd=cmd, key="lend_health")
        return True
    tid = B.msg_thread(msg)
    if SYNC:
        _work(B, msg, cmd, rest, tid)
    else:
        threading.Thread(target=_work, args=(B, msg, cmd, rest, tid), daemon=True).start()
    return True


def on_menu_callback(B, cb):
    """Tap on the /tools menu 'Lend Health' button: answer the tap and post how to use it in the same topic."""
    try:
        B.act("answerCallbackQuery", "lendhealth_menu_ack", callback_query_id=cb.get("id"),
              text="Type /lendhealth then a PUBLIC wallet address")
    except Exception:
        sys.stderr.write("lend_health: could not answer menu tap\n")
    m = mode()
    if m == "off" or (m == "admins" and not B.is_privileged({"from": cb.get("from") or {}})):
        return False
    uid = (cb.get("from") or {}).get("id") or 0
    if _cooldown("menu:%s" % uid, 20):
        return True
    msg = cb.get("message") or {}
    tid = B.msg_thread(msg) if msg else None
    markup = {"inline_keyboard": [[{"text": "\U0001F4CB Copy /lendhealth ", "copy_text": {"text": "/lendhealth "}}]]}
    B.send(usage_text(), "command:/lendhealth:menu", reply_to=msg.get("message_id"), thread=tid, reply_markup=markup)
    return True


if __name__ == "__main__":
    if len(sys.argv) >= 2:
        print(build(" ".join(sys.argv[1:])))
    else:
        print(usage_text())
