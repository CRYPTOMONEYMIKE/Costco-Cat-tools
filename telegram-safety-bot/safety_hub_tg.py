#!/usr/bin/env python3
"""/safetyhub (alias /safetycheck) Safety Hub for the Costco Cat group (Dec 25 2026).

Runs Safety Hub (/workspace/tools/safety-hub): a read-only, local-only router. Paste a Solana CA, a 0x wallet, a
$TICKER, or a suspicious crypto URL / domain; the hub detects the shape and routes to the matching check
(Rug-Check Scorecard, Copycat Radar, Wallet Radar, Link X-Ray). Links get the web app's local fake-link inspection
(punycode, homoglyphs, typosquats, @ tricks, raw/private IPs, shorteners, claim wording). Nothing is fetched.
Demos (fictional, offline): /safetyhub demo phishing | solana | evm. Also /safetyhub tools and /safetyhub checklist.

Ported from the Costco Cat Safety Hub web app with automated parity tests.

Seed phrases (12/24 words), Solana/EVM private keys, WIF keys and JSON keypairs are refused before any logging,
never echoed or logged, and the pasted message is deleted when possible. Valid public mints, wallets and
explorer links (including explorer transaction links with a 64-hex hash) are not treated as secrets.
Label-safe: no @ mentions and no clickable links in answers. bot.send disables link previews.
Config: config.json -> "safety_hub": {"mode": "off|admins|public", "user_cooldown_seconds": 20}.
Edit live, no restart.
"""
import json
import os
import re
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
SH_DIR = os.environ.get("SAFETY_HUB_DIR") or "/workspace/tools/safety-hub"
if SH_DIR not in sys.path:
    sys.path.insert(0, SH_DIR)
from shub import inputs as I  # noqa: E402
from shub import render as R  # noqa: E402

CFG_PATH = os.path.join(HERE, "config.json")
DEFAULTS = {"mode": "off", "user_cooldown_seconds": 20}
COMMANDS = ("safetyhub", "safetycheck")
MENU_BUTTON = {"text": "\U0001F9ED Safety Hub (/safetyhub)", "callback_data": "safetyhub:how"}
SYNC = False
_cool = {}
_lock = threading.Lock()


def cfg():
    c = dict(DEFAULTS)
    try:
        with open(CFG_PATH, encoding="utf-8") as f:
            c.update(json.load(f).get("safety_hub") or {})
    except Exception as e:
        sys.stderr.write("safety_hub config read failed: %s\n" % type(e).__name__)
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


LOG_CMD_RE = re.compile(r"(?i)^\s*/(?:safetyhub|safetycheck)(?:@\w+)?(?:\s|$)")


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
            B.act("deleteMessage", "safetyhub_secret_paste", chat_id=B.CHAT_ID,
                  message_id=int(msg.get("message_id")))
        else:
            B.log("WOULD_deleteMessage", why="safetyhub_secret_paste", message_id=msg.get("message_id"))
    except Exception:  # noqa: BLE001
        sys.stderr.write("safety_hub: could not delete secret paste\n")


def _work(B, msg, cmd, rest, tid):
    secret = False
    try:
        text, secret = build(rest)
    except Exception as e:  # noqa: BLE001
        B.log("safety_hub_error", error=B.redact(type(e).__name__))
        text = R.ICON + " Couldn't run Safety Hub right now. Please try again shortly. " + R.NFA
    if secret:
        _delete_secret(B, msg)
        B.log("safety_hub_secret_refused", cmd=cmd)
    B.send(text, "command:/%s" % cmd, reply_to=None if secret else msg.get("message_id"), thread=tid)


def on_command(B, st, msg, cmd, rest):
    m = mode()
    if m == "off" or (m == "admins" and not B.is_privileged(msg)):
        return False
    uid = (msg.get("from") or {}).get("id") or 0
    if not is_secret(rest):
        if _cooldown("user:%s" % uid, float(cfg().get("user_cooldown_seconds", 20))) and not B.is_privileged(msg):
            B.log("command_cooldown", cmd=cmd, key="safety_hub")
            return True
    tid = B.msg_thread(msg)
    if SYNC:
        _work(B, msg, cmd, rest, tid)
    else:
        threading.Thread(target=_work, args=(B, msg, cmd, rest, tid), daemon=True).start()
    return True


def on_menu_callback(B, cb):
    try:
        B.act("answerCallbackQuery", "safetyhub_menu_ack", callback_query_id=cb.get("id"),
              text="Type /safetyhub then an address, ticker or link")
    except Exception:  # noqa: BLE001
        sys.stderr.write("safety_hub: could not answer menu tap\n")
    m = mode()
    if m == "off" or (m == "admins" and not B.is_privileged({"from": cb.get("from") or {}})):
        return False
    uid = (cb.get("from") or {}).get("id") or 0
    if _cooldown("menu:%s" % uid, 20):
        return True
    msg = cb.get("message") or {}
    tid = B.msg_thread(msg) if msg else None
    markup = {"inline_keyboard": [[{"text": "\U0001F9ED Copy /safetyhub ", "copy_text": {"text": "/safetyhub "}}]]}
    B.send(usage_text(), "command:/safetyhub:menu", reply_to=msg.get("message_id"), thread=tid, reply_markup=markup)
    return True


if __name__ == "__main__":
    print(build(" ".join(sys.argv[1:]))[0])
