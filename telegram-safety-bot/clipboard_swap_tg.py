#!/usr/bin/env python3
"""/clipboard Clipboard Swap Warning for the Costco Cat group (Dec 30 2026).

Beginner safety help when a copied wallet address may have been changed.
/clipboard
/clipboard signs | protect | happened
Explains clipboard-swap malware, how to avoid sending to a swapped address,
and what to do if crypto was already sent to the wrong address.
Fully offline: no network calls, stores no member data.
Moderation: this tool never exempts anything from moderation (mod_input_ok is always False).
Config: config.json -> "clipboard_swap": {"mode": "off|admins|public", "user_cooldown_seconds": 10}.
"""
import json
import math
import os
import re
import sys
import unicodedata

import guided_base as GB

HERE = os.path.dirname(os.path.abspath(__file__))
KEY = "clipboard"
CFG_PATH = os.path.join(HERE, "config.json")
DEFAULTS = {"mode": "off", "user_cooldown_seconds": 10}
LIMITS = {"user_cooldown_seconds": (0.0, 3600.0)}
MOD_EXEMPT = False
RUN_ON_OPEN = False
COMMANDS = ("clipboard",)
MENU_BUTTON = {"text": "\U0001F4CB Clipboard Swap Warning", "callback_data": "clipboard:open"}
ICON = "\U0001F4CB"
NFA = "NFA \u00B7 DYOR \U0001F431\U0001F6E1\uFE0F"
JOBS = GB.Jobs(max_running=2, max_waiting=6)
COOL = GB.Cooldown()
SYNC = False

USAGE = (
    ICON + " Clipboard Swap Warning\n\n"
    "Clipboard-swap malware can replace a copied wallet address with the scammer's address.\n"
    "Pick a topic:\n"
    "/clipboard signs - signs an address may have been swapped\n"
    "/clipboard protect - how to avoid sending to a swapped address\n"
    "/clipboard happened - what to do if you already sent to the wrong address\n\n"
    "Never paste a seed phrase or private key.\n\n" + NFA
)

CASES = {
    "signs": [
        "The address you paste is different from the address you copied.",
        "The start and end can look similar even when the middle is different.",
        "A paste that changes by itself, or a new app that asks to read the clipboard, is a warning sign.",
    ],
    "protect": [
        "Compare the whole pasted address with the address you meant to copy, not just the first and last few characters.",
        "Send a small test amount first when you can, and confirm it arrived at the right address before sending the rest.",
        "Do not install apps or browser extensions from a link someone sent you.",
        "Keep wallet software updated, and do not paste a seed phrase to fix a clipboard problem.",
    ],
    "happened": [
        "Do not send more crypto to try to fix it.",
        "Crypto sends usually cannot be reversed.",
        "If you sent it from an exchange, contact that exchange's support only through its official app or site.",
        "Save the transaction ID.",
        "Stop using that device for wallet actions until you have checked it for unwanted software.",
        "Anyone who offers to recover the funds for a fee, or asks for your seed phrase, is a scammer.",
    ],
}

ALIASES = {
    "sign": "signs",
    "check": "protect",
    "before": "protect",
    "sent": "happened",
    "lost": "happened",
}


def cfg():
    c = dict(DEFAULTS)
    try:
        with open(CFG_PATH, encoding="utf-8") as f:
            top = json.load(f)
        section = top.get("clipboard_swap") if isinstance(top, dict) else None
        if isinstance(section, dict):
            c.update(section)
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("clipboard_swap config read failed: %s\n" % type(e).__name__)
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
    m = re.match(r"^\s*/clipboard(?:@\w+)?(?:\s+(.*))?$", s, re.I | re.S)
    if not m:
        return None
    rest = (m.group(1) or "").strip()
    if not rest:
        return None
    return "/clipboard [input not logged]"


def mod_input_ok(rest):
    return False


def answer(rest):
    text = str(rest or "").strip().lower()
    if not text:
        return USAGE
    cleaned = "".join(" " if unicodedata.category(ch).startswith("P") else ch for ch in text)
    parts = cleaned.split()
    first = parts[0] if parts else ""
    key = ALIASES.get(first, first)
    if key not in CASES:
        return ICON + " Send one word: signs, protect, or happened.\n\n" + USAGE
    titles = {
        "signs": "Signs an address may have been swapped",
        "protect": "Before you send",
        "happened": "If you already sent",
    }
    lines = [ICON + " Clipboard Swap Warning", "", titles[key], ""]
    for i, item in enumerate(CASES[key], 1):
        lines.append("%d. %s" % (i, item))
    lines += ["", NFA]
    return "\n".join(lines)


def _work(B, msg, rest, private):
    try:
        text = answer(rest)
    except Exception as e:  # noqa: BLE001
        B.log("clipboard_swap_error", error=type(e).__name__)
        text = ICON + " I couldn't show that right now. Please try again.\n\n" + NFA
    GB.send(B, msg, text, private, "command:/clipboard")


def _pasted_secret(rest):
    s = str(rest or "").strip()
    if not s:
        return False
    try:
        import dm_secret_guard
        if dm_secret_guard._strict_secret(s):
            return True
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("clipboard_swap strict secret check failed: %s\n" % type(e).__name__)
    # Fix check v3 M1: the samedev fallback also treated long ordinary text as a secret, so it is skipped.
    # Fix check M1: never treat a plain 12+ word question as a seed; use the BIP39 wordlist ratio check.
    import bip39_ratio
    if bip39_ratio.bip39_ratio_secret(s):
        return True
    # key-shaped blobs, even if the strict checker itself could not be imported
    if re.search(r"(?<![0-9a-fA-Fx])(?:0x)?[0-9a-fA-F]{64}(?![0-9a-fA-F])", s):
        return True
    return bool(re.search(r"[1-9A-HJ-NP-Za-km-z]{64,90}", s))


def run_secret_refusal(B, msg, private):
    GB.delete(B, msg, private, "clipboard_swap_secret_paste")
    B.log("clipboard_swap_secret_refused", private=private)
    GB.send(B, msg, "STOP. That looks like a seed phrase or private key. I deleted it if I could. "
            "Never share it with anyone, not even a bot. Clipboard Swap Warning only needs one word: signs, protect, or happened.",
            private, "clipboard_swap_secret_warning")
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
            GB.send(B, msg, "One moment, please. Try again in a few seconds.", private, "clipboard_swap_cooldown")
        return True
    if not JOBS.try_start(_work, (B, msg, rest, private), sync=SYNC):
        GB.send(B, msg, ICON + " Clipboard Swap Warning is busy right now. Please try again in a minute.", private,
                "clipboard_swap_busy")
    return True
