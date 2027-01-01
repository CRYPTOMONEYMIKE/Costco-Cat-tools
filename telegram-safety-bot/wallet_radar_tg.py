#!/usr/bin/env python3
"""/walletradar (alias /delegates) Wallet Radar for the Costco Cat group (Dec 25 2026).

Runs Wallet Radar (/workspace/tools/wallet-radar): a read-only check of a PUBLIC wallet for risky token delegates,
Token-2022 permanent-delegate / close-authority traps (Solana) and unlimited / risky token approvals (EVM: Ethereum,
Base, Arbitrum, BSC, Polygon). Ported from the Costco Cat Wallet Radar web app (Dec 22 2026 build).

/approvals is NOT used: it is the existing Phase 12B EVM token & NFT approval viewer.

Seed phrases (12/15/18/21/24, numbered lists, leading prose), private keys (base58 keypairs, 64/128 hex seeds, PEM,
xprv/yprv/zprv, nsec1) and JSON keypair bytes are refused before any network call, never echoed or logged, and the
pasted message is deleted when possible. Label-safe: no @ mentions, no links.
Config: config.json -> "wallet_radar": {"mode": "off|admins|public", "user_cooldown_seconds": 20}. Edit live, no restart.
"""
import json
import os
import re
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
WR_DIR = os.environ.get("WALLET_RADAR_DIR") or "/workspace/tools/wallet-radar"
if WR_DIR not in sys.path:
    sys.path.insert(0, WR_DIR)
from wradar import check as C  # noqa: E402
from wradar import render as R  # noqa: E402
from wradar.secret_guard import guard_wallet_input  # noqa: E402

CFG_PATH = os.path.join(HERE, "config.json")
DEFAULTS = {"mode": "off", "user_cooldown_seconds": 20}
COMMANDS = ("walletradar", "delegates")
MENU_BUTTON = {"text": "\U0001F4E1 Wallet Radar (/walletradar)", "callback_data": "walletradar:how"}
TRANSPORT = None      # tests replace the network transport
MAX_CONCURRENT_CHECKS = 2
SYNC = False          # tests set True to run inline
_cool = {}
_lock = threading.Lock()
_checks = threading.BoundedSemaphore(MAX_CONCURRENT_CHECKS)


def cfg():
    c = dict(DEFAULTS)
    try:
        with open(CFG_PATH, encoding="utf-8") as f:
            c.update(json.load(f).get("wallet_radar") or {})
    except Exception as e:
        sys.stderr.write("wallet_radar config read failed: %s\n" % type(e).__name__)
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


LOG_CMD_RE = re.compile(r"(?i)^\s*/(?:walletradar|delegates)(?:@\w+)?(?:\s|$)")


def is_secret(rest):
    rest = (rest or "").strip()
    if not rest:
        return False
    g = guard_wallet_input(rest[:20000])
    return (not g["ok"]) and g["kind"] not in ("invalid", "empty")


def redact_for_log(text):
    """Return a redacted copy of a '/walletradar <secret>' line for recent.jsonl / the queue, or None if not ours.

    Uses the same Secret Guard as the command, so keypairs and numbered seed lists are stored only as
    '/walletradar [redacted potential secret]'. Never returns the secret."""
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
        g = guard_wallet_input(rest[:20000])
        return R.render_blocked(g["message"]), True
    if not rest or rest.lower() == "demo":
        return R.usage(), False
    if not _checks.acquire(timeout=120):
        return (R.ICON + " Wallet Radar is busy with other checks right now. Please try again in a minute. "
                + R.NFA), False
    try:
        res = C.run_check(rest, transport=TRANSPORT)
    finally:
        _checks.release()
    text = C.render(res)
    if _u16(text) > 4096:
        text = text[:3800].rsplit("\n", 1)[0] + "\n\n(Shortened.) " + R.NFA
    return text, res.get("status") == "blocked"


def _work(B, msg, cmd, rest, tid):
    secret = False
    try:
        text, secret = build(rest)
    except Exception as e:
        # Log only the error type: the pasted text may be sensitive and is never logged.
        B.log("wallet_radar_error", error=B.redact(type(e).__name__))
        text = R.ICON + " Couldn't run Wallet Radar right now. Please try again shortly. " + R.NFA
    if secret:
        # A seed phrase / private key was pasted after the command: remove it from the group if we can. Never quote it.
        try:
            if not getattr(B, "DRY_RUN", False):
                B.act("deleteMessage", "walletradar_secret_paste", chat_id=B.CHAT_ID,
                      message_id=int(msg.get("message_id")))
            else:
                B.log("WOULD_deleteMessage", why="walletradar_secret_paste", message_id=msg.get("message_id"))
        except Exception:
            sys.stderr.write("wallet_radar: could not delete secret paste\n")
        B.log("wallet_radar_secret_refused", cmd=cmd)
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
            B.log("command_cooldown", cmd=cmd, key="wallet_radar")
            return True
    tid = B.msg_thread(msg)
    if SYNC:
        _work(B, msg, cmd, rest, tid)
    else:
        threading.Thread(target=_work, args=(B, msg, cmd, rest, tid), daemon=True).start()
    return True


def on_menu_callback(B, cb):
    """Tap on the /tools menu 'Wallet Radar' button: answer the tap and post how to use it in the same topic."""
    try:
        B.act("answerCallbackQuery", "walletradar_menu_ack", callback_query_id=cb.get("id"),
              text="Type /walletradar then a public wallet address")
    except Exception:
        sys.stderr.write("wallet_radar: could not answer menu tap\n")
    m = mode()
    if m == "off" or (m == "admins" and not B.is_privileged({"from": cb.get("from") or {}})):
        return False
    uid = (cb.get("from") or {}).get("id") or 0
    if _cooldown("menu:%s" % uid, 20):
        return True
    msg = cb.get("message") or {}
    tid = B.msg_thread(msg) if msg else None
    markup = {"inline_keyboard": [[{"text": "\U0001F4CB Copy /walletradar ", "copy_text": {"text": "/walletradar "}}]]}
    B.send(usage_text(), "command:/walletradar:menu", reply_to=msg.get("message_id"), thread=tid, reply_markup=markup)
    return True


if __name__ == "__main__":
    print(build(" ".join(sys.argv[1:]))[0])
