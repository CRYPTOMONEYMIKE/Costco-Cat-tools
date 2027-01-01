#!/usr/bin/env python3
"""/fakeapp Fake Wallet App Warning for the Costco Cat group (Dec 30 2026).

Beginner safety help before installing a wallet app or browser extension.
/fakeapp
/fakeapp signs | protect | happened
Explains fake wallet apps, how to install a wallet safely, and what to do if a seed phrase was typed into a fake app.
"""
import json
import math
import os
import re
import sys
import unicodedata

import guided_base as GB

HERE = os.path.dirname(os.path.abspath(__file__))
KEY = "fakeapp"
CFG_PATH = os.path.join(HERE, "config.json")
DEFAULTS = {"mode": "off", "user_cooldown_seconds": 10}
LIMITS = {"user_cooldown_seconds": (0.0, 3600.0)}
MOD_EXEMPT = False
RUN_ON_OPEN = False
COMMANDS = ("fakeapp",)
MENU_BUTTON = {"text": "\U0001F4F1 Fake Wallet App Warning", "callback_data": "fakeapp:open"}
ICON = "\U0001F4F1"
NFA = "NFA \u00B7 DYOR \U0001F431\U0001F6E1\uFE0F"
JOBS = GB.Jobs(max_running=2, max_waiting=6)
COOL = GB.Cooldown()
SYNC = False

USAGE = (
    ICON + " Fake Wallet App Warning\n\n"
    "A fake wallet app or browser extension can steal a seed phrase as soon as you type it.\n"
    "Pick a topic:\n"
    "/fakeapp signs - signs a wallet app may be fake\n"
    "/fakeapp protect - how to install a wallet safely\n"
    "/fakeapp happened - what to do if you typed a seed phrase into a fake app\n\n"
    "Never paste a seed phrase or private key.\n\n" + NFA
)

CASES = {
    "signs": [
        "The app or extension came from a link in a DM, an ad, or a search result, not from the wallet maker's own site.",
        "The name or icon looks like a well-known wallet, but the publisher is different.",
        "It asks for your seed phrase to 'sync', 'verify', or 'restore' a wallet you did not expect to restore.",
        "It asks you to pay a fee, or to connect and sign, before you can use it.",
    ],
    "protect": [
        "Install wallet apps only from the wallet maker's official site or the official app store listing linked from that site.",
        "Check the publisher name, not just the app name or icon.",
        "Do not install a wallet from a link someone sent you.",
        "A real wallet does not ask you to type your seed phrase into a website.",
    ],
    "happened": [
        "Treat that seed phrase as exposed. Do not keep using that wallet. Any other wallet using the same seed phrase is exposed too, so move its funds as well.",
        "On a clean device, create a new wallet with a new seed phrase and move remaining funds there right away.",
        "Remove the fake app or extension.",
        "Anyone who offers to recover the funds for a fee, or asks for your seed phrase, is a scammer.",
    ],
}

ALIASES = {
    "sign": "signs",
    "install": "protect",
    "before": "protect",
    "typed": "happened",
    "entered": "happened",
}


def cfg():
    c = dict(DEFAULTS)
    try:
        with open(CFG_PATH, encoding="utf-8") as f:
            top = json.load(f)
        section = top.get("fake_app") if isinstance(top, dict) else None
        if isinstance(section, dict):
            c.update(section)
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("fake_app config read failed: %s\n" % type(e).__name__)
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
    m = re.match(r"^\s*/fakeapp(?:@\w+)?(?:\s+(.*))?$", s, re.I | re.S)
    if not m:
        return None
    rest = (m.group(1) or "").strip()
    if not rest:
        return None
    return "/fakeapp [input not logged]"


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
        "signs": "Signs a wallet app may be fake",
        "protect": "How to install a wallet safely",
        "happened": "If you typed a seed phrase into a fake app",
    }
    lines = [ICON + " Fake Wallet App Warning", "", titles[key], ""]
    for i, item in enumerate(CASES[key], 1):
        lines.append("%d. %s" % (i, item))
    lines += ["", NFA]
    return "\n".join(lines)


def _work(B, msg, rest, private):
    try:
        text = answer(rest)
    except Exception as e:  # noqa: BLE001
        B.log("fake_app_error", error=type(e).__name__)
        text = ICON + " I couldn't show that right now. Please try again.\n\n" + NFA
    GB.send(B, msg, text, private, "command:/fakeapp")


def _pasted_secret(rest):
    s = str(rest or "").strip()
    if not s:
        return False
    try:
        import dm_secret_guard
        if dm_secret_guard._strict_secret(s):
            return True
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("fake_app strict secret check failed: %s\n" % type(e).__name__)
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
    GB.delete(B, msg, private, "fake_app_secret_paste")
    B.log("fake_app_secret_refused", private=private)
    GB.send(B, msg, "STOP. That looks like a seed phrase or private key. I deleted it if I could. "
            "Never share it with anyone, not even a bot. Fake Wallet App Warning only needs one word: signs, protect, or happened.",
            private, "fake_app_secret_warning")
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
            GB.send(B, msg, "One moment, please. Try again in a few seconds.", private, "fake_app_cooldown")
        return True
    if not JOBS.try_start(_work, (B, msg, rest, private), sync=SYNC):
        GB.send(B, msg, ICON + " Fake Wallet App Warning is busy right now. Please try again in a minute.", private,
                "fake_app_busy")
    return True
