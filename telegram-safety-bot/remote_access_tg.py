#!/usr/bin/env python3
"""/remoteaccess Remote Access Warning for the Costco Cat group (Dec 30 2026).

Beginner safety help when someone asks to control a screen or install remote-access software.
/remoteaccess
/remoteaccess support | screen | installed
Explains why remote access is dangerous for a wallet, and what to do if it was already installed.
Fully offline: no network calls, stores no member data.
Moderation: this tool never exempts anything from moderation (mod_input_ok is always False).
Config: config.json -> "remote_access": {"mode": "off|admins|public", "user_cooldown_seconds": 10}.
"""
import json
import math
import os
import re
import sys

import guided_base as GB

HERE = os.path.dirname(os.path.abspath(__file__))
KEY = "remoteaccess"
CFG_PATH = os.path.join(HERE, "config.json")
DEFAULTS = {"mode": "off", "user_cooldown_seconds": 10}
LIMITS = {"user_cooldown_seconds": (0.0, 3600.0)}
MOD_EXEMPT = False
RUN_ON_OPEN = False
COMMANDS = ("remoteaccess",)
MENU_BUTTON = {"text": "\U0001F5A5\uFE0F Remote Access Warning", "callback_data": "remoteaccess:open"}
ICON = "\U0001F5A5\uFE0F"
NFA = "NFA \u00B7 DYOR \U0001F431\U0001F6E1\uFE0F"
JOBS = GB.Jobs(max_running=2, max_waiting=6)
COOL = GB.Cooldown()
SYNC = False

USAGE = (
    ICON + " Remote Access Warning\n\n"
    "If someone asks to see or control your screen, or to install remote-access software, pick a topic:\n"
    "/remoteaccess support - someone offering help wants remote access\n"
    "/remoteaccess screen - someone asks you to share your screen\n"
    "/remoteaccess installed - remote-access software is already installed\n\n"
    "Never paste a seed phrase or private key.\n\n" + NFA
)

CASES = {
    "support": [
        "Real support does not need to control your computer or phone.",
        "Do not install remote-access software because someone in a DM or call asked you to.",
        "Do not open your wallet while someone else can see or control your screen.",
        "End the call. Contact the company only through its official app or website.",
    ],
    "screen": [
        "A shared screen can show your wallet, balances, seed phrase, or passwords.",
        "Do not share your screen with someone who contacted you first.",
        "Close wallet apps before any screen share you did not start for your own reason.",
        "If a seed phrase was visible, treat the wallet as exposed and move funds to a new wallet from a clean device.",
    ],
    "installed": [
        "Disconnect the device from the internet if you can do that safely.",
        "Do not open your wallet on that device.",
        "Remove the remote-access software, or use a different clean device.",
        "If you opened a wallet or typed a seed phrase while they had access, move funds to a new wallet created on a clean device.",
        "From a clean device, change your exchange and email passwords and turn on 2FA.",
        "Anyone who offers to fix this for a fee, or asks for your seed phrase, is a scammer.",
    ],
}

ALIASES = {
    "help": "support",
    "call": "support",
    "share": "screen",
    "screenshare": "screen",
    "done": "installed",
    "already": "installed",
}


def cfg():
    c = dict(DEFAULTS)
    try:
        with open(CFG_PATH, encoding="utf-8") as f:
            top = json.load(f)
        section = top.get("remote_access") if isinstance(top, dict) else None
        if isinstance(section, dict):
            c.update(section)
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("remote_access config read failed: %s\n" % type(e).__name__)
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
    m = re.match(r"^\s*/remoteaccess(?:@\w+)?(?:\s+(.*))?$", s, re.I | re.S)
    if not m:
        return None
    rest = (m.group(1) or "").strip()
    if not rest:
        return None
    return "/remoteaccess [input not logged]"


def mod_input_ok(rest):
    return False


def answer(rest):
    text = str(rest or "").strip().lower()
    if not text:
        return USAGE
    parts = text.split()
    if len(parts) != 1:
        return ICON + " Send one word: support, screen, or installed.\n\n" + USAGE
    key = ALIASES.get(parts[0], parts[0])
    if key not in CASES:
        return ICON + " Send one word: support, screen, or installed.\n\n" + USAGE
    titles = {"support": "Support asking for remote access", "screen": "Screen sharing", "installed": "Remote access already installed"}
    lines = [ICON + " Remote Access Warning", "", titles[key], ""]
    for i, item in enumerate(CASES[key], 1):
        lines.append("%d. %s" % (i, item))
    lines += ["", NFA]
    return "\n".join(lines)


def _work(B, msg, rest, private):
    try:
        text = answer(rest)
    except Exception as e:  # noqa: BLE001
        B.log("remote_access_error", error=type(e).__name__)
        text = ICON + " I couldn't do that check right now. Please try again.\n\n" + NFA
    GB.send(B, msg, text, private, "command:/remoteaccess")


def _pasted_secret(rest):
    s = str(rest or "").strip()
    if not s:
        return False
    try:
        import dm_secret_guard
        if dm_secret_guard._strict_secret(s):
            return True
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("remote_access strict secret check failed: %s\n" % type(e).__name__)
    # Fix check M1: guided_base has no is_secret, and the old fallback treated any 12+ word text as a seed.
    # Use the BIP39 wordlist ratio check instead (never a plain word count).
    import bip39_ratio
    if bip39_ratio.bip39_ratio_secret(s):
        return True
    # key-shaped blobs, even if the strict checker itself could not be imported
    if re.search(r"(?<![0-9a-fA-Fx])(?:0x)?[0-9a-fA-F]{64}(?![0-9a-fA-F])", s):
        return True
    return bool(re.search(r"[1-9A-HJ-NP-Za-km-z]{64,90}", s))


def run_secret_refusal(B, msg, private):
    GB.delete(B, msg, private, "remote_access_secret_paste")
    B.log("remote_access_secret_refused", private=private)
    GB.send(B, msg, "STOP. That looks like a seed phrase or private key. I deleted it if I could. "
            "Never share it with anyone, not even a bot. Remote Access Warning only needs one word: support, screen, or installed.",
            private, "remote_access_secret_warning")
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
            GB.send(B, msg, "One moment, please. Try again in a few seconds.", private, "remote_access_cooldown")
        return True
    if not JOBS.try_start(_work, (B, msg, rest, private), sync=SYNC):
        GB.send(B, msg, ICON + " Remote Access Warning is busy right now. Please try again in a minute.", private,
                "remote_access_busy")
    return True
