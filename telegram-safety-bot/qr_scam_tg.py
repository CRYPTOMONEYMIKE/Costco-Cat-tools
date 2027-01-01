#!/usr/bin/env python3
"""/qrscam QR Code Scam Warning for the Costco Cat group (Dec 30 2026).

Beginner safety help before scanning a crypto QR code.
/qrscam
/qrscam signs | protect | happened
Explains QR codes that open a fake site or start a payment, how to check one, and what to do if a scan already led to a wallet prompt.
"""
import json
import math
import os
import re
import sys

import guided_base as GB

HERE = os.path.dirname(os.path.abspath(__file__))
KEY = "qrscam"
CFG_PATH = os.path.join(HERE, "config.json")
DEFAULTS = {"mode": "off", "user_cooldown_seconds": 10}
LIMITS = {"user_cooldown_seconds": (0.0, 3600.0)}
MOD_EXEMPT = False
RUN_ON_OPEN = False
COMMANDS = ("qrscam",)
MENU_BUTTON = {"text": "\U0001F4F7 QR Code Scam Warning", "callback_data": "qrscam:open"}
ICON = "\U0001F4F7"
NFA = "NFA \u00B7 DYOR \U0001F431\U0001F6E1\uFE0F"
JOBS = GB.Jobs(max_running=2, max_waiting=6)
COOL = GB.Cooldown()
SYNC = False

USAGE = (
    ICON + " QR Code Scam Warning\n\n"
    "A QR code can open a website or start a payment. A fake one can lead to a wallet-draining site.\n"
    "Pick a topic:\n"
    "/qrscam signs - signs a QR code may be a scam\n"
    "/qrscam protect - how to check a QR code before you use it\n"
    "/qrscam happened - what to do if a scan opened a wallet prompt\n\n"
    "Never paste a seed phrase or private key.\n\n" + NFA
)

CASES = {
    "signs": [
        "The QR code was sent in a DM, posted by a stranger, or placed over another code.",
        "It opens a site that asks you to connect a wallet, claim a reward, or verify an account.",
        "It asks for your seed phrase or private key.",
        "It starts a payment or approval you did not mean to make.",
    ],
    "protect": [
        "Read the address or site the QR code opens before you continue.",
        "Do not connect a wallet or sign because a QR code asked you to.",
        "Use a saved official site instead of a QR code from a message or a sticker.",
        "Never type your seed phrase after scanning a code.",
    ],
    "happened": [
        "Do not sign, and do not enter your seed phrase.",
        "Close the page. If you already signed or typed a seed phrase, treat the wallet as exposed.",
        "If the seed phrase was entered, move remaining funds to a new wallet created on a clean device.",
        "Anyone who offers to recover the funds for a fee, or asks for your seed phrase, is a scammer.",
    ],
}

ALIASES = {
    "sign": "signs",
    "before": "protect",
    "check": "protect",
    "scanned": "happened",
    "opened": "happened",
}


def cfg():
    c = dict(DEFAULTS)
    try:
        with open(CFG_PATH, encoding="utf-8") as f:
            top = json.load(f)
        section = top.get("qr_scam") if isinstance(top, dict) else None
        if isinstance(section, dict):
            c.update(section)
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("qr_scam config read failed: %s\n" % type(e).__name__)
    for key, (lo, hi) in LIMITS.items():
        v = c.get(key)
        ok = isinstance(v, (int, float)) and not isinstance(v, bool)
        try:
            ok = ok and math.isfinite(v)
        except OverflowError:
            ok = False
        c[key] = DEFAULTS[key] if not ok else min(hi, max(lo, float(v)))
    return c


def mode():
    return str(cfg().get("mode", "off")).lower()


def is_on():
    return mode() == "public"


def handles(cmd):
    return cmd in COMMANDS and mode() in ("admins", "public")


def prompt_text():
    return USAGE


def redact_for_log(text):
    s = str(text or "")
    m = re.match(r"^\s*/qrscam(?:@\w+)?(?:\s+(.*))?$", s, re.I | re.S)
    if not m:
        return None
    rest = (m.group(1) or "").strip()
    if not rest:
        return None
    return "/qrscam [input not logged]"


def mod_input_ok(rest):
    return False


def answer(rest):
    text = str(rest or "").strip().lower()
    if not text:
        return USAGE
    parts = text.split()
    if len(parts) != 1:
        return ICON + " Send one word: signs, protect, or happened.\n\n" + USAGE
    key = ALIASES.get(parts[0], parts[0])
    if key not in CASES:
        return ICON + " Send one word: signs, protect, or happened.\n\n" + USAGE
    titles = {
        "signs": "Signs a QR code may be a scam",
        "protect": "Before you use a QR code",
        "happened": "If a scan opened a wallet prompt",
    }
    lines = [ICON + " QR Code Scam Warning", "", titles[key], ""]
    for i, item in enumerate(CASES[key], 1):
        lines.append("%d. %s" % (i, item))
    lines += ["", NFA]
    return "\n".join(lines)


def _work(B, msg, rest, private):
    try:
        text = answer(rest)
    except Exception as e:  # noqa: BLE001
        B.log("qr_scam_error", error=type(e).__name__)
        text = ICON + " I couldn't do that check right now. Please try again.\n\n" + NFA
    GB.send(B, msg, text, private, "command:/qrscam")


def _pasted_secret(rest):
    s = str(rest or "").strip()
    if not s:
        return False
    try:
        import dm_secret_guard
        if dm_secret_guard._strict_secret(s):
            return True
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("qr_scam strict secret check failed: %s\n" % type(e).__name__)
    try:
        return bool(GB.is_secret(s))
    except Exception:  # noqa: BLE001
        return len(s.split()) >= 12


def run_secret_refusal(B, msg, private):
    GB.delete(B, msg, private, "qr_scam_secret_paste")
    B.log("qr_scam_secret_refused", private=private)
    GB.send(B, msg, "STOP. That looks like a seed phrase or private key. I deleted it if I could. "
            "Never share it with anyone, not even a bot. QR Code Scam Warning only needs one word: signs, protect, or happened.",
            private, "qr_scam_secret_warning")
    return True


def run(B, msg, rest, private):
    m = mode()
    if m not in ("admins", "public") or (m == "admins" and not B.is_privileged(msg)):
        return False
    if rest and _pasted_secret(rest):
        return run_secret_refusal(B, msg, private)
    uid = (msg.get("from") or {}).get("id")
    if COOL.hit("u:%s" % uid, float(cfg().get("user_cooldown_seconds", 10))) and not B.is_privileged(msg):
        if not COOL.hit("c:%s" % uid, float(cfg().get("user_cooldown_seconds", 10))):
            GB.send(B, msg, "One moment, please. Try again in a few seconds.", private, "qr_scam_cooldown")
        return True
    if not JOBS.try_start(_work, (B, msg, rest, private), sync=SYNC):
        GB.send(B, msg, ICON + " QR Code Scam Warning is busy right now. Please try again in a minute.", private,
                "qr_scam_busy")
    return True
