#!/usr/bin/env python3
"""/tokenomics (alias /fdvlab) Tokenomics Lab for the Costco Cat group (Dec 25 2026).

Runs Tokenomics Lab (/workspace/tools/tokenomics-lab): an offline simulator for FDV vs market cap, constant-product
slippage and 12-month unlock dilution.
- /tokenomics demo: list the 5 built-in example tokens.
- /tokenomics demo healthy|lowfloat|thin|insider|custom: run one example.
- /tokenomics circ=800M total=1B price=0.002 lp=400K top10=18 unlock=1 cliff=0 sell=500: your own numbers.
- /tokenomics <8 numbers>: circulating, total, price, pool USD, top-10 %, monthly unlock %, next cliff %, sell USD.
No network calls. Never connects a wallet.

Ported from the Costco Cat Tokenomics Lab web app with automated parity tests.

Seed phrases (12/24 words), Solana/EVM private keys, WIF keys and JSON keypairs are refused before any logging,
never echoed or logged, and the pasted message is deleted when possible. Valid public mints, wallets and explorer
links are not treated as secrets.
Label-safe: no @ mentions and no clickable links in answers. bot.send disables link previews.
Config: config.json -> "tokenomics_lab": {"mode": "off|admins|public", "user_cooldown_seconds": 20}.
Edit live, no restart.
"""
import json
import os
import re
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
TL_DIR = os.environ.get("TOKENOMICS_LAB_DIR") or "/workspace/tools/tokenomics-lab"
if TL_DIR not in sys.path:
    sys.path.insert(0, TL_DIR)
from tlab import inputs as I  # noqa: E402
from tlab import render as R  # noqa: E402

CFG_PATH = os.path.join(HERE, "config.json")
DEFAULTS = {"mode": "off", "user_cooldown_seconds": 20}
COMMANDS = ("tokenomics", "fdvlab")
MENU_BUTTON = {"text": "\U0001F9EA Tokenomics Lab (/tokenomics)", "callback_data": "tokenomics:how"}
SYNC = False
_cool = {}
_lock = threading.Lock()


def cfg():
    c = dict(DEFAULTS)
    try:
        with open(CFG_PATH, encoding="utf-8") as f:
            c.update(json.load(f).get("tokenomics_lab") or {})
    except Exception as e:
        sys.stderr.write("tokenomics_lab config read failed: %s\n" % type(e).__name__)
    return c


def mode():
    return str(cfg().get("mode", "off")).lower()


def is_on():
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


LOG_CMD_RE = re.compile(r"(?i)^\s*/(?:tokenomics|fdvlab)(?:@\w+)?(?:\s|$)")


def is_secret(rest):
    rest = (rest or "").strip()
    if not rest:
        return False
    try:
        return I.parse_input(rest[:20000])["kind"] == "secret"
    except Exception:  # noqa: BLE001 - fail closed
        return True


def redact_for_log(text):
    s = str(text or "")
    m = LOG_CMD_RE.match(s)
    if not m:
        return None
    if is_secret(s[m.end():]):
        return s[:m.end()].strip() + " [redacted potential secret]"
    return s


def usage_text():
    return R.usage()


def _u16(text):
    return len(text.encode("utf-16-le")) // 2


def build(rest):
    rest = (rest or "").strip()
    if is_secret(rest):
        return R.blocked(), True
    text, secret = R.run(rest)
    if _u16(text) > 4096:
        text = text[:3800].rsplit("\n", 1)[0] + "\n\n(Shortened.) " + R.NFA
    return text, secret


def _delete_secret(B, msg):
    try:
        if not getattr(B, "DRY_RUN", False):
            B.act("deleteMessage", "tokenomics_secret_paste", chat_id=B.CHAT_ID,
                  message_id=int(msg.get("message_id")))
        else:
            B.log("WOULD_deleteMessage", why="tokenomics_secret_paste", message_id=msg.get("message_id"))
    except Exception:  # noqa: BLE001
        sys.stderr.write("tokenomics_lab: could not delete secret paste\n")


def _work(B, msg, cmd, rest, tid):
    secret = False
    try:
        text, secret = build(rest)
    except Exception as e:  # noqa: BLE001
        B.log("tokenomics_lab_error", error=B.redact(type(e).__name__))
        text = R.ICON + " Couldn't run Tokenomics Lab right now. Please try again shortly. " + R.NFA
    if secret:
        _delete_secret(B, msg)
        B.log("tokenomics_lab_secret_refused", cmd=cmd)
    B.send(text, "command:/%s" % cmd, reply_to=None if secret else msg.get("message_id"), thread=tid)


def on_command(B, st, msg, cmd, rest):
    m = mode()
    if m == "off" or (m == "admins" and not B.is_privileged(msg)):
        return False
    uid = (msg.get("from") or {}).get("id") or 0
    if not is_secret(rest):
        if _cooldown("user:%s" % uid, float(cfg().get("user_cooldown_seconds", 20))) and not B.is_privileged(msg):
            B.log("command_cooldown", cmd=cmd, key="tokenomics_lab")
            return True
    tid = B.msg_thread(msg)
    if SYNC:
        _work(B, msg, cmd, rest, tid)
    else:
        threading.Thread(target=_work, args=(B, msg, cmd, rest, tid), daemon=True).start()
    return True


def on_menu_callback(B, cb):
    try:
        B.act("answerCallbackQuery", "tokenomics_menu_ack", callback_query_id=cb.get("id"),
              text="Type /tokenomics demo, or /tokenomics with your token numbers")
    except Exception:  # noqa: BLE001
        sys.stderr.write("tokenomics_lab: could not answer menu tap\n")
    m = mode()
    if m == "off" or (m == "admins" and not B.is_privileged({"from": cb.get("from") or {}})):
        return False
    uid = (cb.get("from") or {}).get("id") or 0
    if _cooldown("menu:%s" % uid, 20):
        return True
    msg = cb.get("message") or {}
    tid = B.msg_thread(msg) if msg else None
    markup = {"inline_keyboard": [[{"text": "\U0001F9EA Copy /tokenomics ", "copy_text": {"text": "/tokenomics "}}]]}
    B.send(usage_text(), "command:/tokenomics:menu", reply_to=msg.get("message_id"), thread=tid, reply_markup=markup)
    return True


if __name__ == "__main__":
    print(build(" ".join(sys.argv[1:]))[0])
