#!/usr/bin/env python3
"""/stock <ticker or mint> (alias /stockcheck) for the Costco Cat group (Dec 25 2026).

Runs stock-check (/workspace/tools/stock-check): "Is this tokenized stock real?"
Ticker -> the verified issuer mint (xStocks / Backpack Securities) plus unverified tokens using the same ticker.
Mint   -> says whether that exact mint is the verified issuer token or a copy, shows on-chain controls, and
          points to the real issuer mint when it is a copy.
No argument = how to use it. Read-only free public data (Jupiter token search, public Solana RPC).
Label-safe: no @ mentions, no links, dots in token names shown as [.].
Config: config.json -> "stock_check": {"mode": "off|admins|public", "user_cooldown_seconds": 20}. Edit live, no restart.
"""
import json
import os
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
SC_DIR = os.environ.get("STOCK_CHECK_DIR") or "/workspace/tools/stock-check"
if SC_DIR not in sys.path:
    sys.path.insert(0, SC_DIR)
from sc.check import check as run_check  # noqa: E402
from sc import fmt as FMT  # noqa: E402
from sc.guard import inspect_input  # noqa: E402

CFG_PATH = os.path.join(HERE, "config.json")
DEFAULTS = {"mode": "off", "user_cooldown_seconds": 20}
COMMANDS = ("stock", "stockcheck")
MENU_BUTTON = {"text": "\U0001F4C8 Tokenized Stock Check (/stock)", "callback_data": "stock:how"}
SYNC = False          # tests set True to run inline
_cool = {}
_lock = threading.Lock()


def cfg():
    c = dict(DEFAULTS)
    try:
        with open(CFG_PATH, encoding="utf-8") as f:
            c.update(json.load(f).get("stock_check") or {})
    except Exception as e:
        sys.stderr.write("stock_check config read failed: %s\n" % type(e).__name__)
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
    res = run_check(rest[:600])
    text = FMT.render(res)
    return (text[:4000] if len(text) > 4096 else text), res


def _work(B, msg, cmd, rest, tid):
    secret = False
    try:
        text, res = build(rest)
        secret = bool(res.get("kind") == "error" and res.get("refused_private"))
    except Exception as e:
        B.log("stock_check_error", error=B.redact("%s: %s" % (type(e).__name__, e)))
        text = "\U0001F4C8 Couldn't run the tokenized stock check right now. Please try again shortly. " + FMT.NFA
    if secret:
        # A seed phrase / private key was pasted after /stock: remove it from the group if we can. Never quote it.
        try:
            if not getattr(B, "DRY_RUN", False):
                B.act("deleteMessage", "stock_secret_paste", chat_id=B.CHAT_ID, message_id=int(msg.get("message_id")))
            else:
                B.log("WOULD_deleteMessage", why="stock_secret_paste", message_id=msg.get("message_id"))
        except Exception:
            sys.stderr.write("stock_check: could not delete secret paste\n")
        B.log("stock_check_secret_refused", cmd=cmd)
    B.send(text, "command:/%s" % cmd, reply_to=None if secret else msg.get("message_id"), thread=tid)


def on_command(B, st, msg, cmd, rest):
    """Returns False while mode is off (or admins-only for a non-admin) so the bot treats it as an unknown command."""
    m = mode()
    if m == "off" or (m == "admins" and not B.is_privileged(msg)):
        return False
    uid = (msg.get("from") or {}).get("id") or 0
    if _cooldown("user:%s" % uid, float(cfg().get("user_cooldown_seconds", 20))) and not B.is_privileged(msg):
        B.log("command_cooldown", cmd=cmd, key="stock_check")
        return True
    tid = B.msg_thread(msg)
    if SYNC:
        _work(B, msg, cmd, rest, tid)
    else:
        threading.Thread(target=_work, args=(B, msg, cmd, rest, tid), daemon=True).start()
    return True


def on_menu_callback(B, cb):
    """Tap on the /tools menu 'Tokenized Stock Check' button: answer the tap and post how to use it in the same topic."""
    try:
        B.act("answerCallbackQuery", "stock_menu_ack", callback_query_id=cb.get("id"),
              text="Type /stock TSLAx, or /stock <mint>")
    except Exception:
        sys.stderr.write("stock_check: could not answer menu tap\n")
    m = mode()
    if m == "off" or (m == "admins" and not B.is_privileged({"from": cb.get("from") or {}})):
        return False
    uid = (cb.get("from") or {}).get("id") or 0
    if _cooldown("menu:%s" % uid, 20):
        return True
    msg = cb.get("message") or {}
    tid = B.msg_thread(msg) if msg else None
    markup = {"inline_keyboard": [[{"text": "\U0001F4CB Copy /stock ", "copy_text": {"text": "/stock "}}]]}
    B.send(usage_text(), "command:/stock:menu", reply_to=msg.get("message_id"), thread=tid, reply_markup=markup)
    return True


def is_secret(rest):
    try:
        g = inspect_input(rest)
        return bool(not g["ok"] and g.get("refused_private"))
    except Exception:
        return False


if __name__ == "__main__":
    print(build(" ".join(sys.argv[1:]))[0])
