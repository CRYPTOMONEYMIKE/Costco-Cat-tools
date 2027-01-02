#!/usr/bin/env python3
"""/firstaid (alias /hacked) Crypto First-Aid for the Costco Cat group (Dec 25 2026).

Runs Crypto First-Aid (/workspace/tools/crypto-first-aid): a read-only emergency triage and recovery checklist for
people who just leaked a seed phrase, signed a bad transaction, connected to a drainer, are being drained, or were hit
by a fake support / recovery scam, on Solana or EVM (Ethereum, Base, Arbitrum, BSC, Polygon). Ported from the Costco
Cat Crypto First-Aid Emergency Kit web app (crypto-first-aid). Fully offline: no network calls at all.

/drainer is NOT an alias: the word "drainer" is a moderation scam phrase, so /drainer would be removed before any
command runs.

Seed phrases (12/15/18/21/24 words, numbered or comma lists, leading prose), private keys (base58/base64 keypairs,
64-hex keys, WIF, PEM, xprv/yprv/zprv/tprv, nsec1) and JSON keypair bytes are refused before anything is stored,
never echoed or logged, and the pasted message is deleted when possible. Every reply warns about recovery-scam DMs.
Label-safe: no @ mentions, no links.
Config: config.json -> "crypto_first_aid": {"mode": "off|admins|public", "user_cooldown_seconds": 10}.
Edit live, no restart.
"""
import json
import os
import re
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
CFA_DIR = os.environ.get("CRYPTO_FIRST_AID_DIR") or "/workspace/tools/crypto-first-aid"
if CFA_DIR not in sys.path:
    sys.path.insert(0, CFA_DIR)
from cfaid import guard as G  # noqa: E402
from cfaid import render as R  # noqa: E402

CFG_PATH = os.path.join(HERE, "config.json")
DEFAULTS = {"mode": "off", "user_cooldown_seconds": 10}
COMMANDS = ("firstaid", "hacked")
MENU_BUTTON = {"text": "\U0001F691 Crypto First-Aid (/firstaid)", "callback_data": "firstaid:how"}
SYNC = False          # tests set True to run inline
_cool = {}
_lock = threading.Lock()

INCIDENT_WORDS = {"seed": "seed-leaked", "signed": "bad-sign", "clicked": "approval-drainer",
                  "draining": "draining", "support": "fake-support"}
CHAIN_BUTTONS = [("solana", "Solana"), ("ethereum", "Ethereum"), ("base", "Base"), ("arbitrum", "Arbitrum"),
                 ("bsc", "BSC"), ("polygon", "Polygon")]


def cfg():
    c = dict(DEFAULTS)
    try:
        with open(CFG_PATH, encoding="utf-8") as f:
            c.update(json.load(f).get("crypto_first_aid") or {})
    except Exception as e:
        sys.stderr.write("crypto_first_aid config read failed: %s\n" % type(e).__name__)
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


LOG_CMD_RE = re.compile(r"(?i)^\s*/(?:firstaid|hacked)(?:@\w+)?(?:\s|$)")


def is_secret(rest):
    rest = (rest or "").strip()
    if not rest:
        return False
    try:
        return G.is_secret(rest[:40000])
    except Exception:
        # Fail closed: if the guard itself breaks, treat long word lists / key-like blobs as secret.
        return len(rest.split()) >= 12 or len(rest) >= 64


def redact_for_log(text):
    """Return a redacted copy of a '/firstaid <secret>' line for recent.jsonl / the queue, or None if not ours.

    A panicked victim may paste their seed phrase after /firstaid. It is stored only as
    '/firstaid [redacted potential secret]'. Never returns the secret."""
    s = str(text or "")
    m = LOG_CMD_RE.match(s)
    if not m:
        return None
    if is_secret(s[m.end():]):
        return s[:m.end()].strip() + " [redacted potential secret]"
    return s


def _btn(text, data):
    return {"text": text, "callback_data": data}


def incident_keyboard(chain=None):
    rows, row = [], []
    for inc in ("seed", "signed", "clicked", "draining", "support"):
        data = "firstaid:p:%s:%s" % (chain, inc) if chain else "firstaid:i:%s" % inc
        row.append(_btn(R.INCIDENT_BUTTON[inc], data))
        if len(row) == 2:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    if chain:
        rows.append([_btn("\U0001F519 Start over", "firstaid:how")])
    else:
        rows.append([_btn("Solana", "firstaid:f:solana"), _btn("EVM (ETH / Base / Arbitrum / BSC / Polygon)",
                                                                "firstaid:f:evm")])
    return {"inline_keyboard": rows}


def chain_keyboard(incident):
    rows = [[_btn(label, "firstaid:p:%s:%s" % (c, incident)) for c, label in CHAIN_BUTTONS[:3]],
            [_btn(label, "firstaid:p:%s:%s" % (c, incident)) for c, label in CHAIN_BUTTONS[3:]],
            [_btn("\U0001F519 Start over", "firstaid:how")]]
    return {"inline_keyboard": rows}


def plan_keyboard(chain, incident):
    word = INCIDENT_WORDS[incident]
    rows = [[_btn(label, "firstaid:p:%s:%s" % (c, incident)) for c, label in CHAIN_BUTTONS[:3]],
            [_btn(label, "firstaid:p:%s:%s" % (c, incident)) for c, label in CHAIN_BUTTONS[3:]]]
    rows.append([{"text": "📋 Copy /firstaid %s %s" % (chain, word),
                  "copy_text": {"text": "/firstaid %s %s" % (chain, word)}}])
    rows.append([_btn("\U0001F519 Other problems", "firstaid:how")])
    return {"inline_keyboard": rows}


def build(rest):
    """Return (text, keyboard or None, secret_refused). Offline."""
    rest = (rest or "").strip()
    if is_secret(rest):
        return R.blocked(), None, True
    text, p = R.build(rest)
    k = p["kind"]
    if k in ("usage", "unknown", "demo_list"):
        kb = incident_keyboard()
    elif k == "family":
        kb = incident_keyboard(p.get("chain") or ("solana" if p["family"] == "solana" else "ethereum"))
    elif k == "incident":
        kb = chain_keyboard(p["incident"])
    elif k == "plan":
        kb = plan_keyboard(p["chain"], p["incident"])
    else:
        kb = None
    return text, kb, False


def _delete_secret(B, msg):
    try:
        if not getattr(B, "DRY_RUN", False):
            B.act("deleteMessage", "firstaid_secret_paste", chat_id=B.CHAT_ID, message_id=int(msg.get("message_id")))
        else:
            B.log("WOULD_deleteMessage", why="firstaid_secret_paste", message_id=msg.get("message_id"))
    except Exception:
        sys.stderr.write("crypto_first_aid: could not delete secret paste\n")


def _work(B, msg, cmd, rest, tid):
    secret = False
    kb = None
    try:
        text, kb, secret = build(rest)
    except Exception as e:
        # Log only the error type: the pasted text may be sensitive and is never logged.
        B.log("crypto_first_aid_error", error=B.redact(type(e).__name__))
        text = R.ICON + " Couldn't open Crypto First-Aid right now. Please try again shortly. " + R.NFA
    if secret:
        _delete_secret(B, msg)
        B.log("crypto_first_aid_secret_refused", cmd=cmd)
    B.send(text, "command:/%s" % cmd, reply_to=None if secret else msg.get("message_id"), thread=tid,
           reply_markup=kb)


def on_command(B, st, msg, cmd, rest):
    """Returns False while mode is off (or admins-only for a non-admin) so the bot treats it as an unknown command."""
    m = mode()
    if m == "off" or (m == "admins" and not B.is_privileged(msg)):
        return False
    uid = (msg.get("from") or {}).get("id") or 0
    # A pasted secret is answered with STOP right away, even during the per-user gap, so the victim is warned.
    if not is_secret(rest):
        if _cooldown("user:%s" % uid, float(cfg().get("user_cooldown_seconds", 10))) and not B.is_privileged(msg):
            B.log("command_cooldown", cmd=cmd, key="crypto_first_aid")
            return True
    tid = B.msg_thread(msg)
    if SYNC:
        _work(B, msg, cmd, rest, tid)
    else:
        threading.Thread(target=_work, args=(B, msg, cmd, rest, tid), daemon=True).start()
    return True


CB_RE = re.compile(r"^firstaid:(how|i:(seed|signed|clicked|draining|support)|f:(solana|evm)|"
                   r"p:(solana|ethereum|base|arbitrum|bsc|polygon):(seed|signed|clicked|draining|support))$")


def callback_to_args(data):
    parts = data.split(":")
    if parts[1] == "how":
        return ""
    if parts[1] == "i":
        return INCIDENT_WORDS[parts[2]]
    if parts[1] == "f":
        return parts[2]
    return "%s %s" % (parts[2], INCIDENT_WORDS[parts[3]])


def on_callback(B, cb):
    """Tap on the /tools 'Crypto First-Aid' button or on any triage quick-pick button."""
    data = str(cb.get("data") or "")
    ok = CB_RE.match(data) is not None
    try:
        B.act("answerCallbackQuery", "firstaid_menu_ack", callback_query_id=cb.get("id"),
              text="Crypto First-Aid: pick what happened" if ok else "Unknown option")
    except Exception:
        sys.stderr.write("crypto_first_aid: could not answer tap\n")
    if not ok:
        return False
    m = mode()
    if m == "off" or (m == "admins" and not B.is_privileged({"from": cb.get("from") or {}})):
        return False
    uid = (cb.get("from") or {}).get("id") or 0
    if _cooldown("menu:%s" % uid, 3):
        return True
    msg = cb.get("message") or {}
    tid = B.msg_thread(msg) if msg else None
    try:
        text, kb, _ = build(callback_to_args(data))
    except Exception as e:
        B.log("crypto_first_aid_error", error=B.redact(type(e).__name__))
        return True
    B.send(text, "command:/firstaid:menu", reply_to=msg.get("message_id"), thread=tid, reply_markup=kb)
    return True


on_menu_callback = on_callback


if __name__ == "__main__":
    print(build(" ".join(sys.argv[1:]))[0])
