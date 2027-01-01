#!/usr/bin/env python3
"""/approvalhelp Approval Basics for the Costco Cat group (Dec 30 2026).

Beginner safety explainer for token approvals.
/approvalhelp
/approvalhelp unlimited | revoke | nft
Explains what an approval is, what an unlimited approval can do, how revoking works,
and why an NFT approval for all items is risky.
Fully offline: no network calls, stores no member data, and does not check a wallet.
Moderation: this tool never exempts anything from moderation (mod_input_ok is always False).
Config: config.json -> "approval_help": {"mode": "off|admins|public", "user_cooldown_seconds": 10}.
"""
import json
import math
import os
import re
import sys

import guided_base as GB

HERE = os.path.dirname(os.path.abspath(__file__))
KEY = "approvalhelp"
CFG_PATH = os.path.join(HERE, "config.json")
DEFAULTS = {"mode": "off", "user_cooldown_seconds": 10}
LIMITS = {"user_cooldown_seconds": (0.0, 3600.0)}
MOD_EXEMPT = False
RUN_ON_OPEN = False
COMMANDS = ("approvalhelp",)
MENU_BUTTON = {"text": "\U0001F511 Approval Basics", "callback_data": "approvalhelp:open"}
ICON = "\U0001F511"
NFA = "NFA \u00B7 DYOR \U0001F431\U0001F6E1\uFE0F"
JOBS = GB.Jobs(max_running=2, max_waiting=6)
COOL = GB.Cooldown()
SYNC = False

USAGE = (
    ICON + " Approval Basics\n\n"
    "An approval lets a program move a token or NFT from your wallet.\n"
    "Pick a topic:\n"
    "/approvalhelp unlimited - what an unlimited approval can do\n"
    "/approvalhelp revoke - how to remove an approval you no longer need\n"
    "/approvalhelp nft - approvals that cover every NFT in a collection\n\n"
    "Never paste a seed phrase or private key.\n"
    "On Solana, most drains come from signing a bad transaction, not from an old approval. Read what you sign.\n"
    "This does not check a wallet.\n\n" + NFA
)

CASES = {
    "unlimited": [
        "An unlimited approval lets the approved contract move all of that token, now or later.",
        "If that contract is abused, the tokens can be taken without another approval from you.",
        "Approve only the amount you need when the site lets you choose.",
        "Do not approve a token from a link in a DM or from a surprise airdrop.",
    ],
    "revoke": [
        "Revoking removes permission you already gave. It does not undo tokens that were already taken.",
        "Use the wallet or a revoke page you opened yourself from a saved official link.",
        "Each revoke is its own transaction and costs a network fee.",
        "A site that asks for your seed phrase to revoke an approval is a scam.",
    ],
    "nft": [
        "Some NFT approvals allow a contract to move every NFT in that collection, not just one.",
        "That permission can be abused later if the approved contract is malicious.",
        "Only approve an NFT contract on a site you opened yourself, and revoke approvals you no longer use.",
        "Never type your seed phrase to approve, list, or claim an NFT.",
    ],
}

ALIASES = {
    "all": "unlimited",
    "infinite": "unlimited",
    "remove": "revoke",
    "cancel": "revoke",
    "nfts": "nft",
    "collection": "nft",
}


def cfg():
    c = dict(DEFAULTS)
    try:
        with open(CFG_PATH, encoding="utf-8") as f:
            top = json.load(f)
        section = top.get("approval_help") if isinstance(top, dict) else None
        if isinstance(section, dict):
            c.update(section)
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("approval_help config read failed: %s\n" % type(e).__name__)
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
    m = re.match(r"^\s*/approvalhelp(?:@\w+)?(?:\s+(.*))?$", s, re.I | re.S)
    if not m:
        return None
    rest = (m.group(1) or "").strip()
    if not rest:
        return None
    return "/approvalhelp [input not logged]"


def mod_input_ok(rest):
    return False


def answer(rest):
    text = str(rest or "").strip().lower()
    if not text:
        return USAGE
    parts = text.split()
    if len(parts) != 1:
        return ICON + " Send one word: unlimited, revoke, or nft.\n\n" + USAGE
    key = ALIASES.get(parts[0], parts[0])
    if key not in CASES:
        return ICON + " Send one word: unlimited, revoke, or nft.\n\n" + USAGE
    titles = {"unlimited": "Unlimited approval", "revoke": "Revoking an approval", "nft": "NFT collection approval"}
    lines = [ICON + " Approval Basics", "", titles[key], ""]
    for i, item in enumerate(CASES[key], 1):
        lines.append("%d. %s" % (i, item))
    lines += ["", "This does not check a wallet.", "", NFA]
    return "\n".join(lines)


def _work(B, msg, rest, private):
    try:
        text = answer(rest)
    except Exception as e:  # noqa: BLE001
        B.log("approval_help_error", error=type(e).__name__)
        text = ICON + " I couldn't do that check right now. Please try again.\n\n" + NFA
    GB.send(B, msg, text, private, "command:/approvalhelp")


def _pasted_secret(rest):
    s = str(rest or "").strip()
    if not s:
        return False
    try:
        import dm_secret_guard
        if dm_secret_guard._strict_secret(s):
            return True
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("approval_help strict secret check failed: %s\n" % type(e).__name__)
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
    GB.delete(B, msg, private, "approval_help_secret_paste")
    B.log("approval_help_secret_refused", private=private)
    GB.send(B, msg, "STOP. That looks like a seed phrase or private key. I deleted it if I could. "
            "Never share it with anyone, not even a bot. Approval Basics only needs one word: unlimited, revoke, or nft.",
            private, "approval_help_secret_warning")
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
            GB.send(B, msg, "One moment, please. Try again in a few seconds.", private, "approval_help_cooldown")
        return True
    if not JOBS.try_start(_work, (B, msg, rest, private), sync=SYNC):
        GB.send(B, msg, ICON + " Approval Basics is busy right now. Please try again in a minute.", private,
                "approval_help_busy")
    return True
