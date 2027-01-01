#!/usr/bin/env python3
"""/simswap SIM Swap Warning for the Costco Cat group (Dec 30 2026).

Beginner safety help about phone-number takeover.
/simswap
/simswap signs | protect | happened
Explains signs of a SIM swap, how to reduce the risk, and what to do if the phone suddenly loses service.
Fully offline: no network calls, stores no member data.
Moderation: this tool never exempts anything from moderation (mod_input_ok is always False).
Config: config.json -> "sim_swap": {"mode": "off|admins|public", "user_cooldown_seconds": 10}.
"""
import json
import math
import os
import re
import sys
import unicodedata

import guided_base as GB

HERE = os.path.dirname(os.path.abspath(__file__))
KEY = "simswap"
CFG_PATH = os.path.join(HERE, "config.json")
DEFAULTS = {"mode": "off", "user_cooldown_seconds": 10}
LIMITS = {"user_cooldown_seconds": (0.0, 3600.0)}
MOD_EXEMPT = False
RUN_ON_OPEN = False
COMMANDS = ("simswap",)
MENU_BUTTON = {"text": "\U0001F4F5 SIM Swap Warning", "callback_data": "simswap:open"}
ICON = "\U0001F4F5"
NFA = "NFA \u00B7 DYOR \U0001F431\U0001F6E1\uFE0F"
JOBS = GB.Jobs(max_running=2, max_waiting=6)
COOL = GB.Cooldown()
SYNC = False

USAGE = (
    ICON + " SIM Swap Warning\n\n"
    "A SIM swap is when someone moves your phone number to their SIM, so they can receive your texts and codes.\n"
    "Pick a topic:\n"
    "/simswap signs - signs your number may have been taken\n"
    "/simswap protect - ways to reduce the risk\n"
    "/simswap happened - what to do if your phone suddenly loses service\n\n"
    "Never paste a seed phrase or private key.\n\n" + NFA
)

CASES = {
    "signs": [
        "Your phone suddenly has no service, and restarting it does not bring service back.",
        "You stop receiving texts or calls that other people say they sent.",
        "You get alerts about a SIM change, a new login, or a password reset you did not request.",
        "Losing service can also be a normal outage. Check with your carrier through its official app, website, or store.",
    ],
    "protect": [
        "Do not use text-message codes as the only lock on an exchange or email account when a stronger option is available.",
        "Use an authenticator app or a security key for important accounts when the service offers it.",
        "Ask your carrier about a port-out PIN or extra protection on SIM changes.",
        "Never give a login code to someone who contacts you, even if they say they are support.",
    ],
    "happened": [
        "Contact your carrier right away through its official app, website, or a store. Do not use a number from a surprise text.",
        "From a different device, change passwords on your email and exchange accounts, starting with email.",
        "Check those accounts for withdrawals, password changes, or new devices you do not recognize.",
        "Do not move crypto because someone who contacted you says they can recover the account.",
        "Anyone who asks for your seed phrase to fix this is a scammer.",
    ],
}

ALIASES = {
    "sign": "signs",
    "symptom": "signs",
    "symptoms": "signs",
    "prevention": "protect",
    "safe": "protect",
    "lost": "happened",
    "stolen": "happened",
    "now": "happened",
}


def cfg():
    c = dict(DEFAULTS)
    try:
        with open(CFG_PATH, encoding="utf-8") as f:
            top = json.load(f)
        section = top.get("sim_swap") if isinstance(top, dict) else None
        if isinstance(section, dict):
            c.update(section)
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("sim_swap config read failed: %s\n" % type(e).__name__)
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
    m = re.match(r"^\s*/simswap(?:@\w+)?(?:\s+(.*))?$", s, re.I | re.S)
    if not m:
        return None
    rest = (m.group(1) or "").strip()
    if not rest:
        return None
    return "/simswap [input not logged]"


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
    titles = {"signs": "Signs of a SIM swap", "protect": "Reducing the risk", "happened": "If your phone suddenly loses service"}
    lines = [ICON + " SIM Swap Warning", "", titles[key], ""]
    for i, item in enumerate(CASES[key], 1):
        lines.append("%d. %s" % (i, item))
    lines += ["", NFA]
    return "\n".join(lines)


def _work(B, msg, rest, private):
    try:
        text = answer(rest)
    except Exception as e:  # noqa: BLE001
        B.log("sim_swap_error", error=type(e).__name__)
        text = ICON + " I couldn't show that right now. Please try again.\n\n" + NFA
    GB.send(B, msg, text, private, "command:/simswap")


def _pasted_secret(rest):
    s = str(rest or "").strip()
    if not s:
        return False
    try:
        import dm_secret_guard
        if dm_secret_guard._strict_secret(s):
            return True
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("sim_swap strict secret check failed: %s\n" % type(e).__name__)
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
    GB.delete(B, msg, private, "sim_swap_secret_paste")
    B.log("sim_swap_secret_refused", private=private)
    GB.send(B, msg, "STOP. That looks like a seed phrase or private key. I deleted it if I could. "
            "Never share it with anyone, not even a bot. SIM Swap Warning only needs one word: signs, protect, or happened.",
            private, "sim_swap_secret_warning")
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
            GB.send(B, msg, "One moment, please. Try again in a few seconds.", private, "sim_swap_cooldown")
        return True
    if not JOBS.try_start(_work, (B, msg, rest, private), sync=SYNC):
        GB.send(B, msg, ICON + " SIM Swap Warning is busy right now. Please try again in a minute.", private,
                "sim_swap_busy")
    return True
