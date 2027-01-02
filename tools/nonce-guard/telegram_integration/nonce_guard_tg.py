#!/usr/bin/env python3
"""/nonceguard Nonce Guard for the Costco Cat group (Dec 25 2026).

Runs Nonce Guard (/workspace/tools/nonce-guard): a read-only check of a PUBLIC Solana wallet for (1) wallet owner
takeover (the account is no longer owned by the System Program) and (2) durable nonce activity in the last 35
transactions ("sign now, drain later"). Ported from the Nonce Guard web v2 that Kepler #2 marked
APPROVED - good to publish on Dec 23 2026, keeping its fixes (takeover never hidden by a later RPC error, expanded
Secret Guard, null-transaction handling).

/nonce, /nonces and /noncecheck are NOT used: they are the older Phase 16 durable-nonce check.

Seed phrases (12/15/18/21/24, numbered lists, leading prose), private keys (base58 64-byte, 64/128 hex, PEM,
xprv/yprv/zprv, nsec1) and JSON keypair bytes are refused before any network call, never echoed or logged, and the
pasted message is deleted when possible. Label-safe: no @ mentions, no links.
Config: config.json -> "nonce_guard": {"mode": "off|admins|public", "user_cooldown_seconds": 20}. Edit live, no restart.
"""
import json
import os
import re
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
NG_DIR = os.environ.get("NONCE_GUARD_DIR") or "/workspace/tools/nonce-guard"
if NG_DIR not in sys.path:
    sys.path.insert(0, NG_DIR)
from ng import render as R  # noqa: E402
from ng.check import run_check  # noqa: E402
from ng.rpc import NonceGuardClient  # noqa: E402
from ng.secret_guard import guard_wallet_input  # noqa: E402

CFG_PATH = os.path.join(HERE, "config.json")
DEFAULTS = {"mode": "off", "user_cooldown_seconds": 20}
COMMANDS = ("nonceguard",)
MENU_BUTTON = {"text": "\U0001F570\uFE0F Nonce Guard (/nonceguard)", "callback_data": "nonceguard:how"}
CLIENT_FACTORY = NonceGuardClient
MAX_CONCURRENT_CHECKS = 2
SYNC = False          # tests set True to run inline
_cool = {}
_lock = threading.Lock()
_checks = threading.BoundedSemaphore(MAX_CONCURRENT_CHECKS)


def cfg():
    c = dict(DEFAULTS)
    try:
        with open(CFG_PATH, encoding="utf-8") as f:
            c.update(json.load(f).get("nonce_guard") or {})
    except Exception as e:
        sys.stderr.write("nonce_guard config read failed: %s\n" % type(e).__name__)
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


LOG_CMD_RE = re.compile(r"(?i)^\s*/nonceguard(?:@\w+)?(?:\s|$)")


def redact_for_log(text):
    """Return a redacted copy of a '/nonceguard <secret>' line for recent.jsonl / the queue, or None if not ours.

    Uses the same Secret Guard as the command, so base58 64-byte keys and numbered seed lists (which the shared
    log redaction misses) are stored only as '/nonceguard [redacted potential secret]'. Never returns the secret."""
    s = str(text or "")
    m = LOG_CMD_RE.match(s)
    if not m:
        return None
    if is_secret(s[m.end():]):
        return "/nonceguard [redacted potential secret]"
    return s


def usage_text():
    return R.usage()


def is_secret(rest):
    rest = (rest or "").strip()
    if not rest:
        return False
    g = guard_wallet_input(rest)
    return (not g["ok"]) and g["kind"] != "invalid"


def build(rest):
    """Return (text, secret_refused). Each call has its own result; nothing is shared between requests."""
    rest = (rest or "").strip()
    if is_secret(rest):
        # Refuse secrets before anything else (no semaphore wait, no network call).
        g = guard_wallet_input(rest)
        return R.render({"status": "secret", "message": g["message"]}), True
    if not _checks.acquire(timeout=90):
        return ("\U0001F570\uFE0F Nonce Guard is busy with other checks right now. Please try again in a minute. "
                + R.NFA), False
    try:
        res = run_check(rest, CLIENT_FACTORY)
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
        B.log("nonce_guard_error", error=B.redact(type(e).__name__))
        text = "\U0001F570\uFE0F Couldn't run Nonce Guard right now. Please try again shortly. " + R.NFA
    if secret:
        # A seed phrase / private key was pasted after /nonceguard: remove it from the group if we can. Never quote it.
        try:
            if not getattr(B, "DRY_RUN", False):
                B.act("deleteMessage", "nonceguard_secret_paste", chat_id=B.CHAT_ID,
                      message_id=int(msg.get("message_id")))
            else:
                B.log("WOULD_deleteMessage", why="nonceguard_secret_paste", message_id=msg.get("message_id"))
        except Exception:
            sys.stderr.write("nonce_guard: could not delete secret paste\n")
        B.log("nonce_guard_secret_refused", cmd=cmd)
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
            B.log("command_cooldown", cmd=cmd, key="nonce_guard")
            return True
    tid = B.msg_thread(msg)
    if SYNC:
        _work(B, msg, cmd, rest, tid)
    else:
        threading.Thread(target=_work, args=(B, msg, cmd, rest, tid), daemon=True).start()
    return True


def on_menu_callback(B, cb):
    """Tap on the /tools menu 'Nonce Guard' button: answer the tap and post how to use it in the same topic."""
    try:
        B.act("answerCallbackQuery", "nonceguard_menu_ack", callback_query_id=cb.get("id"),
              text="Type /nonceguard then a public wallet address")
    except Exception:
        sys.stderr.write("nonce_guard: could not answer menu tap\n")
    m = mode()
    if m == "off" or (m == "admins" and not B.is_privileged({"from": cb.get("from") or {}})):
        return False
    uid = (cb.get("from") or {}).get("id") or 0
    if _cooldown("menu:%s" % uid, 20):
        return True
    msg = cb.get("message") or {}
    tid = B.msg_thread(msg) if msg else None
    markup = {"inline_keyboard": [[{"text": "\U0001F4CB Copy /nonceguard ", "copy_text": {"text": "/nonceguard "}}]]}
    B.send(usage_text(), "command:/nonceguard:menu", reply_to=msg.get("message_id"), thread=tid, reply_markup=markup)
    return True


if __name__ == "__main__":
    print(build(" ".join(sys.argv[1:]))[0])
