#!/usr/bin/env python3
"""/bubblexray (alias /bubbles) Holder Bubble Map & Bundle X-Ray for the Costco Cat group (Dec 25 2026).

Runs Bubble X-Ray (/workspace/tools/bubble-xray): a read-only Solana holder map that labels pools, lockers,
exchanges and burns, and shows top-holder wallets linked by direct on-chain transfers (bundled supply).
Accepts a mint, a Solscan / explorer token link, a DexScreener Solana link (token or pair), or a Bubblemaps link.
Demos: /bubblexray demo bundle | jup | usdc.

Ported from the Costco Cat Holder Bubble Map & Bundle X-Ray web app (v2) with automated parity tests.

/bundle is NOT an alias: it is the existing bundle check. /xray is NOT an alias: it is the /tools Link X-Ray shortcut.

Seed phrases (12/24 words), Solana/EVM private keys, and JSON keypairs are refused before any logging or
network call, never echoed or logged, and the pasted message is deleted when possible. Valid public mints are
not treated as secrets.
Label-safe: no @ mentions and no clickable links in answers. bot.send disables link previews.
Config: config.json -> "bubble_xray": {"mode": "off|admins|public", "user_cooldown_seconds": 20}.
Edit live, no restart.
"""
import json
import os
import re
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
BX_DIR = os.environ.get("BUBBLE_XRAY_DIR") or "/workspace/tools/bubble-xray"
if BX_DIR not in sys.path:
    sys.path.insert(0, BX_DIR)
from bxray import inputs as I  # noqa: E402
from bxray import render as R  # noqa: E402

CFG_PATH = os.path.join(HERE, "config.json")
DEFAULTS = {"mode": "off", "user_cooldown_seconds": 20}
COMMANDS = ("bubblexray", "bubbles")
MENU_BUTTON = {"text": "\U0001FAE7 Bubble X-Ray (/bubblexray)", "callback_data": "bubblexray:how"}
FETCH_IMPL = None
MAX_CONCURRENT_CHECKS = 2
SYNC = False
_cool = {}
_lock = threading.Lock()
_checks = threading.BoundedSemaphore(MAX_CONCURRENT_CHECKS)


def cfg():
    c = dict(DEFAULTS)
    try:
        with open(CFG_PATH, encoding="utf-8") as f:
            c.update(json.load(f).get("bubble_xray") or {})
    except Exception as e:
        sys.stderr.write("bubble_xray config read failed: %s\n" % type(e).__name__)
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


LOG_CMD_RE = re.compile(r"(?i)^\s*/(?:bubblexray|bubbles)(?:@\w+)?(?:\s|$)")


def is_secret(rest):
    rest = (rest or "").strip()
    if not rest:
        return False
    try:
        return I.parse_input(rest[:20000])["kind"] == "secret"
    except Exception:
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
    if not _checks.acquire(timeout=60):
        return (R.ICON + " Bubble X-Ray is busy with other checks right now. Please try again in a minute. " + R.NFA), False
    try:
        text, secret = R.run(rest, fetch_impl=FETCH_IMPL)
    finally:
        _checks.release()
    if _u16(text) > 4096:
        text = text[:3800].rsplit("\n", 1)[0] + "\n\n(Shortened.) " + R.NFA
    return text, secret


def _delete_secret(B, msg):
    try:
        if not getattr(B, "DRY_RUN", False):
            B.act("deleteMessage", "bubblexray_secret_paste", chat_id=B.CHAT_ID,
                  message_id=int(msg.get("message_id")))
        else:
            B.log("WOULD_deleteMessage", why="bubblexray_secret_paste", message_id=msg.get("message_id"))
    except Exception:
        sys.stderr.write("bubble_xray: could not delete secret paste\n")


def _work(B, msg, cmd, rest, tid):
    secret = False
    try:
        text, secret = build(rest)
    except Exception as e:
        B.log("bubble_xray_error", error=B.redact(type(e).__name__))
        text = R.ICON + " Couldn't run Bubble X-Ray right now. Please try again shortly. " + R.NFA
    if secret:
        _delete_secret(B, msg)
        B.log("bubble_xray_secret_refused", cmd=cmd)
    B.send(text, "command:/%s" % cmd, reply_to=None if secret else msg.get("message_id"), thread=tid)


def on_command(B, st, msg, cmd, rest):
    m = mode()
    if m == "off" or (m == "admins" and not B.is_privileged(msg)):
        return False
    uid = (msg.get("from") or {}).get("id") or 0
    if not is_secret(rest):
        if _cooldown("user:%s" % uid, float(cfg().get("user_cooldown_seconds", 20))) and not B.is_privileged(msg):
            B.log("command_cooldown", cmd=cmd, key="bubble_xray")
            return True
    tid = B.msg_thread(msg)
    if SYNC:
        _work(B, msg, cmd, rest, tid)
    else:
        threading.Thread(target=_work, args=(B, msg, cmd, rest, tid), daemon=True).start()
    return True


def on_menu_callback(B, cb):
    try:
        B.act("answerCallbackQuery", "bubblexray_menu_ack", callback_query_id=cb.get("id"),
              text="Type /bubblexray then a token mint")
    except Exception:
        sys.stderr.write("bubble_xray: could not answer menu tap\n")
    m = mode()
    if m == "off" or (m == "admins" and not B.is_privileged({"from": cb.get("from") or {}})):
        return False
    uid = (cb.get("from") or {}).get("id") or 0
    if _cooldown("menu:%s" % uid, 20):
        return True
    msg = cb.get("message") or {}
    tid = B.msg_thread(msg) if msg else None
    markup = {"inline_keyboard": [[{"text": "\U0001F4CB Copy /bubblexray ", "copy_text": {"text": "/bubblexray "}}]]}
    B.send(usage_text(), "command:/bubblexray:menu", reply_to=msg.get("message_id"), thread=tid, reply_markup=markup)
    return True


if __name__ == "__main__":
    print(build(" ".join(sys.argv[1:]))[0])
