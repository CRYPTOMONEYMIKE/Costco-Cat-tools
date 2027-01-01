#!/usr/bin/env python3
"""/positionsize Position Size Check for the Costco Cat group (Dec 30 2026).

Beginner helper. The member gives the money they can afford to use, the percent of that money
they are willing to lose on one trade, and how far the price would have to fall to hit their exit.
The tool shows how large that one position can be.
/positionsize <money> <risk percent> <stop percent>
Example: /positionsize 1000 2 10
Fully offline: no network calls, stores no member data.
This is arithmetic, not advice, and it does not place trades.
Moderation: this tool never exempts anything from moderation (mod_input_ok is always False).
Config: config.json -> "position_size": {"mode": "off|admins|public", "user_cooldown_seconds": 10}.
"""
import json
import math
import os
import re
import sys

import guided_base as GB

HERE = os.path.dirname(os.path.abspath(__file__))
KEY = "positionsize"
CFG_PATH = os.path.join(HERE, "config.json")
DEFAULTS = {"mode": "off", "user_cooldown_seconds": 10}
LIMITS = {"user_cooldown_seconds": (0.0, 3600.0)}
MOD_EXEMPT = False
RUN_ON_OPEN = False
COMMANDS = ("positionsize",)
MENU_BUTTON = {"text": "\U0001F9EE Position Size Check", "callback_data": "positionsize:open"}
ICON = "\U0001F9EE"
NFA = "NFA \u00B7 DYOR \U0001F431\U0001F6E1\uFE0F"
JOBS = GB.Jobs(max_running=2, max_waiting=6)
COOL = GB.Cooldown()
SYNC = False

USAGE = (
    ICON + " Position Size Check\n\n"
    "Send three numbers: the money you can afford to use, the percent of it you are willing to lose on one trade, "
    "and how far the price would fall before you exit.\n"
    "Example: /positionsize 1000 2 10\n"
    "That means $1,000, willing to lose 2%, and an exit 10% below the entry.\n\n"
    "This is arithmetic, not advice.\n\n" + NFA
)

NUM = re.compile(r"^\$?([0-9]+(?:\.[0-9]+)?)%?$")


def cfg():
    c = dict(DEFAULTS)
    try:
        with open(CFG_PATH, encoding="utf-8") as f:
            top = json.load(f)
        section = top.get("position_size") if isinstance(top, dict) else None
        if isinstance(section, dict):
            c.update(section)
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("position_size config read failed: %s\n" % type(e).__name__)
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
    m = NUM.match(tok.replace(",", ""))
    if not m:
        return None
    try:
        v = float(m.group(1))
    except ValueError:
        return None
    return v if math.isfinite(v) else None


def _money(v):
    if abs(v - round(v)) < 0.005:
        return "$%s" % format(int(round(v)), ",")
    return "$%s" % format(v, ",.2f")


def answer(rest):
    text = str(rest or "").strip()
    if not text:
        return USAGE
    parts = text.split()
    if len(parts) != 3:
        return USAGE
    nums = [_parse_num(p) for p in parts]
    if any(v is None for v in nums):
        return ICON + " Please send three numbers, like /positionsize 1000 2 10.\n\n" + NFA
    money, risk, stop = nums
    if money <= 0 or money > 1e12:
        return ICON + " The money amount needs to be more than 0.\n\n" + NFA
    if not 0 < risk <= 100:
        return ICON + " The risk percent needs to be more than 0 and at most 100.\n\n" + NFA
    if not 0 < stop <= 100:
        return ICON + " The exit distance needs to be more than 0% and at most 100%.\n\n" + NFA
    loss = money * risk / 100.0
    size = loss / (stop / 100.0)
    lines = [ICON + " Position Size Check", "",
             "Money you can afford to use: %s" % _money(money),
             "Willing to lose on this trade: %s%% (%s)" % (_fmt_pct(risk), _money(loss)),
             "Exit if the price falls: %s%%" % _fmt_pct(stop),
             "",
             "Largest position for that limit: %s" % _money(size)]
    if size > money:
        lines.append("That is more than the money you entered, because the exit is closer than the loss limit. "
                     "You still cannot put in more than %s." % _money(money))
        lines.append("Using all %s, a %s%% fall would lose about %s." % (
            _money(money), _fmt_pct(stop), _money(money * stop / 100.0)))
    else:
        lines.append("If the price falls %s%%, that position loses about %s." % (_fmt_pct(stop), _money(loss)))
    lines += ["",
              "This only uses the three numbers you sent. It does not include fees, slippage, or a price gap past your exit.",
              "This is arithmetic, not advice.", "", NFA]
    return "\n".join(lines)


def _fmt_pct(v):
    if abs(v - round(v)) < 1e-9:
        return str(int(round(v)))
    return ("%.2f" % v).rstrip("0").rstrip(".")


def _work(B, msg, rest, private):
    try:
        text = answer(rest)
    except Exception as e:  # noqa: BLE001
        B.log("position_size_error", error=type(e).__name__)
        text = ICON + " I couldn't do that calculation right now. Please try again.\n\n" + NFA
    GB.send(B, msg, text, private, "command:/positionsize")


def _pasted_secret(rest):
    s = str(rest or "").strip()
    if not s:
        return False
    try:
        import dm_secret_guard
        if dm_secret_guard._strict_secret(s):
            return True
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("position_size strict secret check failed: %s\n" % type(e).__name__)
    try:
        return bool(GB.is_secret(s))
    except Exception:  # noqa: BLE001
        return len(s.split()) >= 12


def run_secret_refusal(B, msg, private):
    GB.delete(B, msg, private, "position_size_secret_paste")
    B.log("position_size_secret_refused", private=private)
    GB.send(B, msg, "STOP. That looks like a seed phrase or private key. I deleted it if I could. "
            "Never share it with anyone, not even a bot. Position Size Check only needs three numbers.",
            private, "position_size_secret_warning")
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
            GB.send(B, msg, "One moment, please. Try again in a few seconds.", private, "position_size_cooldown")
        return True
    if not JOBS.try_start(_work, (B, msg, rest, private), sync=SYNC):
        GB.send(B, msg, ICON + " Position Size Check is busy right now. Please try again in a minute.", private,
                "position_size_busy")
    return True
