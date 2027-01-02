#!/usr/bin/env python3
"""/taxpnl (alias /costbasis) Year-End PnL / Cost-Basis Helper for the Costco Cat group (Dec 25 2026).

Runs the Year-End PnL Helper (/workspace/tools/pnl-helper): given a PUBLIC Solana wallet (or a Solscan / Solana
Explorer account link) it reads this year's public swaps and transfers and gives a plain-English estimate of
realized wins and losses (FIFO cost basis from the SOL actually spent), top winning and losing tokens, swap count
and fees paid, with notes on what is estimated and what needs a tax pro. Add "csv" to get a CSV file of the swaps.
Offline demos: /taxpnl demo profit | demo loss | demo active.

/pnl is NOT a command here.

Seed phrases (12/15/18/21/24 words, comma/semicolon lists), private keys (base58/base64 keypairs, 64/128-hex keys,
WIF, PEM, xprv family, nsec1), JSON keypairs and private keys hidden inside explorer links are refused before any
logging or network call, never echoed or logged, and the pasted message is deleted when possible. Valid public
wallet addresses and explorer links are not secrets.
Label-safe: no @ mentions, no links.
Config: config.json -> "pnl_helper": {"mode": "off|admins|public", "user_cooldown_seconds": 30}. Edit live, no restart.
"""
import json
import os
import re
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
PH_DIR = os.environ.get("PNL_HELPER_DIR") or "/workspace/tools/pnl-helper"
if PH_DIR not in sys.path:
    sys.path.insert(0, PH_DIR)
from pnlhelper import check as C  # noqa: E402
from pnlhelper import inputs as I  # noqa: E402
from pnlhelper import render as R  # noqa: E402

CFG_PATH = os.path.join(HERE, "config.json")
DEFAULTS = {"mode": "off", "user_cooldown_seconds": 30}
COMMANDS = ("taxpnl", "costbasis")
MENU_BUTTON = {"text": "\U0001F4CA Year-End PnL (/taxpnl)", "callback_data": "taxpnl:how"}
RPC_TRANSPORT = None      # tests replace the Solana RPC transport
GET_TRANSPORT = None      # tests replace the Jupiter / DexScreener transport
MAX_CONCURRENT_CHECKS = 2
SYNC = False          # tests set True to run inline
_cool = {}
_lock = threading.Lock()
_checks = threading.BoundedSemaphore(MAX_CONCURRENT_CHECKS)


def cfg():
    c = dict(DEFAULTS)
    try:
        with open(CFG_PATH, encoding="utf-8") as f:
            c.update(json.load(f).get("pnl_helper") or {})
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("pnl_helper config read failed: %s\n" % type(e).__name__)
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


LOG_CMD_RE = re.compile(r"(?i)^\s*/(?:taxpnl|costbasis)(?:@\w+)?(?:\s|$)")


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
    """Return a redacted copy of a '/taxpnl <secret>' line for recent.jsonl / the queue, or None if not ours.

    Uses the same Secret Guard as the command, so secrets are stored only as
    '/taxpnl [redacted potential secret]'. Never returns the secret."""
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
    """Return (text, secret_refused, csv_text, csv_name). Each call has its own result."""
    rest = (rest or "").strip()
    if is_secret(rest):
        # Refuse secrets before anything else (no semaphore wait, no network call).
        return R.blocked(), True, None, None
    kind = I.parse_input(rest)["kind"]
    if kind == "address":
        if not _checks.acquire(timeout=240):
            return (R.ICON + " Year-End PnL Helper is busy with other lookups right now. Please try again in a minute. "
                    + R.NFA), False, None, None
        try:
            out = C.run(rest, RPC_TRANSPORT, GET_TRANSPORT)
        finally:
            _checks.release()
    else:
        out = C.run(rest, RPC_TRANSPORT, GET_TRANSPORT)
    text, secret, csv_text, csv_name = out
    if _u16(text) > 4096:
        text = text[:3800].rsplit("\n", 1)[0] + "\n\n(Shortened.) " + R.NFA
    return text, secret, csv_text, csv_name


def _delete_secret(B, msg):
    try:
        if not getattr(B, "DRY_RUN", False):
            B.act("deleteMessage", "pnl_helper_secret_paste", chat_id=B.CHAT_ID,
                  message_id=int(msg.get("message_id")))
        else:
            B.log("WOULD_deleteMessage", why="pnl_helper_secret_paste", message_id=msg.get("message_id"))
    except Exception:  # noqa: BLE001
        sys.stderr.write("pnl_helper: could not delete secret paste\n")


def _send_csv(B, msg, tid, csv_text, csv_name):
    """Write the CSV to a private temp file, upload it as a document, then delete the temp file."""
    if not csv_text or not hasattr(B, "send_document"):
        return
    name = re.sub(r"[^A-Za-z0-9._-]", "", csv_name or "pnl.csv") or "pnl.csv"
    tmpdir = tempfile.mkdtemp(prefix="pnl_csv_")
    path = os.path.join(tmpdir, name)
    try:
        with open(path, "w", encoding="utf-8") as f:
            f.write(csv_text)
        B.send_document(path, "command:/taxpnl:csv", caption="Year-End PnL Helper CSV (estimate, not tax advice)",
                        thread=tid, reply_to=msg.get("message_id"))
    except Exception as e:  # noqa: BLE001
        B.log("pnl_helper_csv_error", error=B.redact(type(e).__name__))
    finally:
        try:
            os.remove(path)
        except OSError:
            pass
        try:
            os.rmdir(tmpdir)
        except OSError:
            pass


def _work(B, msg, cmd, rest, tid):
    secret = False
    csv_text = csv_name = None
    try:
        text, secret, csv_text, csv_name = build(rest)
    except Exception as e:  # noqa: BLE001
        # Log only the error type: the pasted text may be sensitive and is never logged.
        B.log("pnl_helper_error", error=B.redact(type(e).__name__))
        text = R.ICON + " Couldn't run the Year-End PnL Helper right now. Please try again shortly. " + R.NFA
    if secret:
        _delete_secret(B, msg)
        B.log("pnl_helper_secret_refused", cmd=cmd)
    B.send(text, "command:/%s" % cmd, reply_to=None if secret else msg.get("message_id"), thread=tid)
    if csv_text and not secret:
        _send_csv(B, msg, tid, csv_text, csv_name)


def on_command(B, st, msg, cmd, rest):
    """Returns False while mode is off (or admins-only for a non-admin) so the bot treats it as an unknown command."""
    m = mode()
    if m == "off" or (m == "admins" and not B.is_privileged(msg)):
        return False
    uid = (msg.get("from") or {}).get("id") or 0
    # A pasted secret is answered with STOP right away, even during the per-user gap, so the member is warned.
    if not is_secret(rest):
        if _cooldown("user:%s" % uid, float(cfg().get("user_cooldown_seconds", 30))) and not B.is_privileged(msg):
            B.log("command_cooldown", cmd=cmd, key="pnl_helper")
            return True
    tid = B.msg_thread(msg)
    if SYNC:
        _work(B, msg, cmd, rest, tid)
    else:
        threading.Thread(target=_work, args=(B, msg, cmd, rest, tid), daemon=True).start()
    return True


def on_menu_callback(B, cb):
    """Tap on the /tools menu 'Year-End PnL' button: answer the tap and post how to use it in the same topic."""
    try:
        B.act("answerCallbackQuery", "pnl_helper_menu_ack", callback_query_id=cb.get("id"),
              text="Type /taxpnl then a public wallet")
    except Exception:  # noqa: BLE001
        sys.stderr.write("pnl_helper: could not answer menu tap\n")
    m = mode()
    if m == "off" or (m == "admins" and not B.is_privileged({"from": cb.get("from") or {}})):
        return False
    uid = (cb.get("from") or {}).get("id") or 0
    if _cooldown("menu:%s" % uid, 20):
        return True
    msg = cb.get("message") or {}
    tid = B.msg_thread(msg) if msg else None
    markup = {"inline_keyboard": [[{"text": "\U0001F4CB Copy /taxpnl ", "copy_text": {"text": "/taxpnl "}}]]}
    B.send(usage_text(), "command:/taxpnl:menu", reply_to=msg.get("message_id"), thread=tid, reply_markup=markup)
    return True


if __name__ == "__main__":
    print(build(" ".join(sys.argv[1:]))[0])
