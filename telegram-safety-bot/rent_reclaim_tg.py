#!/usr/bin/env python3
"""/rentreclaim (alias /reclaim) Rent Reclaim for the Costco Cat group (Dec 25 2026).

Runs Rent Reclaim (/workspace/tools/rent-reclaim): a read-only scan of a PUBLIC Solana wallet (or Solscan account
link) that counts empty SPL Token and Token-2022 accounts, adds up the rent locked in them (exact lamports, plus a
USD estimate), lists frozen, dust, held and close-authority-restricted accounts separately, and explains how to
close empty accounts safely. Also checks "reclaim SOL" / incinerator links for fake-site signs
(/rentreclaim url <link>). Ported from the Costco Cat Rent Reclaim web app.

/rent is NOT an alias: it is the existing /tools shortcut for the Solana Rent & Dust Checker web app.

Seed phrases (12/15/18/21/24 words, numbered or comma lists, leading prose), private keys (base58/base64 keypairs,
64/128-hex keys, WIF, PEM, xprv family, nsec1) and JSON keypairs are refused before any network call, never echoed
or logged, and the pasted message is deleted when possible. Valid public wallet addresses are not secrets.
Label-safe: no @ mentions, no links.
Config: config.json -> "rent_reclaim": {"mode": "off|admins|public", "user_cooldown_seconds": 20}. Edit live, no restart.
"""
import json
import os
import re
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
RR_DIR = os.environ.get("RENT_RECLAIM_DIR") or "/workspace/tools/rent-reclaim"
if RR_DIR not in sys.path:
    sys.path.insert(0, RR_DIR)
from rrec import check as C  # noqa: E402
from rrec import render as R  # noqa: E402
from rrec import scan as S  # noqa: E402

CFG_PATH = os.path.join(HERE, "config.json")
DEFAULTS = {"mode": "off", "user_cooldown_seconds": 20}
COMMANDS = ("rentreclaim", "reclaim")
MENU_BUTTON = {"text": "\U0001F4B0 Rent Reclaim (/rentreclaim)", "callback_data": "rentreclaim:how"}
RPC_TRANSPORT = None      # tests replace the network transport
PRICE_TRANSPORT = None
MAX_CONCURRENT_CHECKS = 2
SYNC = False          # tests set True to run inline
_cool = {}
_lock = threading.Lock()
_checks = threading.BoundedSemaphore(MAX_CONCURRENT_CHECKS)


def cfg():
    c = dict(DEFAULTS)
    try:
        with open(CFG_PATH, encoding="utf-8") as f:
            c.update(json.load(f).get("rent_reclaim") or {})
    except Exception as e:
        sys.stderr.write("rent_reclaim config read failed: %s\n" % type(e).__name__)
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


LOG_CMD_RE = re.compile(r"(?i)^\s*/(?:rentreclaim|reclaim)(?:@\w+)?(?:\s|$)")


def is_secret(rest):
    rest = (rest or "").strip()
    if not rest:
        return False
    try:
        return S.parse_input(rest[:20000])["kind"] == "secret"
    except Exception:
        # Fail closed: if the guard itself breaks, treat long word lists / key-like blobs as secret.
        return len(rest.split()) >= 12 or len(rest) >= 64


def redact_for_log(text):
    """Return a redacted copy of a '/rentreclaim <secret>' line for recent.jsonl / the queue, or None if not ours.

    Uses the same Secret Guard as the command, so secrets are stored only as
    '/rentreclaim [redacted potential secret]'. Never returns the secret."""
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
    """Return (text, secret_refused). Each call has its own result; nothing is shared between requests."""
    rest = (rest or "").strip()
    if is_secret(rest):
        # Refuse secrets before anything else (no semaphore wait, no network call).
        return R.blocked(), True
    kind = S.parse_input(rest)["kind"]
    if kind in ("wallet", "demo"):
        if not _checks.acquire(timeout=120):
            return (R.ICON + " Rent Reclaim is busy with other scans right now. Please try again in a minute. "
                    + R.NFA), False
        try:
            text, secret = C.run(rest, RPC_TRANSPORT, PRICE_TRANSPORT)
        finally:
            _checks.release()
    else:
        text, secret = C.run(rest, RPC_TRANSPORT, PRICE_TRANSPORT)
    if _u16(text) > 4096:
        text = text[:3800].rsplit("\n", 1)[0] + "\n\n(Shortened.) " + R.NFA
    return text, secret


def _delete_secret(B, msg):
    try:
        if not getattr(B, "DRY_RUN", False):
            B.act("deleteMessage", "rentreclaim_secret_paste", chat_id=B.CHAT_ID,
                  message_id=int(msg.get("message_id")))
        else:
            B.log("WOULD_deleteMessage", why="rentreclaim_secret_paste", message_id=msg.get("message_id"))
    except Exception:
        sys.stderr.write("rent_reclaim: could not delete secret paste\n")


def _work(B, msg, cmd, rest, tid):
    secret = False
    try:
        text, secret = build(rest)
    except Exception as e:
        # Log only the error type: the pasted text may be sensitive and is never logged.
        B.log("rent_reclaim_error", error=B.redact(type(e).__name__))
        text = R.ICON + " Couldn't run Rent Reclaim right now. Please try again shortly. " + R.NFA
    if secret:
        _delete_secret(B, msg)
        B.log("rent_reclaim_secret_refused", cmd=cmd)
    B.send(text, "command:/%s" % cmd, reply_to=None if secret else msg.get("message_id"), thread=tid)


def on_command(B, st, msg, cmd, rest):
    """Returns False while mode is off (or admins-only for a non-admin) so the bot treats it as an unknown command."""
    m = mode()
    if m == "off" or (m == "admins" and not B.is_privileged(msg)):
        return False
    uid = (msg.get("from") or {}).get("id") or 0
    # A pasted secret is answered with STOP right away, even during the per-user gap, so the member is warned.
    if not is_secret(rest):
        if _cooldown("user:%s" % uid, float(cfg().get("user_cooldown_seconds", 20))) and not B.is_privileged(msg):
            B.log("command_cooldown", cmd=cmd, key="rent_reclaim")
            return True
    tid = B.msg_thread(msg)
    if SYNC:
        _work(B, msg, cmd, rest, tid)
    else:
        threading.Thread(target=_work, args=(B, msg, cmd, rest, tid), daemon=True).start()
    return True


def on_menu_callback(B, cb):
    """Tap on the /tools menu 'Rent Reclaim' button: answer the tap and post how to use it in the same topic."""
    try:
        B.act("answerCallbackQuery", "rentreclaim_menu_ack", callback_query_id=cb.get("id"),
              text="Type /rentreclaim then a public wallet address")
    except Exception:
        sys.stderr.write("rent_reclaim: could not answer menu tap\n")
    m = mode()
    if m == "off" or (m == "admins" and not B.is_privileged({"from": cb.get("from") or {}})):
        return False
    uid = (cb.get("from") or {}).get("id") or 0
    if _cooldown("menu:%s" % uid, 20):
        return True
    msg = cb.get("message") or {}
    tid = B.msg_thread(msg) if msg else None
    markup = {"inline_keyboard": [[{"text": "\U0001F4CB Copy /rentreclaim ", "copy_text": {"text": "/rentreclaim "}}]]}
    B.send(usage_text(), "command:/rentreclaim:menu", reply_to=msg.get("message_id"), thread=tid, reply_markup=markup)
    return True


if __name__ == "__main__":
    print(build(" ".join(sys.argv[1:]))[0])
