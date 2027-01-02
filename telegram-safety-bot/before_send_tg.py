#!/usr/bin/env python3
"""/beforesend Before You Send Check for the Costco Cat group (Dec 30 2026).

Beginner safety checklist before sending crypto, connecting a wallet, claiming an airdrop,
or answering someone who says they are support.
/beforesend
/beforesend send
/beforesend connect
/beforesend airdrop
/beforesend support
Fully offline: no network calls, stores no member data.
Moderation: this tool never exempts anything from moderation (mod_input_ok is always False).
Config: config.json -> "before_send": {"mode": "off|admins|public", "user_cooldown_seconds": 10}.
"""
import json
import math
import os
import re
import sys

import guided_base as GB

HERE = os.path.dirname(os.path.abspath(__file__))
KEY = "beforesend"
CFG_PATH = os.path.join(HERE, "config.json")
DEFAULTS = {"mode": "off", "user_cooldown_seconds": 10}
LIMITS = {"user_cooldown_seconds": (0.0, 3600.0)}
MOD_EXEMPT = False
RUN_ON_OPEN = False
COMMANDS = ("beforesend",)
MENU_BUTTON = {"text": "\u2705 Before You Send Check", "callback_data": "beforesend:open"}
ICON = "\u2705"
NFA = "NFA \u00B7 DYOR \U0001F431\U0001F6E1\uFE0F"
JOBS = GB.Jobs(max_running=2, max_waiting=6)
COOL = GB.Cooldown()
SYNC = False

CHECKS = {
    "send": [
        "Check the full address, not just the first and last few characters. Lookalike addresses can match the ends.",
        "Send a small test amount first if the address is new to you.",
        "Check the network. A Solana address and an Ethereum address are not interchangeable.",
        "Do not send crypto because someone promised to send more back.",
        "A transfer usually cannot be reversed after it is confirmed.",
    ],
    "connect": [
        "Only connect a wallet on a site you opened yourself, not from a DM or a surprise link.",
        "Read what you are signing. A signature can approve a transfer, not just a login.",
        "Never type your seed phrase or private key to connect a wallet.",
        "If the page asks you to validate, sync or verify the wallet, stop.",
    ],
    "airdrop": [
        "A real airdrop does not need your seed phrase or private key.",
        "Do not pay a fee to claim a surprise reward.",
        "Do not connect your wallet from a link someone sent you.",
        "Check the official project account yourself before you trust a claim page.",
    ],
    "support": [
        "Real support does not DM you first and ask you to connect a wallet.",
        "Real support never asks for your seed phrase or private key.",
        "Do not install remote-access software or share your screen for support.",
        "If someone says your wallet is locked and you must act now, slow down and check through the official site.",
    ],
}

ALIASES = {
    "send": "send", "transfer": "send", "sending": "send",
    "connect": "connect", "sign": "connect", "wallet": "connect",
    "airdrop": "airdrop", "claim": "airdrop", "giveaway": "airdrop",
    "support": "support", "admin": "support", "help": "support",
}

USAGE = (
    ICON + " Before You Send Check\n\n"
    "Pick what you are about to do:\n"
    "/beforesend send - before sending crypto\n"
    "/beforesend connect - before connecting a wallet or signing\n"
    "/beforesend airdrop - before claiming an airdrop or giveaway\n"
    "/beforesend support - if someone says they are support\n\n"
    "This is a checklist, not advice.\n\n" + NFA
)


def cfg():
    c = dict(DEFAULTS)
    try:
        with open(CFG_PATH, encoding="utf-8") as f:
            top = json.load(f)
        section = top.get("before_send") if isinstance(top, dict) else None
        if isinstance(section, dict):
            c.update(section)
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("before_send config read failed: %s\n" % type(e).__name__)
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
    return None


def mod_input_ok(rest):
    return False


def answer(rest):
    text = " ".join(str(rest or "").strip().lower().split())
    if not text:
        return USAGE
    key = ALIASES.get(text)
    if key is None and text:
        # Review batch 1 LOW: free text like "before i send" -> use the first known word in it.
        for w in re.findall(r"[a-z]+", text):
            if w in ALIASES:
                key = ALIASES[w]
                break
    if key is None:
        return ICON + " Please use one of these: send, connect, airdrop, or support.\n\n" + USAGE
    titles = {
        "send": "Before sending crypto",
        "connect": "Before connecting a wallet or signing",
        "airdrop": "Before claiming an airdrop or giveaway",
        "support": "If someone says they are support",
    }
    lines = [ICON + " Before You Send Check", "", titles[key], ""]
    for i, item in enumerate(CHECKS[key], 1):
        lines.append("%d. %s" % (i, item))
    lines += ["", "This is a checklist, not advice.", "", NFA]
    return "\n".join(lines)


def _work(B, msg, rest, private):
    try:
        text = answer(rest)
    except Exception as e:  # noqa: BLE001
        B.log("before_send_error", error=type(e).__name__)
        text = ICON + " I couldn't show that checklist right now. Please try again.\n\n" + NFA
    GB.send(B, msg, text, private, "command:/beforesend")


def _pasted_secret(rest):
    s = str(rest or "").strip()
    if not s:
        return False
    try:
        import dm_secret_guard
        if dm_secret_guard._strict_secret(s):
            return True
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("before_send strict secret check failed: %s\n" % type(e).__name__)
    # Review batch 1: guided_base has no is_secret; the old fallback treated any 12+ word text as a seed.
    # Use the shared last-resort key/seed-shape check instead (never a plain word count).
    try:
        import dm_secret_guard
        return bool(dm_secret_guard._last_resort(s))
    except Exception:  # noqa: BLE001
        return bool(re.search(r"[1-9A-HJ-NP-Za-km-z]{64,90}", s))


def run_secret_refusal(B, msg, private):
    GB.delete(B, msg, private, "before_send_secret_paste")
    B.log("before_send_secret_refused", private=private)
    GB.send(B, msg, "STOP. That looks like a seed phrase or private key. I deleted it if I could. "
            "Never share it with anyone, not even a bot. Before You Send Check only needs a word such as send, connect, airdrop or support.",
            private, "before_send_secret_warning")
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
            GB.send(B, msg, "One moment, please. Try again in a few seconds.", private, "before_send_cooldown")
        return True
    if not JOBS.try_start(_work, (B, msg, rest, private), sync=SYNC):
        GB.send(B, msg, ICON + " Before You Send Check is busy right now. Please try again in a minute.", private,
                "before_send_busy")
    return True
