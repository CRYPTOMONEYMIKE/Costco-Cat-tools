#!/usr/bin/env python3
"""/romancescam Romance Scam Warning for the Costco Cat group (Dec 30 2026).

Beginner safety help for investment pitches that start as a friendship or romance.
/romancescam
/romancescam signs | protect | happened
Explains romance and friendship investment scams, how to avoid sending crypto, and what to do if money was already sent.
"""
import json
import math
import os
import re
import sys
import unicodedata

import guided_base as GB

HERE = os.path.dirname(os.path.abspath(__file__))
KEY = "romancescam"
CFG_PATH = os.path.join(HERE, "config.json")
DEFAULTS = {"mode": "off", "user_cooldown_seconds": 10}
LIMITS = {"user_cooldown_seconds": (0.0, 3600.0)}
MOD_EXEMPT = False
RUN_ON_OPEN = False
COMMANDS = ("romancescam",)
MENU_BUTTON = {"text": "\U0001F494 Romance Scam Warning", "callback_data": "romancescam:open"}
ICON = "\U0001F494"
NFA = "NFA \u00B7 DYOR \U0001F431\U0001F6E1\uFE0F"
JOBS = GB.Jobs(max_running=2, max_waiting=6)
COOL = GB.Cooldown()
SYNC = False

USAGE = (
    ICON + " Romance Scam Warning\n\n"
    "Some scams start as a friendship or romance, then move to a crypto investment that the person cannot withdraw.\n"
    "Pick a topic:\n"
    "/romancescam signs - signs a new online relationship is leading to an investment scam\n"
    "/romancescam protect - how to avoid sending crypto\n"
    "/romancescam happened - what to do if you already sent money\n\n"
    "Never paste a seed phrase or private key.\n\n" + NFA
)

CASES = {
    "signs": [
        "Someone you met online becomes close quickly, then mentions a crypto investment or trading site.",
        "They say the site is showing profits, but you cannot withdraw unless you pay a tax, fee, or deposit.",
        "They ask you to keep the investment secret, or they move the chat to another app.",
        "They discourage you from checking the site or asking people you trust.",
    ],
    "protect": [
        "Do not send crypto, and do not connect a wallet, because an online friend or partner asked you to.",
        "A real profit does not require you to pay a fee before you can withdraw.",
        "Check the site yourself from a saved official source, not from a link they sent.",
        "Talk to someone you trust before sending money to a person you have not met.",
    ],
    "happened": [
        "Stop sending money. Paying another fee will not unlock a withdrawal.",
        "Save chats, wallet addresses, transaction IDs, and the site address.",
        "Report it to your local police or your national fraud reporting centre. In Canada, that is the Canadian Anti-Fraud Centre.",
        "Do not share your seed phrase with anyone who offers to recover the money.",
        "Anyone who contacts you later offering to recover the funds for a fee is a scammer.",
    ],
}

ALIASES = {
    "sign": "signs",
    "friend": "signs",
    "before": "protect",
    "sent": "happened",
    "lost": "happened",
}


def cfg():
    c = dict(DEFAULTS)
    try:
        with open(CFG_PATH, encoding="utf-8") as f:
            top = json.load(f)
        section = top.get("romance_scam") if isinstance(top, dict) else None
        if isinstance(section, dict):
            c.update(section)
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("romance_scam config read failed: %s\n" % type(e).__name__)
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
    m = re.match(r"^\s*/romancescam(?:@\w+)?(?:\s+(.*))?$", s, re.I | re.S)
    if not m:
        return None
    rest = (m.group(1) or "").strip()
    if not rest:
        return None
    return "/romancescam [input not logged]"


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
        "signs": "Signs of a romance or friendship investment scam",
        "protect": "How to avoid sending crypto",
        "happened": "If you already sent money",
    }
    lines = [ICON + " Romance Scam Warning", "", titles[key], ""]
    for i, item in enumerate(CASES[key], 1):
        lines.append("%d. %s" % (i, item))
    lines += ["", NFA]
    return "\n".join(lines)


def _work(B, msg, rest, private):
    try:
        text = answer(rest)
    except Exception as e:  # noqa: BLE001
        B.log("romance_scam_error", error=type(e).__name__)
        text = ICON + " I couldn't show that right now. Please try again.\n\n" + NFA
    GB.send(B, msg, text, private, "command:/romancescam")


def _pasted_secret(rest):
    s = str(rest or "").strip()
    if not s:
        return False
    try:
        import dm_secret_guard
        if dm_secret_guard._strict_secret(s):
            return True
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("romance_scam strict secret check failed: %s\n" % type(e).__name__)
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
    GB.delete(B, msg, private, "romance_scam_secret_paste")
    B.log("romance_scam_secret_refused", private=private)
    GB.send(B, msg, "STOP. That looks like a seed phrase or private key. I deleted it if I could. "
            "Never share it with anyone, not even a bot. Romance Scam Warning only needs one word: signs, protect, or happened.",
            private, "romance_scam_secret_warning")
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
            GB.send(B, msg, "One moment, please. Try again in a few seconds.", private, "romance_scam_cooldown")
        return True
    if not JOBS.try_start(_work, (B, msg, rest, private), sync=SYNC):
        GB.send(B, msg, ICON + " Romance Scam Warning is busy right now. Please try again in a minute.", private,
                "romance_scam_busy")
    return True
