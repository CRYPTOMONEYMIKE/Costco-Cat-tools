#!/usr/bin/env python3
"""/sandwichcheck (alias /mevcheck) Sandwich Check for the Costco Cat group (Dec 25 2026).

Runs Sandwich Check (/workspace/tools/sandwich-check): a read-only "was I sandwiched?" check for a public wallet
(up to 25 recent swap blocks), one transaction signature, or a token mint / pool (recent blocks on that market).
Ported from the "Was I Sandwiched?" web v2 that Kepler #2 approved on Dec 23 2026 (v2 review, 30/30), keeping its fixes
(SOL/USD pricing for pool scans, v0 loaded addresses, partial coverage with hits, USDC-only hero, multi-hit hero sum,
sell-side wording, token-mint filter, no_swaps status, sub-cent USD).

/sandwich is NOT used: it is the older MEV / Sandwich Attack Detector, which is unchanged.

Seed phrases (12/15/18/21/24, numbered lists, leading prose), private keys (base58 keypairs, 64/128 hex seeds, PEM,
xprv/yprv/zprv, nsec1) and JSON keypair bytes are refused before any network call, never echoed or logged, and the
pasted message is deleted when possible. Public transaction signatures are allowed (they are not keypairs).
Label-safe: no @ mentions, no links.
Config: config.json -> "sandwich_check": {"mode": "off|admins|public", "user_cooldown_seconds": 30}. Edit live, no restart.
"""
import json
import os
import re
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
SC_DIR = os.environ.get("SANDWICH_CHECK_DIR") or "/workspace/tools/sandwich-check"
if SC_DIR not in sys.path:
    sys.path.insert(0, SC_DIR)
from swc import render as R  # noqa: E402
from swc import rpc  # noqa: E402
from swc.check import run_check  # noqa: E402
from swc.secret_guard import guard_input  # noqa: E402

CFG_PATH = os.path.join(HERE, "config.json")
DEFAULTS = {"mode": "off", "user_cooldown_seconds": 30}
COMMANDS = ("sandwichcheck", "mevcheck")
MENU_BUTTON = {"text": "\U0001F96A Sandwich Check (/sandwichcheck)", "callback_data": "sandwichcheck:how"}
TRANSPORT = None      # tests replace the network transport (RPC POST + GeckoTerminal GET)
MAX_CONCURRENT_CHECKS = 2
SYNC = False          # tests set True to run inline
_cool = {}
_lock = threading.Lock()
_checks = threading.BoundedSemaphore(MAX_CONCURRENT_CHECKS)


def cfg():
    c = dict(DEFAULTS)
    try:
        with open(CFG_PATH, encoding="utf-8") as f:
            c.update(json.load(f).get("sandwich_check") or {})
    except Exception as e:
        sys.stderr.write("sandwich_check config read failed: %s\n" % type(e).__name__)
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


LOG_CMD_RE = re.compile(r"(?i)^\s*/(?:sandwichcheck|mevcheck)(?:@\w+)?(?:\s|$)")


def is_secret(rest):
    rest = (rest or "").strip()
    if not rest:
        return False
    g = guard_input(rest[:20000])
    return (not g["ok"]) and g["kind"] not in ("invalid", "empty")


def redact_for_log(text):
    """Return a redacted copy of a '/sandwichcheck <secret>' line for recent.jsonl / the queue, or None if not ours.

    Uses the same Secret Guard as the command, so keypairs and numbered seed lists are stored only as
    '/sandwichcheck [redacted potential secret]'. Never returns the secret."""
    s = str(text or "")
    m = LOG_CMD_RE.match(s)
    if not m:
        return None
    if is_secret(s[m.end():]):
        return s[:m.end()].strip() + " [redacted potential secret]"
    return s


def usage_text():
    return R.usage()


def build(rest):
    """Return (text, secret_refused). Each call has its own result; nothing is shared between requests."""
    rest = (rest or "").strip()
    if is_secret(rest):
        # Refuse secrets before anything else (no semaphore wait, no network call).
        g = guard_input(rest[:20000])
        return R.render({"status": "blocked", "message": g["message"]}), True
    if not rest:
        return R.usage(), False
    if not _checks.acquire(timeout=120):
        return ("\U0001F96A Sandwich Check is busy with other checks right now. Please try again in a minute. "
                + R.DISCLAIMER), False
    try:
        # Review fix H1: pass TRANSPORT (None in production) so the incomplete-history guard runs.
        res = run_check(rest, transport=TRANSPORT, gecko=TRANSPORT or rpc.http_json)
    finally:
        _checks.release()
    text = R.render(res)
    if len(text.encode("utf-16-le")) // 2 > 4096:
        text = text[:3800].rsplit("\n", 1)[0] + "\n\n(Shortened.) " + R.DISCLAIMER
    return text, False


def _work(B, msg, cmd, rest, tid):
    secret = False
    try:
        text, secret = build(rest)
    except Exception as e:
        # Log only the error type: the pasted text may be sensitive and is never logged.
        B.log("sandwich_check_error", error=B.redact(type(e).__name__))
        text = "\U0001F96A Couldn't run Sandwich Check right now. Please try again shortly. " + R.DISCLAIMER
    if secret:
        # A seed phrase / private key was pasted after the command: remove it from the group if we can. Never quote it.
        try:
            if not getattr(B, "DRY_RUN", False):
                B.act("deleteMessage", "sandwichcheck_secret_paste", chat_id=B.CHAT_ID,
                      message_id=int(msg.get("message_id")))
            else:
                B.log("WOULD_deleteMessage", why="sandwichcheck_secret_paste", message_id=msg.get("message_id"))
        except Exception:
            sys.stderr.write("sandwich_check: could not delete secret paste\n")
        B.log("sandwich_check_secret_refused", cmd=cmd)
    B.send(text, "command:/%s" % cmd, reply_to=None if secret else msg.get("message_id"), thread=tid)


def on_command(B, st, msg, cmd, rest):
    """Returns False while mode is off (or admins-only for a non-admin) so the bot treats it as an unknown command."""
    m = mode()
    if m == "off" or (m == "admins" and not B.is_privileged(msg)):
        return False
    uid = (msg.get("from") or {}).get("id") or 0
    # A pasted secret is answered with STOP right away, even during the per-user gap, so the member is warned.
    if not is_secret(rest):
        if _cooldown("user:%s" % uid, float(cfg().get("user_cooldown_seconds", 30))) and not B.is_privileged(msg):
            B.log("command_cooldown", cmd=cmd, key="sandwich_check")
            return True
    tid = B.msg_thread(msg)
    if SYNC:
        _work(B, msg, cmd, rest, tid)
    else:
        threading.Thread(target=_work, args=(B, msg, cmd, rest, tid), daemon=True).start()
    return True


def on_menu_callback(B, cb):
    """Tap on the /tools menu 'Sandwich Check' button: answer the tap and post how to use it in the same topic."""
    try:
        B.act("answerCallbackQuery", "sandwichcheck_menu_ack", callback_query_id=cb.get("id"),
              text="Type /sandwichcheck then a public wallet, tx or pool")
    except Exception:
        sys.stderr.write("sandwich_check: could not answer menu tap\n")
    m = mode()
    if m == "off" or (m == "admins" and not B.is_privileged({"from": cb.get("from") or {}})):
        return False
    uid = (cb.get("from") or {}).get("id") or 0
    if _cooldown("menu:%s" % uid, 20):
        return True
    msg = cb.get("message") or {}
    tid = B.msg_thread(msg) if msg else None
    markup = {"inline_keyboard": [[{"text": "\U0001F4CB Copy /sandwichcheck ", "copy_text": {"text": "/sandwichcheck "}}]]}
    B.send(usage_text(), "command:/sandwichcheck:menu", reply_to=msg.get("message_id"), thread=tid, reply_markup=markup)
    return True


if __name__ == "__main__":
    print(build(" ".join(sys.argv[1:]))[0])
