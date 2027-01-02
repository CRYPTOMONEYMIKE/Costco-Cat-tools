#!/usr/bin/env python3
"""/buyamount Buy Amount Check for the Costco Cat group (Dec 30 2026).

Beginner helper. Shows about how many coins a dollar amount buys at a given price.
/buyamount <dollars> <price per coin>
Example: /buyamount 50 0.002
Fully offline: no network calls, stores no member data. It does not look up a live price.
Moderation: this tool never exempts anything from moderation (mod_input_ok is always False).
Config: config.json -> "buy_amount": {"mode": "off|admins|public", "user_cooldown_seconds": 10}.
"""
import json
from decimal import Decimal
import math
import os
import re
import sys

import guided_base as GB

HERE = os.path.dirname(os.path.abspath(__file__))
KEY = "buyamount"
CFG_PATH = os.path.join(HERE, "config.json")
DEFAULTS = {"mode": "off", "user_cooldown_seconds": 10}
LIMITS = {"user_cooldown_seconds": (0.0, 3600.0)}
MOD_EXEMPT = False
RUN_ON_OPEN = False
COMMANDS = ("buyamount",)
MENU_BUTTON = {"text": "\U0001F4B5 Buy Amount Check", "callback_data": "buyamount:open"}
ICON = "\U0001F4B5"
NFA = "NFA \u00B7 DYOR \U0001F431\U0001F6E1\uFE0F"
JOBS = GB.Jobs(max_running=2, max_waiting=6)
COOL = GB.Cooldown()
SYNC = False

USAGE = (
    ICON + " Buy Amount Check\n\n"
    "Send two numbers: the dollars you want to spend, and the price of one coin.\n"
    "Example: /buyamount 50 0.002\n\n"
    "Number format: use a dot for decimals, like 0.5. A comma can be a decimal comma (1,5 = 1.5) or thousands (1,234 = 1234).\n"
    "This uses only the numbers you send. It does not look up a live price.\n"
    "This is arithmetic, not advice.\n\n" + NFA
)

NUM = re.compile(r"^\$?([0-9]+(?:\.[0-9]+)?)$")


def cfg():
    c = dict(DEFAULTS)
    try:
        with open(CFG_PATH, encoding="utf-8") as f:
            top = json.load(f)
        section = top.get("buy_amount") if isinstance(top, dict) else None
        if isinstance(section, dict):
            c.update(section)
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("buy_amount config read failed: %s\n" % type(e).__name__)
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



COMMA_HELP = ("I couldn't read that number. Use a dot for decimals, like 0.5. A comma can be a decimal comma, "
              "like 1,5 for 1.5, or thousands, like 1,234. A comma followed by exactly 3 digits is read as thousands, "
              "so 1,234 means 1234; write 1.234 with a dot if you mean one point two three four.")


def _normalize_number(tok, allow_dollar=True):
    s = str(tok or "").strip()
    if s.startswith("$"):
        if not allow_dollar:
            return "DOLLAR"
        s = s[1:]
    if not s or s.count(".") > 1:
        return None
    if "," in s:
        if "." in s:
            whole, frac = s.split(".", 1)
            if not re.fullmatch(r"[0-9]{1,3}(?:,[0-9]{3})+", whole) or not frac.isdigit():
                return None
            s = whole.replace(",", "") + "." + frac
        elif re.fullmatch(r"[1-9][0-9]{0,2}(?:,[0-9]{3})+", s):
            s = s.replace(",", "")
        elif re.fullmatch(r"[0-9]+,[0-9]+", s) and not re.fullmatch(r"[1-9][0-9]{0,2},[0-9]{3}", s):
            s = s.replace(",", ".", 1)
        else:
            return None
    if not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", s):
        return None
    return s


def _parse_num(tok, allow_dollar=True):
    s = _normalize_number(tok, allow_dollar)
    if s is None or s == "DOLLAR":
        return None
    try:
        v = Decimal(s)
    except Exception:
        return None
    return v if v.is_finite() else None


def _sig8(d):
    """8 significant digits, scientific notation with trailing zeros trimmed."""
    t = format(d, ".7e")
    mant, _, exp = t.partition("e")
    if "." in mant:
        mant = mant.rstrip("0").rstrip(".")
    return mant + "e" + exp


def _plain(v):
    d = v if isinstance(v, Decimal) else Decimal(str(v))
    if d == 0:
        return "0"
    ad = abs(d)
    if ad < Decimal("1e-10") or ad >= Decimal("1e12"):
        return _sig8(d)
    if ad >= 1:
        text = format(d, ",.12f")
    else:
        text = format(d, ".12f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    # Fix-check L4: very long results are rounded to 8 significant digits for display (full precision kept in math).
    if len(text.lstrip("-").replace(",", "").replace(".", "").lstrip("0")) > 12:
        # Fix check v3 L4: normal-sized values stay plain decimals, rounded to 8 significant digits.
        from decimal import localcontext, ROUND_HALF_UP
        with localcontext() as ctx:
            ctx.prec = 8
            ctx.rounding = ROUND_HALF_UP
            r = +d
        text = format(r, ",f") if ad >= 1 else format(r, "f")
        if "." in text:
            text = text.rstrip("0").rstrip(".")
    return text


def _amount(v):
    return _plain(v)



def _price(v):
    return "$" + _plain(v)



def answer(rest):
    text = str(rest or "").strip()
    if not text:
        return USAGE
    parts = text.split()
    if len(parts) != 2:
        return ICON + " Send two numbers: dollars and price per coin, like /buyamount 50 0.002.\n\n" + NFA
    dollars = _parse_num(parts[0])
    price = _parse_num(parts[1])
    if dollars is None or price is None:
        bad = parts[0] if dollars is None else parts[1]
        if "," in bad:
            return ICON + " " + COMMA_HELP + "\n\n" + NFA
        return ICON + " Please use numbers only, like /buyamount 50 0.002.\n\n" + NFA
    if dollars <= 0 or price <= 0:
        return ICON + " The dollars and the price both need to be more than 0.\n\n" + NFA
    if dollars > 1e12 or price > 1e12:
        return ICON + " Those numbers are too large for this check.\n\n" + NFA
    coins = dollars / price
    lines = [
        ICON + " Buy Amount Check",
        "",
        "Dollars: %s" % _price(dollars),
        "Price per coin: %s" % _price(price),
        "Coins: about %s" % _amount(coins),
        "",
        "This does not include fees or slippage, so you may receive a little less.",
        "This uses only the numbers you sent. It does not look up a live price.",
        "This is arithmetic, not advice.",
        "",
        NFA,
    ]
    return "\n".join(lines)


def _work(B, msg, rest, private):
    try:
        text = answer(rest)
    except Exception as e:  # noqa: BLE001
        B.log("buy_amount_error", error=type(e).__name__)
        text = ICON + " I couldn't do that calculation right now. Please try again.\n\n" + NFA
    if not private:
        text += "\n\nThis result is visible to the group. You can use a private chat with me if you want it private."
    GB.send(B, msg, text, private, "command:/buyamount")


def _pasted_secret(rest):
    s = str(rest or "").strip()
    if not s:
        return False
    try:
        import dm_secret_guard
        if dm_secret_guard._strict_secret(s):
            return True
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("buy_amount strict secret check failed: %s\n" % type(e).__name__)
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
    GB.delete(B, msg, private, "buy_amount_secret_paste")
    B.log("buy_amount_secret_refused", private=private)
    GB.send(B, msg, "STOP. That looks like a seed phrase or private key. I deleted it if I could. "
            "Never share it with anyone, not even a bot. Buy Amount Check only needs two numbers.",
            private, "buy_amount_secret_warning")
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
            GB.send(B, msg, "One moment, please. Try again in a few seconds.", private, "buy_amount_cooldown")
        return True
    if not JOBS.try_start(_work, (B, msg, rest, private), sync=SYNC):
        GB.send(B, msg, ICON + " Buy Amount Check is busy right now. Please try again in a minute.", private,
                "buy_amount_busy")
    return True
