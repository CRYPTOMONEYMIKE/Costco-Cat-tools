#!/usr/bin/env python3
"""/pricechange Price Change Check for the Costco Cat group (Dec 30 2026).

Beginner helper. Compares a starting price with a later price and shows the percent change.
/pricechange <starting price> <later price>
Example: /pricechange 0.002 0.0015
Fully offline: no network calls, stores no member data. It does not look up a live price.
Moderation: this tool never exempts anything from moderation (mod_input_ok is always False).
Config: config.json -> "price_change": {"mode": "off|admins|public", "user_cooldown_seconds": 10}.
"""
import json
import math
import os
import re
import sys

import guided_base as GB

HERE = os.path.dirname(os.path.abspath(__file__))
KEY = "pricechange"
CFG_PATH = os.path.join(HERE, "config.json")
DEFAULTS = {"mode": "off", "user_cooldown_seconds": 10}
LIMITS = {"user_cooldown_seconds": (0.0, 3600.0)}
MOD_EXEMPT = False
RUN_ON_OPEN = False
COMMANDS = ("pricechange",)
MENU_BUTTON = {"text": "\U0001F4C9 Price Change Check", "callback_data": "pricechange:open"}
ICON = "\U0001F4C9"
NFA = "NFA \u00B7 DYOR \U0001F431\U0001F6E1\uFE0F"
JOBS = GB.Jobs(max_running=2, max_waiting=6)
COOL = GB.Cooldown()
SYNC = False

USAGE = (
    ICON + " Price Change Check\n\n"
    "Send the starting price and the later price.\n"    "Use a dot for decimals, like 0.002. A comma can be a decimal comma (0,5 = 0.5) or thousands (1,234 = 1234).\n"
    "Example: /pricechange 0.002 0.0015\n\n"
    "This uses only the numbers you send. It does not look up a live price.\n"
    "This is arithmetic, not advice.\n\n" + NFA
)

NUM = re.compile(r"^\$?([0-9]+(?:\.[0-9]+)?)$")


def cfg():
    c = dict(DEFAULTS)
    try:
        with open(CFG_PATH, encoding="utf-8") as f:
            top = json.load(f)
        section = top.get("price_change") if isinstance(top, dict) else None
        if isinstance(section, dict):
            c.update(section)
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("price_change config read failed: %s\n" % type(e).__name__)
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


def _price(v):
    if v >= 1:
        # show up to 10 decimals so a tiny move (1 -> 1.00001) does not print both prices as $1
        return "$%s" % format(v, ",.10f").rstrip("0").rstrip(".")
    if v == 0:
        return "$0"
    text = ("%.10f" % v).rstrip("0").rstrip(".")
    if text in ("0", "0."):
        # Review batch 1 LOW: prices under 1e-10 showed as $0. Use significant digits.
        text = _sig(v)
    return "$" + text


def _pct(x, signed=True):
    """Percent text: thousands separators, extra decimals for tiny moves, never '+0.0%' for a real move."""
    a = abs(x)
    sign = ("+" if x > 0 else "-") if signed else ""
    if x != 0 and a < 0.1:
        t = ("%.6f" % a).rstrip("0").rstrip(".")
        if t in ("0", ""):
            t = _sig(a, 2)
        return sign + t + "%"
    if a >= 1000:
        return sign + format(a, ",.1f") + "%"
    return sign + "%.1f%%" % a


def _rise(recover):
    """Recovery rise text. Huge rises are also shown as a multiplier, e.g. 'about 2,000,000x'."""
    if recover >= 1e6:
        mult = recover / 100.0 + 1.0
        return "rise about %s%% (about %sx)" % (format(recover, ",.0f"), format(mult, ",.0f"))
    return "rise about %s" % _pct(recover, signed=False)


def answer(rest):
    text = str(rest or "").strip()
    if not text:
        return USAGE
    parts = text.split()
    if len(parts) != 2:
        return USAGE
    start = _parse_num(parts[0])
    later = _parse_num(parts[1])
    if start is None or later is None:
        if any("," in x for x in parts):
            return ICON + " " + COMMA_HELP + "\n\n" + NFA
        return ICON + " Please send two prices, like /pricechange 0.002 0.0015.\n\n" + NFA
    if start <= 0 or later < 0:
        return ICON + " The starting price needs to be more than 0, and the later price cannot be negative.\n\n" + NFA
    if start > 1e12 or later > 1e12:
        return ICON + " Those numbers are too large for this check.\n\n" + NFA
    change = (later - start) / start * 100.0
    if later < start and start > 0:
        recover = (start - later) / later * 100.0 if later > 0 else None
    else:
        recover = None
    if change > 0:
        direction = "up"
    elif change < 0:
        direction = "down"
    else:
        direction = "unchanged"
    lines = [
        ICON + " Price Change Check",
        "",
        "Starting price: %s" % _price(start),
        "Later price: %s" % _price(later),
        "Change: %s (%s)" % (_pct(change) if change != 0 else "0.0%", direction),
    ]
    if recover is not None:
        lines.append("To get back to the starting price, the later price would need to %s." % _rise(recover))
    elif later == 0:
        lines.append("At $0 it cannot recover by percent.")
    lines += [
        "",
        "A drop and the rise needed to recover are not the same percent. A 50% drop needs a 100% rise to get back.",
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
        B.log("price_change_error", error=type(e).__name__)
        text = ICON + " I couldn't do that calculation right now. Please try again.\n\n" + NFA
    GB.send(B, msg, text, private, "command:/pricechange")


def _pasted_secret(rest):
    s = str(rest or "").strip()
    if not s:
        return False
    try:
        import dm_secret_guard
        if dm_secret_guard._strict_secret(s):
            return True
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("price_change strict secret check failed: %s\n" % type(e).__name__)
    # Review batch 1: guided_base has no is_secret; the old fallback treated any 12+ word text as a seed.
    # Use the shared last-resort key/seed-shape check instead (never a plain word count).
    try:
        import dm_secret_guard
        return bool(dm_secret_guard._last_resort(s))
    except Exception:  # noqa: BLE001
        return bool(re.search(r"[1-9A-HJ-NP-Za-km-z]{64,90}", s))


def run_secret_refusal(B, msg, private):
    GB.delete(B, msg, private, "price_change_secret_paste")
    B.log("price_change_secret_refused", private=private)
    GB.send(B, msg, "STOP. That looks like a seed phrase or private key. I deleted it if I could. "
            "Never share it with anyone, not even a bot. Price Change Check only needs two prices.",
            private, "price_change_secret_warning")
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
            GB.send(B, msg, "One moment, please. Try again in a few seconds.", private, "price_change_cooldown")
        return True
    if not JOBS.try_start(_work, (B, msg, rest, private), sync=SYNC):
        GB.send(B, msg, ICON + " Price Change Check is busy right now. Please try again in a minute.", private,
                "price_change_busy")
    return True
