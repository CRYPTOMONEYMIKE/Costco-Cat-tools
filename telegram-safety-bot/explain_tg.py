#!/usr/bin/env python3
"""/explain Beginner Word Check for the Costco Cat group (Dec 30 2026).

Beginner help. A member sends a crypto word and gets a short plain explanation.
/explain slippage
/explain lists the words it knows.
Fully offline: no network calls, stores no member data.
Moderation: this tool never exempts anything from moderation (mod_input_ok is always False).
Config: config.json -> "explain_word": {"mode": "off|admins|public", "user_cooldown_seconds": 10}.
"""
import json
import math
import os
import re
import sys

import guided_base as GB

HERE = os.path.dirname(os.path.abspath(__file__))
KEY = "explain"
CFG_PATH = os.path.join(HERE, "config.json")
DEFAULTS = {"mode": "off", "user_cooldown_seconds": 10}
LIMITS = {"user_cooldown_seconds": (0.0, 3600.0)}
MOD_EXEMPT = False
RUN_ON_OPEN = False
COMMANDS = ("explain",)
MENU_BUTTON = {"text": "\U0001F4D6 Beginner Word Check", "callback_data": "explain:open"}
ICON = "\U0001F4D6"
NFA = "NFA \u00B7 DYOR \U0001F431\U0001F6E1\uFE0F"
JOBS = GB.Jobs(max_running=2, max_waiting=6)
COOL = GB.Cooldown()
SYNC = False

TERMS = {
    "seed phrase": "A seed phrase is the list of words that can restore a wallet. Anyone who has it can take the money. Never type it into a website, DM or bot.",
    "private key": "A private key is a secret that controls a wallet. It is as sensitive as a seed phrase. Never share it.",
    "public address": "A public address is the address you can share to receive crypto. It is not the same as a seed phrase or private key.",
    "wallet": "A wallet holds the keys that control crypto. The coins stay on the blockchain. The wallet lets you see and move them.",
    "contract address": "A contract address, often called a CA, identifies a token. Scammers copy names and tickers, so check the contract address, not just the name.",
    "slippage": "Slippage is the difference between the price you expected and the price you actually got. A high slippage setting can let a trade fill at a much worse price.",
    "liquidity": "Liquidity is the money sitting in a trading pool. Low liquidity can make it hard to sell, and the price can move a lot on a small trade.",
    "market cap": "Market cap is the token price times the circulating supply. It is not the amount of cash in the pool, and it is not a promise of value.",
    "fdv": "FDV, or fully diluted value, is the price times the total supply, including tokens that are not circulating yet. It can look much larger than the market cap.",
    "rug pull": "A rug pull is when the people behind a token take the money or dump the supply, and buyers are left with a token they cannot sell for much.",
    "honeypot": "A honeypot is a token you can buy but cannot sell, or can sell only with a huge loss, because of rules in the token.",
    "mint authority": "Mint authority is the power to create more of a token. If it is still active, the supply can be increased.",
    "freeze authority": "Freeze authority is the power to freeze token accounts. If it is still active, someone may be able to stop holders from moving the token.",
    "airdrop": "An airdrop is free tokens sent or offered to wallets. Fake airdrops often ask you to connect a wallet or pay a fee. A real airdrop does not need your seed phrase.",
    "gas": "Gas is the network fee paid to process a transaction. On Solana this fee is usually small, but a transaction can still fail.",
    "slippage tolerance": "Slippage tolerance is the worst price change you allow on a swap. Setting it very high can make a bad fill more likely.",
    "approval": "An approval lets a program move a token from your wallet. An old or unlimited approval can be abused later. Only approve what you understand.",
    "drainer": "A drainer is a scam that gets you to sign something that moves assets out of your wallet. Do not connect a wallet or sign from an unexpected link.",
    "dyor": "DYOR means do your own research. It means check the facts yourself before acting.",
    "nfa": "NFA means not financial advice. It means the information is not a recommendation to buy or sell.",
}

ALIASES = {
    "seed": "seed phrase",
    "mnemonic": "seed phrase",
    "ca": "contract address",
    "contract": "contract address",
    "mc": "market cap",
    "marketcap": "market cap",
    "fully diluted": "fdv",
    "rug": "rug pull",
    "mint": "mint authority",
    "freeze": "freeze authority",
    "address": "public address",
}


def cfg():
    c = dict(DEFAULTS)
    try:
        with open(CFG_PATH, encoding="utf-8") as f:
            top = json.load(f)
        section = top.get("explain_word") if isinstance(top, dict) else None
        if isinstance(section, dict):
            c.update(section)
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("explain_word config read failed: %s\n" % type(e).__name__)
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


def _list():
    names = sorted(TERMS)
    return ", ".join(names)


USAGE = (
    ICON + " Beginner Word Check\n\n"
    "Send a crypto word after the command.\n"
    "Example: /explain slippage\n\n"
    "Words I can explain: " + _list() + "\n\n" + NFA
)


def answer(rest):
    text = " ".join(str(rest or "").strip().lower().split())
    text = text.strip(" ?!.")
    if not text or text in ("list", "words", "help"):
        return USAGE
    if len(text) > 40:
        return ICON + " Please send one short word or phrase.\n\n" + NFA
    key = ALIASES.get(text, text)
    if key not in TERMS:
        return (ICON + " I don't have a plain explanation for that word yet.\n\n"
                "Words I can explain: " + _list() + "\n\n" + NFA)
    return "\n".join([
        ICON + " Beginner Word Check",
        "",
        key[0].upper() + key[1:],
        TERMS[key],
        "",
        "This is a plain explanation, not advice.",
        "",
        NFA,
    ])


def _work(B, msg, rest, private):
    try:
        text = answer(rest)
    except Exception as e:  # noqa: BLE001
        B.log("explain_word_error", error=type(e).__name__)
        text = ICON + " I couldn't look that up right now. Please try again.\n\n" + NFA
    GB.send(B, msg, text, private, "command:/explain")


def _pasted_secret(rest):
    s = str(rest or "").strip()
    if not s:
        return False
    try:
        import dm_secret_guard
        if dm_secret_guard._strict_secret(s):
            return True
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("explain_word strict secret check failed: %s\n" % type(e).__name__)
    try:
        return bool(GB.is_secret(s))
    except Exception:  # noqa: BLE001
        return len(s.split()) >= 12


def run_secret_refusal(B, msg, private):
    GB.delete(B, msg, private, "explain_word_secret_paste")
    B.log("explain_word_secret_refused", private=private)
    GB.send(B, msg, "STOP. That looks like a seed phrase or private key. I deleted it if I could. "
            "Never share it with anyone, not even a bot. Beginner Word Check only needs a word, such as /explain slippage.",
            private, "explain_word_secret_warning")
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
            GB.send(B, msg, "One moment, please. Try again in a few seconds.", private, "explain_word_cooldown")
        return True
    if not JOBS.try_start(_work, (B, msg, rest, private), sync=SYNC):
        GB.send(B, msg, ICON + " Beginner Word Check is busy right now. Please try again in a minute.", private,
                "explain_word_busy")
    return True
