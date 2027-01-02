#!/usr/bin/env python3
"""/botcheck <url, GitHub link, handle, or pasted pitch> (alias /scambot) for the Costco Cat group (Dec 25 2026).

Runs the Fake AI Trading-Bot Detector (/workspace/tools/fake-bot-detector) and replies in the same topic with a
0-100 scam risk score, plain-English verdict, red flags by severity, and a safety checklist.
Label-safe: no @ mentions, links defanged, the pasted text is never repeated back (so a pasted seed phrase is not echoed).
Config: config.json -> "fake_bot_detector": {"mode": "off|admins|public", "user_cooldown_seconds": 20, "fetch": true}.
Edit live, no restart.
"""
import json
import os
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
DET_DIR = os.environ.get("FAKE_BOT_DETECTOR_DIR") or "/workspace/tools/fake-bot-detector"
if DET_DIR not in sys.path:
    sys.path.insert(0, DET_DIR)
from fbd import analyze as A  # noqa: E402
from fbd import fmt as FMT  # noqa: E402

CFG_PATH = os.path.join(HERE, "config.json")
DB_PATH = os.environ.get("FAKE_BOT_DETECTOR_DB") or os.path.join(DET_DIR, "data", "checks.db")
DEFAULTS = {"mode": "off", "user_cooldown_seconds": 20, "fetch": True}
COMMANDS = ("botcheck", "scambot")
MENU_BUTTON = {"text": "\U0001F916 Bot Detector (/botcheck)", "callback_data": "botcheck:how"}
SYNC = False          # tests set True to run inline
_cool = {}
_lock = threading.Lock()


def cfg():
    c = dict(DEFAULTS)
    try:
        with open(CFG_PATH, encoding="utf-8") as f:
            c.update(json.load(f).get("fake_bot_detector") or {})
    except Exception as e:
        sys.stderr.write("fake_bot_detector config read failed: %s\n" % type(e).__name__)
    return c


def mode():
    return str(cfg().get("mode", "off")).lower()


def is_on():
    """True while the detector is public (the /tools menu shows its button only then)."""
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
    res = A.check(rest, fetch=bool(cfg().get("fetch", True)), log=True, db_path=DB_PATH)
    return FMT.render(res)


def _work(B, msg, cmd, rest, tid):
    try:
        text = build(rest)
    except Exception as e:
        B.log("fake_bot_detector_error", error=B.redact("%s: %s" % (type(e).__name__, e)))
        text = "\U0001F916 Couldn't run the bot check right now. Please try again shortly. " + FMT.NFA
    B.send(text, "command:/%s" % cmd, reply_to=msg.get("message_id"), thread=tid)


def on_command(B, st, msg, cmd, rest):
    """Returns False while mode is off (or admins-only for a non-admin) so the bot treats it as an unknown command."""
    m = mode()
    if m == "off" or (m == "admins" and not B.is_privileged(msg)):
        return False
    uid = (msg.get("from") or {}).get("id") or 0
    if _cooldown("user:%s" % uid, float(cfg().get("user_cooldown_seconds", 20))) and not B.is_privileged(msg):
        B.log("command_cooldown", cmd=cmd, key="fake_bot_detector")
        return True
    tid = B.msg_thread(msg)
    if SYNC:
        _work(B, msg, cmd, rest, tid)
    else:
        threading.Thread(target=_work, args=(B, msg, cmd, rest, tid), daemon=True).start()
    return True


def on_menu_callback(B, cb):
    """Tap on the /tools menu 'Bot Detector' button: answer the tap and post how to use it in the same topic."""
    try:
        B.act("answerCallbackQuery", "botcheck_menu_ack", callback_query_id=cb.get("id"),
              text="Type /botcheck then a link or pitch")
    except Exception:
        sys.stderr.write("fake_bot_detector: could not answer menu tap\n")
    m = mode()
    if m == "off" or (m == "admins" and not B.is_privileged({"from": cb.get("from") or {}})):
        return False
    uid = (cb.get("from") or {}).get("id") or 0
    if _cooldown("menu:%s" % uid, 20):
        return True
    msg = cb.get("message") or {}
    tid = B.msg_thread(msg) if msg else None
    markup = {"inline_keyboard": [[{"text": "\U0001F4CB Copy /botcheck ", "copy_text": {"text": "/botcheck "}}]]}
    B.send(usage_text(), "command:/botcheck:menu", reply_to=msg.get("message_id"), thread=tid, reply_markup=markup)
    return True


if __name__ == "__main__":
    if len(sys.argv) >= 2:
        print(build(" ".join(sys.argv[1:])))
    else:
        print(usage_text())
