#!/usr/bin/env python3
"""/coinvalue Coin Value Check for the Costco Cat group (Dec 30 2026).

Beginner helper. Turns a token amount and a price per token into a dollar value.
/coinvalue <amount> <price per token>
Example: /coinvalue 1500000 0.00042
Fully offline: no network calls, stores no member data. It does not look up a live price.
Moderation: this tool never exempts anything from moderation (mod_input_ok is always False).
Config: config.json -> "coin_value": {"mode": "off|admins|public", "user_cooldown_seconds": 10}.
"""
import json
import math
import os
import re
import sys

import guided_base as GB

HERE = os.path.dirname(os.path.abspath(__file__))
KEY = "coinvalue"
CFG_PATH = os.path.join(HERE, "config.json")
DEFAULTS = {"mode": "off", "user_cooldown_seconds": 10}
LIMITS = {"user_cooldown_seconds": (0.0, 3600.0)}
MOD_EXEMPT = False
RUN_ON_OPEN = False
COMMANDS = ("coinvalue",)
MENU_BUTTON = {"text": "\U0001F4B2 Coin Value Check", "callback_data": "coinvalue:open"}
ICON = "\U0001F4B2"
NFA = "NFA \u00B7 DYOR \U0001F431\U0001F6E1\uFE0F"
JOBS = GB.Jobs(max_running=2, max_waiting=6)
COOL = GB.Cooldown()
SYNC = False

USAGE = (
    ICON + " Coin Value Check\n\n"
    "Send the token amount and the price of one token.\n"    "Amount first, then the price of one token.\n"
    "Use a dot for decimals, like 0.00042. A comma can be a decimal comma (0,5 = 0.5) or thousands (1,234 = 1234).\n"
    "Example: /coinvalue 1500000 0.00042\n\n"
    "This uses only the numbers you send. It does not look up a live price.\n"
    "This is arithmetic, not advice.\n\n" + NFA
)

NUM = re.compile(r"^\$?([0-9]+(?:\.[0-9]+)?)$")


def cfg():
    c = dict(DEFAULTS)
    try:
        with open(CFG_PATH, encoding="utf-8") as f:
            top = json.load(f)
        section = top.get("coin_value") if isinstance(top, dict) else None
        if isinstance(section, dict):
            c.update(section)
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("coin_value config read failed: %s\n" % type(e).__name__)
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


def _parse_num(tok):
    s = _normalize_number(tok)
    if s is None:
        return None
    try:
        v = float(s)
    except ValueError:
        return None
    return v if math.isfinite(v) else None


def _sig(v, sig=6):
    """Significant-digit text for a positive number below 1; never '0' for a non-zero number."""
    from decimal import Decimal
    text = format(Decimal(repr(float(v))), "f")
    m = re.match(r"0\.(0*)([0-9]+)$", text)
    if not m:
        return text
    zeros, rest = m.group(1), m.group(2)
    keep = rest[:sig].rstrip("0") or rest[:1]
    return "0." + zeros + keep


COMMA_HELP = ("I couldn't read that number. Use a dot for decimals, like 0.00042. A comma can be a decimal comma, "
              "like 0,5 for 0.5, or thousands, like 1,234 for 1234.")


def _normalize_number(tok):
    """Same comma rules as the batch 2 calculators (average_buy_tg._normalize_number)."""
    s = str(tok or "").strip()
    if s.startswith("$"):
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
    if s.startswith("."):
        s = "0" + s
    if s.endswith("."):
        s = s[:-1]
    if not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", s):
        return None
    return s


def _amount(v):
    if abs(v - round(v)) < 1e-9:
        return format(int(round(v)), ",")
    text = ("%.8f" % v).rstrip("0").rstrip(".")
    whole, _, frac = text.partition(".")
    whole = format(int(whole), ",")
    return whole + (("." + frac) if frac else "")


def _money(v):
    if v == 0:
        return "$0"
    if v >= 1:
        return "$%s" % format(v, ",.2f")
    if v >= 0.01:
        text = ("%.8f" % v).rstrip("0").rstrip(".")
        if "." not in text:
            text += ".00"
        elif len(text.split(".")[1]) < 2:
            text += "0"
        return "$" + text
    # Review batch 1 MEDIUM: tiny prices/values must not show as $0.00. Use significant digits.
    return "$" + _sig(v)


def answer(rest):
    text = str(rest or "").strip()
    if not text:
        return USAGE
    parts = text.split()
    if len(parts) != 2:
        return USAGE
    amount = _parse_num(parts[0])
    price = _parse_num(parts[1])
    if amount is None or price is None:
        if any("," in x for x in parts):
            return ICON + " " + COMMA_HELP + "\n\n" + NFA
        return ICON + " Please send two numbers, like /coinvalue 1500000 0.00042.\n\n" + NFA
    if amount < 0 or price < 0:
        return ICON + " Please use amounts that are 0 or more.\n\n" + NFA
    swapped = 0 < amount < 1 and price >= 1000
    if amount > 1e18 or price > 1e12:
        return ICON + " Those numbers are too large for this check.\n\n" + NFA
    value = amount * price
    if not math.isfinite(value):
        return ICON + " Those numbers are too large for this check.\n\n" + NFA
    lines = [
        ICON + " Coin Value Check",
        "",
        "Token amount: %s" % _amount(amount),
        "Price of one token: %s" % _money(price),
        "Value: %s" % _money(value),
        "",
        *(["These look swapped: the amount is tiny and the price is large. Send the amount first, then the price per token."]
          if swapped else ["Amount first, then price per token."]),
        "This uses only the numbers you sent. It does not look up a live price, and it does not include fees.",
        "This is arithmetic, not advice.",
        "",
        NFA,
    ]
    return "\n".join(lines)


def _work(B, msg, rest, private):
    try:
        text = answer(rest)
    except Exception as e:  # noqa: BLE001
        B.log("coin_value_error", error=type(e).__name__)
        text = ICON + " I couldn't do that calculation right now. Please try again.\n\n" + NFA
    GB.send(B, msg, text, private, "command:/coinvalue")


def _pasted_secret(rest):
    s = str(rest or "").strip()
    if not s:
        return False
    try:
        import dm_secret_guard
        if dm_secret_guard._strict_secret(s):
            return True
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("coin_value strict secret check failed: %s\n" % type(e).__name__)
    # Review batch 1: guided_base has no is_secret; the old fallback treated any 12+ word text as a seed.
    # Use the shared last-resort key/seed-shape check instead (never a plain word count).
    try:
        import dm_secret_guard
        return bool(dm_secret_guard._last_resort(s))
    except Exception:  # noqa: BLE001
        return bool(re.search(r"[1-9A-HJ-NP-Za-km-z]{64,90}", s))


def run_secret_refusal(B, msg, private):
    GB.delete(B, msg, private, "coin_value_secret_paste")
    B.log("coin_value_secret_refused", private=private)
    GB.send(B, msg, "STOP. That looks like a seed phrase or private key. I deleted it if I could. "
            "Never share it with anyone, not even a bot. Coin Value Check only needs two numbers.",
            private, "coin_value_secret_warning")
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
            GB.send(B, msg, "One moment, please. Try again in a few seconds.", private, "coin_value_cooldown")
        return True
    if not JOBS.try_start(_work, (B, msg, rest, private), sync=SYNC):
        GB.send(B, msg, ICON + " Coin Value Check is busy right now. Please try again in a minute.", private,
                "coin_value_busy")
    return True
