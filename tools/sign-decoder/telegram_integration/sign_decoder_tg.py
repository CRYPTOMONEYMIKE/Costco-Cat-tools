#!/usr/bin/env python3
"""/signdecoder (alias /decode) Sign Decoder for the Costco Cat group (Dec 25 2026).

Runs Sign Decoder (/workspace/tools/sign-decoder): a read-only before-you-sign Solana transaction decoder. Paste a
base64/base58 transaction (legacy, v0 or v1), a transaction signature or Solscan transaction link, or try a demo.
Ported from the Costco Cat Before-You-Sign Solana Transaction Decoder web app (sign-decoder).

/presign is NOT changed: it stays the older Phase 11B before-you-sign decoder.

Seed phrases (12/15/18/21/24, numbered lists, leading prose), private keys (base58/base64 ed25519 keypairs, 64 hex
seeds, PEM, xprv/yprv/zprv, nsec1) and JSON keypair bytes are refused before any network call, never echoed or logged,
and the pasted message is deleted when possible. Pasted transactions and 64-byte signatures are not secrets.
Label-safe: no @ mentions, no links.
Config: config.json -> "sign_decoder": {"mode": "off|admins|public", "user_cooldown_seconds": 20, "simulate": true}.
Edit live, no restart.
"""
import json
import os
import re
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
SD_DIR = os.environ.get("SIGN_DECODER_DIR") or "/workspace/tools/sign-decoder"
if SD_DIR not in sys.path:
    sys.path.insert(0, SD_DIR)
from sdec import check as C  # noqa: E402
from sdec import render as R  # noqa: E402
from sdec.inputs import classify_user_input  # noqa: E402

CFG_PATH = os.path.join(HERE, "config.json")
DEFAULTS = {"mode": "off", "user_cooldown_seconds": 20, "simulate": True}
COMMANDS = ("signdecoder", "decode")
MENU_BUTTON = {"text": "\U0001F50D Sign Decoder (/signdecoder)", "callback_data": "signdecoder:how"}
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
            c.update(json.load(f).get("sign_decoder") or {})
    except Exception as e:
        sys.stderr.write("sign_decoder config read failed: %s\n" % type(e).__name__)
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


LOG_CMD_RE = re.compile(r"(?i)^\s*/(?:signdecoder|decode)(?:@\w+)?(?:\s|$)")


def is_secret(rest):
    rest = (rest or "").strip()
    if not rest:
        return False
    try:
        return classify_user_input(rest[:40000])["type"] == "secret"
    except Exception:
        # If classification itself fails, fall back to the guard directly.
        from sdec.secret_guard import detect_secret
        return detect_secret(rest[:40000]) is not None


def redact_for_log(text):
    """Return a redacted copy of a '/signdecoder <secret>' line for recent.jsonl / the queue, or None if not ours.

    Uses the same Secret Guard as the command, so seed phrases and keypairs are stored only as
    '/signdecoder [redacted potential secret]'. Never returns the secret."""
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
        from sdec.secret_guard import STOP_MESSAGE
        return R.blocked(classify_user_input(rest[:40000]).get("warning") or STOP_MESSAGE), True
    if not rest:
        return R.usage(), False
    if not _checks.acquire(timeout=120):
        return (R.ICON + " Sign Decoder is busy with other checks right now. Please try again in a minute. "
                + R.NFA), False
    try:
        res = C.run(rest, transport=TRANSPORT, simulate=bool(cfg().get("simulate", True)))
    finally:
        _checks.release()
    text = res["text"]
    if _u16(text) > 4096:
        text = text[:3800].rsplit("\n", 1)[0] + "\n\n(Shortened.) " + R.NFA
    return text, res.get("status") == "blocked"


def _work(B, msg, cmd, rest, tid):
    secret = False
    try:
        text, secret = build(rest)
    except Exception as e:
        # Log only the error type: the pasted text may be sensitive and is never logged.
        B.log("sign_decoder_error", error=B.redact(type(e).__name__))
        text = R.ICON + " Couldn't run Sign Decoder right now. Please try again shortly. " + R.NFA
    if secret:
        # A seed phrase / private key was pasted after the command: remove it from the group if we can. Never quote it.
        try:
            if not getattr(B, "DRY_RUN", False):
                B.act("deleteMessage", "signdecoder_secret_paste", chat_id=B.CHAT_ID,
                      message_id=int(msg.get("message_id")))
            else:
                B.log("WOULD_deleteMessage", why="signdecoder_secret_paste", message_id=msg.get("message_id"))
        except Exception:
            sys.stderr.write("sign_decoder: could not delete secret paste\n")
        B.log("sign_decoder_secret_refused", cmd=cmd)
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
            B.log("command_cooldown", cmd=cmd, key="sign_decoder")
            return True
    tid = B.msg_thread(msg)
    if SYNC:
        _work(B, msg, cmd, rest, tid)
    else:
        threading.Thread(target=_work, args=(B, msg, cmd, rest, tid), daemon=True).start()
    return True


def on_menu_callback(B, cb):
    """Tap on the /tools menu 'Sign Decoder' button: answer the tap and post how to use it in the same topic."""
    try:
        B.act("answerCallbackQuery", "signdecoder_menu_ack", callback_query_id=cb.get("id"),
              text="Type /signdecoder then paste the transaction or signature")
    except Exception:
        sys.stderr.write("sign_decoder: could not answer menu tap\n")
    m = mode()
    if m == "off" or (m == "admins" and not B.is_privileged({"from": cb.get("from") or {}})):
        return False
    uid = (cb.get("from") or {}).get("id") or 0
    if _cooldown("menu:%s" % uid, 20):
        return True
    msg = cb.get("message") or {}
    tid = B.msg_thread(msg) if msg else None
    markup = {"inline_keyboard": [[{"text": "\U0001F4CB Copy /signdecoder ", "copy_text": {"text": "/signdecoder "}}]]}
    B.send(usage_text(), "command:/signdecoder:menu", reply_to=msg.get("message_id"), thread=tid, reply_markup=markup)
    return True


if __name__ == "__main__":
    print(build(" ".join(sys.argv[1:]))[0])
