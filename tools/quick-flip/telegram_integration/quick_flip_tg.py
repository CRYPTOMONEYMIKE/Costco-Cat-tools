#!/usr/bin/env python3
"""/quickflip (alias /flipcheck) Quick-Flip Check for the Costco Cat group (Dec 26 2026).

Runs Quick-Flip Check (/workspace/tools/quick-flip): given a Solana token mint, a pool address, a $TICKER or a
DexScreener / Solscan / Pump.fun / Birdeye link, it reads the coin's main pool's last trades (GeckoTerminal, up to
300; trades split across pools grouped by tx hash; pools and program accounts left out) and works out, per wallet,
buy USD, sell USD, buy count and sell count. Flippers = wallets with at least one buy and one sell in the window
(bots / market makers with many trades both ways are labelled separately). Flip volume share = (flippers' buys +
sells) / total volume. Only-bought and only-sold wallets are counted too. Plain-English verdict first (MOSTLY
HOLDING / MIXED / MOSTLY QUICK FLIPPING / MOSTLY SELLING / BOTS / MARKET MAKERS DO MOST OF THE TRADING / TOO FEW
TRADES / COULD NOT CHECK), the wallet breakdown and the window length below. Information only, never a buy or sell
signal; flipping is described, not called good or bad.
Offline demos: /quickflip demo holding | demo mixed | demo flipping | demo bots | demo thin.

Seed phrases (12/15/18/21/24 words, comma/semicolon lists), private keys (base58/base64 keypairs, 64/128-hex keys,
WIF, PEM, xprv family, nsec1), JSON keypairs and private keys hidden inside explorer links are refused before any
logging or network call, never echoed or logged, and the pasted message is deleted when possible. Valid public
addresses and explorer links are not secrets.
Label-safe: no @ mentions, no links.
Config: config.json -> "quick_flip": {"mode": "off|admins|public", "user_cooldown_seconds": 30}. Edit live, no restart.
"""
import json
import os
import re
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
QF_DIR = os.environ.get("QUICK_FLIP_DIR") or "/workspace/tools/quick-flip"
if QF_DIR not in sys.path:
    sys.path.insert(0, QF_DIR)
from quickflip import check as C  # noqa: E402
from quickflip import inputs as I  # noqa: E402
from quickflip import render as R  # noqa: E402

CFG_PATH = os.path.join(HERE, "config.json")
DEFAULTS = {"mode": "off", "user_cooldown_seconds": 30}
COMMANDS = ("quickflip", "flipcheck")
MENU_BUTTON = {"text": "\U0001F501 Holding or Quick Flipping? (/quickflip <CA>)", "callback_data": "quickflip:how"}
RPC_TRANSPORT = None      # tests replace the Solana RPC transport
GET_TRANSPORT = None      # tests replace the DexScreener / GeckoTerminal / Jupiter / RugCheck transport
MAX_CONCURRENT_CHECKS = 2
SYNC = False          # tests set True to run inline
_cool = {}
_lock = threading.Lock()
_checks = threading.BoundedSemaphore(MAX_CONCURRENT_CHECKS)


def cfg():
    c = dict(DEFAULTS)
    try:
        with open(CFG_PATH, encoding="utf-8") as f:
            c.update(json.load(f).get("quick_flip") or {})
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("quick_flip config read failed: %s\n" % type(e).__name__)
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


LOG_CMD_RE = re.compile(r"(?i)^\s*/(?:quickflip|flipcheck)(?:@\w+)?(?:\s|$)")


def is_secret(rest):
    rest = (rest or "").strip()
    if not rest:
        return False
    try:
        return I.parse_input(rest[:20000])["kind"] == "secret"
    except Exception:  # noqa: BLE001
        # Fail closed: if the guard itself breaks, treat long word lists / key-like blobs as secret.
        return len(rest.split()) >= 12 or len(rest) >= 64


def redact_for_log(text):
    """Return a redacted copy of a '/quickflip <secret>' line for recent.jsonl / the queue, or None if not ours.

    Uses the same Secret Guard as the command, so secrets are stored only as
    '/quickflip [redacted potential secret]'. Never returns the secret."""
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
    """Return (text, secret_refused). Each call has its own result."""
    rest = (rest or "").strip()
    if is_secret(rest):
        # Refuse secrets before anything else (no semaphore wait, no network call).
        return R.blocked(), True
    kind = I.parse_input(rest)["kind"]
    if kind in ("address", "ticker"):
        if not _checks.acquire(timeout=240):
            return (R.ICON + " Quick-Flip Check is busy with other lookups right now. Please try again in a minute. "
                    + R.NFA), False
        try:
            out = C.run(rest, RPC_TRANSPORT, GET_TRANSPORT)
        finally:
            _checks.release()
    else:
        out = C.run(rest, RPC_TRANSPORT, GET_TRANSPORT)
    text, secret = out
    if _u16(text) > 4096:
        text = text[:3800].rsplit("\n", 1)[0] + "\n\n(Shortened.) " + R.NFA
    return text, secret


def _delete_secret(B, msg):
    try:
        if not getattr(B, "DRY_RUN", False):
            B.act("deleteMessage", "quick_flip_secret_paste", chat_id=B.CHAT_ID,
                  message_id=int(msg.get("message_id")))
        else:
            B.log("WOULD_deleteMessage", why="quick_flip_secret_paste", message_id=msg.get("message_id"))
    except Exception:  # noqa: BLE001
        sys.stderr.write("quick_flip: could not delete secret paste\n")


def _work(B, msg, cmd, rest, tid):
    secret = False
    try:
        text, secret = build(rest)
    except Exception as e:  # noqa: BLE001
        # Log only the error type: the pasted text may be sensitive and is never logged.
        B.log("quick_flip_error", error=B.redact(type(e).__name__))
        text = R.ICON + " Couldn't run Quick-Flip Check right now. Please try again shortly. " + R.NFA
    if secret:
        _delete_secret(B, msg)
        B.log("quick_flip_secret_refused", cmd=cmd)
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
            B.log("command_cooldown", cmd=cmd, key="quick_flip")
            return True
    tid = B.msg_thread(msg)
    if SYNC:
        _work(B, msg, cmd, rest, tid)
    else:
        threading.Thread(target=_work, args=(B, msg, cmd, rest, tid), daemon=True).start()
    return True


def on_menu_callback(B, cb):
    """Tap on the /tools menu 'Quick-Flip Check' button: answer the tap and post how to use it in the same topic."""
    try:
        B.act("answerCallbackQuery", "quick_flip_menu_ack", callback_query_id=cb.get("id"),
              text="Type /quickflip then a coin's contract address")
    except Exception:  # noqa: BLE001
        sys.stderr.write("quick_flip: could not answer menu tap\n")
    m = mode()
    if m == "off" or (m == "admins" and not B.is_privileged({"from": cb.get("from") or {}})):
        return False
    uid = (cb.get("from") or {}).get("id") or 0
    if _cooldown("menu:%s" % uid, 20):
        return True
    msg = cb.get("message") or {}
    tid = B.msg_thread(msg) if msg else None
    markup = {"inline_keyboard": [[{"text": "\U0001F4CB Copy /quickflip ", "copy_text": {"text": "/quickflip "}}]]}
    B.send(usage_text(), "command:/quickflip:menu", reply_to=msg.get("message_id"), thread=tid, reply_markup=markup)
    return True


if __name__ == "__main__":
    print(build(" ".join(sys.argv[1:]))[0])
