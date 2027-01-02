#!/usr/bin/env python3
"""/lostdeposit Lost Deposit Help for the Costco Cat group (Dec 30 2026).

Beginner help after a deposit or transfer seems missing.
/lostdeposit
/lostdeposit network | memo | pending
Gives plain next steps for a wrong network, a missing memo or destination tag,
or a deposit that has not shown up yet, and warns about recovery scams.
Fully offline: no network calls, stores no member data, and does not look up a transaction.
Moderation: this tool never exempts anything from moderation (mod_input_ok is always False).
Config: config.json -> "lost_deposit": {"mode": "off|admins|public", "user_cooldown_seconds": 10}.
"""
import json
import math
import os
import re
import sys

import guided_base as GB

HERE = os.path.dirname(os.path.abspath(__file__))
KEY = "lostdeposit"
CFG_PATH = os.path.join(HERE, "config.json")
DEFAULTS = {"mode": "off", "user_cooldown_seconds": 10}
LIMITS = {"user_cooldown_seconds": (0.0, 3600.0)}
MOD_EXEMPT = False
RUN_ON_OPEN = False
COMMANDS = ("lostdeposit",)
MENU_BUTTON = {"text": "\U0001F4E5 Lost Deposit Help", "callback_data": "lostdeposit:open"}
ICON = "\U0001F4E5"
NFA = "NFA \u00B7 DYOR \U0001F431\U0001F6E1\uFE0F"
JOBS = GB.Jobs(max_running=2, max_waiting=6)
COOL = GB.Cooldown()
SYNC = False

USAGE = (
    ICON + " Lost Deposit Help\n\n"
    "If a deposit or transfer seems missing, say what happened.\n"
    "/lostdeposit network - sent on the wrong network\n"
    "/lostdeposit memo - forgot the memo or destination tag\n"
    "/lostdeposit pending - sent, but it has not shown up yet\n\n"
    "Never paste a seed phrase or private key.\n"
    "This does not look up a transaction.\n\n" + NFA
)

CASES = {
    "network": [
        "Do not send more crypto to try to fix it.",
        "Look up the transaction ID on a block explorer for the network you actually used.",
        "If you sent it to your own wallet on another network, add that network in your wallet. The funds are often already there. This only works if both networks use the same address format, like Ethereum and Base. It does not work between Solana and Ethereum.",
        "If you sent it to an exchange on a network that exchange does not support, open a ticket only through the exchange's official app or website, and include the transaction ID.",
    ],
    "memo": [
        "Do not send more crypto to try to fix it.",
        "A missing memo or destination tag can leave a deposit at the exchange without crediting your account.",
        "Open a ticket only through the exchange's official app or website. Include the transaction ID and say the memo or destination tag was missing.",
        "Keep the transaction ID. Do not share your seed phrase with anyone who offers to recover it.",
    ],
    "pending": [
        "Look up the transaction ID on a block explorer for the network you used.",
        "If the explorer shows it confirmed, check that you used the deposit address and network from the deposit page.",
        "If it is still pending, wait. Do not send a second payment to speed it up.",
        "If it is confirmed and still missing from the exchange, open a ticket only through the exchange's official app or website.",
    ],
}

ALIASES = {
    "wrong": "network",
    "wrongnetwork": "network",
    "chain": "network",
    "tag": "memo",
    "destination": "memo",
    "comment": "memo",
    "missing": "pending",
    "stuck": "pending",
    "late": "pending",
}

WARN = "Anyone who contacts you offering to recover or sync the funds for a fee, or asks for your seed phrase, is a scammer. Real exchange support never DMs you first."


def cfg():
    c = dict(DEFAULTS)
    try:
        with open(CFG_PATH, encoding="utf-8") as f:
            top = json.load(f)
        section = top.get("lost_deposit") if isinstance(top, dict) else None
        if isinstance(section, dict):
            c.update(section)
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("lost_deposit config read failed: %s\n" % type(e).__name__)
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
    m = re.match(r"^\s*/lostdeposit(?:@\w+)?(?:\s+(.*))?$", s, re.I | re.S)
    if not m:
        return None
    rest = (m.group(1) or "").strip()
    if not rest:
        return None
    return "/lostdeposit [input not logged]"


def mod_input_ok(rest):
    return False


def answer(rest):
    text = str(rest or "").strip().lower()
    if not text:
        return USAGE
    parts = text.split()
    if len(parts) != 1:
        return ICON + " Send one word: network, memo, or pending.\n\n" + USAGE
    key = ALIASES.get(parts[0], parts[0])
    if key not in CASES:
        return ICON + " Send one word: network, memo, or pending.\n\n" + USAGE
    titles = {"network": "Wrong network", "memo": "Missing memo or destination tag", "pending": "Not shown up yet"}
    lines = [ICON + " Lost Deposit Help", "", titles[key], ""]
    for i, item in enumerate(CASES[key], 1):
        lines.append("%d. %s" % (i, item))
    lines += ["", WARN, "This does not look up a transaction.", "", NFA]
    return "\n".join(lines)


def _work(B, msg, rest, private):
    try:
        text = answer(rest)
    except Exception as e:  # noqa: BLE001
        B.log("lost_deposit_error", error=type(e).__name__)
        text = ICON + " I couldn't do that check right now. Please try again.\n\n" + NFA
    GB.send(B, msg, text, private, "command:/lostdeposit")


def _pasted_secret(rest):
    s = str(rest or "").strip()
    if not s:
        return False
    try:
        import dm_secret_guard
        if dm_secret_guard._strict_secret(s):
            return True
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("lost_deposit strict secret check failed: %s\n" % type(e).__name__)
    # Fix check M1: guided_base has no is_secret, and the old fallback treated any 12+ word text as a seed.
    # Use the BIP39 wordlist ratio check instead (never a plain word count).
    import bip39_ratio
    if bip39_ratio.bip39_ratio_secret(s):
        return True
    # key-shaped blobs, even if the strict checker itself could not be imported
    if re.search(r"(?<![0-9a-fA-Fx])(?:0x)?[0-9a-fA-F]{64}(?![0-9a-fA-F])", s):
        return True
    return bool(re.search(r"[1-9A-HJ-NP-Za-km-z]{64,90}", s))


def run_hash_notice(B, msg, private, kind):
    """Fix check v3 L4: a transaction hash / Sui address / Solana signature is not reported as a private key."""
    if kind == "ambiguous":
        # 0x + 64 hex can also be a private key export, so it is still deleted, but the wording explains why.
        GB.delete(B, msg, private, "lost_deposit_keyshaped_paste")
        B.log("lost_deposit_keyshaped_notice", private=private)
        text = ("That looks like a transaction hash or a Sui/Aptos address. Those are public, but they have the same "
                "shape as some private keys (0x plus 64 letters and numbers), so I deleted the message to be safe. "
                "If it really was a private key, never share it with anyone. " + 'Lost Deposit Help only needs one word: network, memo, or pending.')
    else:
        B.log("lost_deposit_public_tx_notice", private=private)
        text = ("That looks like a Solana transaction signature or a transaction link. Those are public, not a "
                "private key, so nothing was deleted. This tool does not look up transactions. " + 'Lost Deposit Help only needs one word: network, memo, or pending.')
    GB.send(B, msg, text, private, "lost_deposit_hash_notice")
    return True


def run_secret_refusal(B, msg, private):
    GB.delete(B, msg, private, "lost_deposit_secret_paste")
    B.log("lost_deposit_secret_refused", private=private)
    GB.send(B, msg, "STOP. That looks like a seed phrase or private key. I deleted it if I could. "
            "Never share it with anyone, not even a bot. Lost Deposit Help only needs one word: network, memo, or pending.",
            private, "lost_deposit_secret_warning")
    return True


def run(B, msg, rest, private):
    m = mode()
    if m not in ("admins", "public") or (m == "admins" and not B.is_privileged(msg)):
        return False
    if rest and _pasted_secret(rest):
        try:
            import dm_secret_guard
            kind = dm_secret_guard.deposit_paste_kind(rest)
        except Exception:  # noqa: BLE001 - fail closed: treat as a secret
            kind = "secret"
        if kind in ("ambiguous", "public_tx"):
            return run_hash_notice(B, msg, private, kind)
        return run_secret_refusal(B, msg, private)
    uid = (msg.get("from") or {}).get("id")
    if COOL.hit("u:%s" % uid, float(cfg().get("user_cooldown_seconds", 10))) and not B.is_privileged(msg):
        if not COOL.hit("c:%s" % uid, float(cfg().get("user_cooldown_seconds", 10))):
            GB.send(B, msg, "One moment, please. Try again in a few seconds.", private, "lost_deposit_cooldown")
        return True
    if not JOBS.try_start(_work, (B, msg, rest, private), sync=SYNC):
        GB.send(B, msg, ICON + " Lost Deposit Help is busy right now. Please try again in a minute.", private,
                "lost_deposit_busy")
    return True
