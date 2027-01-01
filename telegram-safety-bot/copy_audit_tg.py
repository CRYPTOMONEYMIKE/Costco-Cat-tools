#!/usr/bin/env python3
"""/copyaudit (alias /whaleaudit) Copy-Trader Wallet Audit for the Costco Cat group (Dec 25 2026).

Runs Copy-Trader Wallet Audit (/workspace/tools/copy-audit): a read-only audit of a PUBLIC Solana wallet that checks whether
its headline PnL is real and copyable, or a trap (one lucky trade, transferred-in tokens sold as fake profit,
first-block snipes), and replays the trades with a copy delay, buy size and fees.
Accepts a public wallet, a Solscan / Solana Explorer / SolanaFM / Solana Beach wallet link, optional window
(7d, 30d, 90d, all) and copy delay (1b, 2b, 5s, 15s).
Demos: /copyaudit demo trap | lottery | dump | swing.

Ported from the Costco Cat Copy-Trader Wallet Audit web app with automated parity tests.

/copytrap is NOT an alias: it stays the existing Phase 14A Copy-Trader Trap Check.

Seed phrases (12/24 words), Solana/EVM private keys, and JSON keypairs are refused before any logging or
network call, never echoed or logged, and the pasted message is deleted when possible. Valid public wallet
addresses and Solscan / explorer wallet links are not treated as secrets.
Label-safe: no @ mentions and no clickable links in answers. bot.send disables link previews.
Config: config.json -> "copy_audit": {"mode": "off|admins|public", "user_cooldown_seconds": 20}.
Edit live, no restart.
"""
import json
import os
import re
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
CA_DIR = os.environ.get("COPY_AUDIT_DIR") or "/workspace/tools/copy-audit"
if CA_DIR not in sys.path:
    sys.path.insert(0, CA_DIR)
from caudit import inputs as I  # noqa: E402
from caudit import render as R  # noqa: E402

CFG_PATH = os.path.join(HERE, "config.json")
DEFAULTS = {"mode": "off", "user_cooldown_seconds": 20}
COMMANDS = ("copyaudit", "whaleaudit")
MENU_BUTTON = {"text": "\U0001F575\uFE0F Copy-Trader Audit (/copyaudit)", "callback_data": "copyaudit:how"}
SCAN_IMPL = None
MAX_CONCURRENT_CHECKS = 2
SYNC = False
_cool = {}
_lock = threading.Lock()
_checks = threading.BoundedSemaphore(MAX_CONCURRENT_CHECKS)


def cfg():
    c = dict(DEFAULTS)
    try:
        with open(CFG_PATH, encoding="utf-8") as f:
            c.update(json.load(f).get("copy_audit") or {})
    except Exception as e:
        sys.stderr.write("copy_audit config read failed: %s\n" % type(e).__name__)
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


LOG_CMD_RE = re.compile(r"(?i)^\s*/(?:copyaudit|whaleaudit)(?:@\w+)?(?:\s|$)")


def is_secret(rest):
    rest = (rest or "").strip()
    if not rest:
        return False
    try:
        # KEP-605 (Dec 30 2026): a public Solana tx signature (or explorer /tx/ link) is not a secret; it is answered
        # with "that is a transaction" instead of being deleted. Keypairs / seeds are still secrets.
        import dm_secret_guard
        if dm_secret_guard.public_tx_signature_arg(rest):
            return False
    except Exception:  # noqa: BLE001 - fall through to the normal secret check
        pass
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
    try:
        import dm_secret_guard
        if dm_secret_guard.public_tx_signature_arg(rest):   # KEP-605: explain, never delete, never look up
            return (R.ICON + " That looks like a transaction signature or transaction link, not a wallet. Copy-Trader Wallet Audit checks a "
                    "wallet: send the wallet's public address or its Solscan account link. To check a transaction, use "
                    "/sandwichcheck or /signdecoder. " + R.NFA), False
    except Exception:  # noqa: BLE001
        pass
    if not _checks.acquire(timeout=90):
        return (R.ICON + " Copy-Trader Wallet Audit is busy with other checks right now. Please try again in a minute. " + R.NFA), False
    try:
        text, secret = R.run(rest, scan_impl=SCAN_IMPL)
    finally:
        _checks.release()
    if _u16(text) > 4096:
        text = text[:3800].rsplit("\n", 1)[0] + "\n\n(Shortened.) " + R.NFA
    return text, secret


def _delete_secret(B, msg):
    try:
        if not getattr(B, "DRY_RUN", False):
            B.act("deleteMessage", "copyaudit_secret_paste", chat_id=B.CHAT_ID,
                  message_id=int(msg.get("message_id")))
        else:
            B.log("WOULD_deleteMessage", why="copyaudit_secret_paste", message_id=msg.get("message_id"))
    except Exception:  # noqa: BLE001
        sys.stderr.write("copy_audit: could not delete secret paste\n")


def _work(B, msg, cmd, rest, tid):
    secret = False
    try:
        text, secret = build(rest)
    except Exception as e:  # noqa: BLE001
        B.log("copy_audit_error", error=B.redact(type(e).__name__))
        text = R.ICON + " Couldn't run Copy-Trader Wallet Audit right now. Please try again shortly. " + R.NFA
    if secret:
        _delete_secret(B, msg)
        B.log("copy_audit_secret_refused", cmd=cmd)
    B.send(text, "command:/%s" % cmd, reply_to=None if secret else msg.get("message_id"), thread=tid)


def on_command(B, st, msg, cmd, rest):
    m = mode()
    if m == "off" or (m == "admins" and not B.is_privileged(msg)):
        return False
    uid = (msg.get("from") or {}).get("id") or 0
    if not is_secret(rest):
        if _cooldown("user:%s" % uid, float(cfg().get("user_cooldown_seconds", 20))) and not B.is_privileged(msg):
            B.log("command_cooldown", cmd=cmd, key="copy_audit")
            return True
    tid = B.msg_thread(msg)
    if SYNC:
        _work(B, msg, cmd, rest, tid)
    else:
        threading.Thread(target=_work, args=(B, msg, cmd, rest, tid), daemon=True).start()
    return True


def on_menu_callback(B, cb):
    try:
        B.act("answerCallbackQuery", "copyaudit_menu_ack", callback_query_id=cb.get("id"),
              text="Type /copyaudit then a public wallet")
    except Exception:  # noqa: BLE001
        sys.stderr.write("copy_audit: could not answer menu tap\n")
    m = mode()
    if m == "off" or (m == "admins" and not B.is_privileged({"from": cb.get("from") or {}})):
        return False
    uid = (cb.get("from") or {}).get("id") or 0
    if _cooldown("menu:%s" % uid, 20):
        return True
    msg = cb.get("message") or {}
    tid = B.msg_thread(msg) if msg else None
    markup = {"inline_keyboard": [[{"text": "\U0001F4CB Copy /copyaudit ", "copy_text": {"text": "/copyaudit "}}]]}
    B.send(usage_text(), "command:/copyaudit:menu", reply_to=msg.get("message_id"), thread=tid, reply_markup=markup)
    return True


if __name__ == "__main__":
    print(build(" ".join(sys.argv[1:]))[0])
