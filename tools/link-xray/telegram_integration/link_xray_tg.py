#!/usr/bin/env python3
"""/linkxray (alias /checklink) Link X-Ray for the Costco Cat group (Dec 25 2026).

Runs Link X-Ray (/workspace/tools/link-xray): a read-only phishing-link and fake-airdrop URL inspector.
It scores a pasted link from 0 to 100 (grade A-F) for lookalike / typosquat / homograph / punycode domains,
suspicious endings, URL shorteners, IP-literal hosts, @ credential tricks, claim/verify/connect bait, and
suspicious query words. Optional live checks use public DNS, RDAP domain age, and a pinned HEAD redirect
trace that blocks private, loopback, link-local, metadata and reserved addresses, refuses file:// and other
non-http(s) schemes, follows at most 5 hops, and never runs JavaScript.

Ported from the Costco Cat Link X-Ray web app. Answers always defang the inspected link
(hxxps://example[.]com). bot.send disables link previews.

/link is NOT an alias: it is the existing Phase 1 Link Check.
/xray is NOT an alias: it is the /tools shortcut for the Link X-Ray web app.
/phish is not used.

Seed phrases (12/24 words), Solana/EVM private keys, and JSON keypairs are refused before any logging or
network call, never echoed or logged, and the pasted message is deleted when possible.
Label-safe: no @ mentions, and inspected links are defanged.
Config: config.json -> "link_xray": {"mode": "off|admins|public", "user_cooldown_seconds": 20, "live": true}.
Edit live, no restart.
"""
import json
import os
import re
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
LX_DIR = os.environ.get("LINK_XRAY_DIR") or "/workspace/tools/link-xray"
if LX_DIR not in sys.path:
    sys.path.insert(0, LX_DIR)
from lxray import render as R  # noqa: E402
from lxray import secret_guard as SG  # noqa: E402

CFG_PATH = os.path.join(HERE, "config.json")
DEFAULTS = {"mode": "off", "user_cooldown_seconds": 20, "live": True}
COMMANDS = ("linkxray", "checklink")
MENU_BUTTON = {"text": "\U0001F517 Link X-Ray (/linkxray)", "callback_data": "linkxray:how"}
BACKEND_RUNNER = None
MAX_CONCURRENT_CHECKS = 2
SYNC = False
_cool = {}
_lock = threading.Lock()
_checks = threading.BoundedSemaphore(MAX_CONCURRENT_CHECKS)


def cfg():
    c = dict(DEFAULTS)
    try:
        with open(CFG_PATH, encoding="utf-8") as f:
            c.update(json.load(f).get("link_xray") or {})
    except Exception as e:
        sys.stderr.write("link_xray config read failed: %s\n" % type(e).__name__)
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


LOG_CMD_RE = re.compile(r"(?i)^\s*/(?:linkxray|checklink)(?:@\w+)?(?:\s|$)")


def is_secret(rest):
    rest = (rest or "").strip()
    if not rest:
        return False
    try:
        return SG.detect_secret(rest[:20000]) is not None
    except Exception:
        return len(rest.split()) >= 12 or len(rest) >= 64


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
    live = bool(cfg().get("live", True))
    if not _checks.acquire(timeout=60):
        return (R.ICON + " Link X-Ray is busy with other checks right now. Please try again in a minute. " + R.NFA), False
    try:
        text, secret = R.run(rest, live=live, backend_runner=BACKEND_RUNNER)
    finally:
        _checks.release()
    if _u16(text) > 4096:
        text = text[:3800].rsplit("\n", 1)[0] + "\n\n(Shortened.) " + R.NFA
    return text, secret


def _delete_secret(B, msg):
    try:
        if not getattr(B, "DRY_RUN", False):
            B.act("deleteMessage", "linkxray_secret_paste", chat_id=B.CHAT_ID,
                  message_id=int(msg.get("message_id")))
        else:
            B.log("WOULD_deleteMessage", why="linkxray_secret_paste", message_id=msg.get("message_id"))
    except Exception:
        sys.stderr.write("link_xray: could not delete secret paste\n")


def _work(B, msg, cmd, rest, tid):
    secret = False
    try:
        text, secret = build(rest)
    except Exception as e:
        B.log("link_xray_error", error=B.redact(type(e).__name__))
        text = R.ICON + " Couldn't run Link X-Ray right now. Please try again shortly. " + R.NFA
    if secret:
        _delete_secret(B, msg)
        B.log("link_xray_secret_refused", cmd=cmd)
    B.send(text, "command:/%s" % cmd, reply_to=None if secret else msg.get("message_id"), thread=tid)


def on_command(B, st, msg, cmd, rest):
    m = mode()
    if m == "off" or (m == "admins" and not B.is_privileged(msg)):
        return False
    uid = (msg.get("from") or {}).get("id") or 0
    if not is_secret(rest):
        if _cooldown("user:%s" % uid, float(cfg().get("user_cooldown_seconds", 20))) and not B.is_privileged(msg):
            B.log("command_cooldown", cmd=cmd, key="link_xray")
            return True
    tid = B.msg_thread(msg)
    if SYNC:
        _work(B, msg, cmd, rest, tid)
    else:
        threading.Thread(target=_work, args=(B, msg, cmd, rest, tid), daemon=True).start()
    return True


def on_menu_callback(B, cb):
    try:
        B.act("answerCallbackQuery", "linkxray_menu_ack", callback_query_id=cb.get("id"),
              text="Type /linkxray then a link")
    except Exception:
        sys.stderr.write("link_xray: could not answer menu tap\n")
    m = mode()
    if m == "off" or (m == "admins" and not B.is_privileged({"from": cb.get("from") or {}})):
        return False
    uid = (cb.get("from") or {}).get("id") or 0
    if _cooldown("menu:%s" % uid, 20):
        return True
    msg = cb.get("message") or {}
    tid = B.msg_thread(msg) if msg else None
    markup = {"inline_keyboard": [[{"text": "\U0001F4CB Copy /linkxray ", "copy_text": {"text": "/linkxray "}}]]}
    B.send(usage_text(), "command:/linkxray:menu", reply_to=msg.get("message_id"), thread=tid, reply_markup=markup)
    return True


if __name__ == "__main__":
    print(build(" ".join(sys.argv[1:]))[0])
