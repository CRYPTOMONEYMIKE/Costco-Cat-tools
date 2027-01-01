#!/usr/bin/env python3
"""/ask <question> (alias /askccat) for the Costco Cat group (Dec 25 2026).

Ask Costco Cat, Phase 2 of the Crypto Safety & Reputation Engine. Answers plain questions from the
Receipts Ledger only (read-only). No network calls and no language model.

Label-safe: callers named without @, CAs truncated, no buy/DEX links, NFA footer.
Seed phrases and private keys are refused and never echoed or logged.
Config: config.json -> "ask_costco_cat": {"mode": "off|admins|public", "user_cooldown_seconds": 20}. Edit live, no restart.
"""
import json
import os
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ASK_DIR = os.environ.get("ASK_COSTCO_CAT_DIR") or "/workspace/tools/ask-costco-cat"
if ASK_DIR not in sys.path:
    sys.path.insert(0, ASK_DIR)
from askcc import engine as ENG  # noqa: E402

CFG_PATH = os.path.join(HERE, "config.json")
DEFAULTS = {"mode": "off", "user_cooldown_seconds": 20}
COMMANDS = ("ask", "askccat")
MENU_BUTTON = {"text": "\U0001F431 Ask Costco Cat (/ask)", "callback_data": "askccat:how"}
SYNC = False
_cool = {}
_lock = threading.Lock()


def cfg():
    c = dict(DEFAULTS)
    try:
        with open(CFG_PATH, encoding="utf-8") as f:
            c.update(json.load(f).get("ask_costco_cat") or {})
    except Exception as e:
        sys.stderr.write("ask_costco_cat config read failed: %s\n" % type(e).__name__)
    return c


def mode():
    return str(cfg().get("mode", "off")).lower()


def is_on():
    return mode() == "public" and os.path.exists(ENG.DB_PATH)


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
    return ENG.usage()


def build(rest):
    return ENG.answer((rest or "")[:1500])


def _work(B, msg, cmd, rest, tid):
    try:
        text = build(rest)
    except Exception as e:
        B.log("ask_costco_cat_error", error=B.redact(type(e).__name__))
        text = "\U0001F431 Couldn't look that up in the receipts right now. Please try again shortly. " + ENG.NFA
    B.send(text, "command:/%s" % cmd, reply_to=msg.get("message_id"), thread=tid)


def on_command(B, st, msg, cmd, rest):
    m = mode()
    if m == "off" or (m == "admins" and not B.is_privileged(msg)):
        return False
    uid = (msg.get("from") or {}).get("id") or 0
    if _cooldown("user:%s" % uid, float(cfg().get("user_cooldown_seconds", 20))) and not B.is_privileged(msg):
        B.log("command_cooldown", cmd=cmd, key="ask_costco_cat")
        return True
    tid = B.msg_thread(msg)
    if SYNC:
        _work(B, msg, cmd, rest, tid)
    else:
        threading.Thread(target=_work, args=(B, msg, cmd, rest, tid), daemon=True).start()
    return True


def on_menu_callback(B, cb):
    try:
        B.act("answerCallbackQuery", "askccat_menu_ack", callback_query_id=cb.get("id"),
              text="Type /ask then your question")
    except Exception:
        sys.stderr.write("ask_costco_cat: could not answer menu tap\n")
    m = mode()
    if m == "off" or (m == "admins" and not B.is_privileged({"from": cb.get("from") or {}})):
        return False
    uid = (cb.get("from") or {}).get("id") or 0
    if _cooldown("menu:%s" % uid, 20):
        return True
    msg = cb.get("message") or {}
    tid = B.msg_thread(msg) if msg else None
    markup = {"inline_keyboard": [[{"text": "\U0001F4CB Copy /ask ", "copy_text": {"text": "/ask "}}]]}
    B.send(usage_text(), "command:/ask:menu", reply_to=msg.get("message_id"), thread=tid, reply_markup=markup)
    return True


if __name__ == "__main__":
    print(build(" ".join(sys.argv[1:])) if len(sys.argv) >= 2 else usage_text())
