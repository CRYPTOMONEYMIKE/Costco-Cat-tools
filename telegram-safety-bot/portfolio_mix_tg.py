#!/usr/bin/env python3
"""/portfoliomix Portfolio Mix for the Costco Cat bot (Dec 30 2026).

Holder helper that uses saved state and live prices.
/portfoliomix

Reads the coins and amounts the same person saved with /myholdings, looks up live USD
prices from CoinGecko, and shows each coin's share of the total live value, largest first.
It never changes the saved holdings and does not connect to a wallet.
Config: config.json -> "portfolio_mix": {"mode": "off|admins|public", "user_cooldown_seconds": 10}.
"""
import json
import math
import os
import re
import sys
import threading
import time
from decimal import Decimal, ROUND_HALF_UP

import guided_base as GB
import reply_split as RS
import my_holdings_tg as MH

HERE = os.path.dirname(os.path.abspath(__file__))
KEY = "portfoliomix"
CFG_PATH = os.path.join(HERE, "config.json")
DEFAULTS = {"mode": "off", "user_cooldown_seconds": 10}
LIMITS = {"user_cooldown_seconds": (0.0, 3600.0)}
MOD_EXEMPT = False
RUN_ON_OPEN = True
COMMANDS = ("portfoliomix",)
MENU_BUTTON = {"text": "\U0001F967 Portfolio Mix", "callback_data": "portfoliomix:open"}
ICON = "\U0001F967"
NFA = "NFA \u00B7 DYOR \U0001F431\U0001F6E1\uFE0F"
JOBS = GB.Jobs(max_running=2, max_waiting=6)
COOL = GB.Cooldown()
SYNC = False

USAGE = (
    ICON + " Portfolio Mix\n\n"
    "See how your saved holdings split across coins, using live prices.\n"
    "/portfoliomix - show each saved coin's share of your total live value\n\n"
    "It uses the coins you saved with /myholdings, like /myholdings add btc 0.5.\n"
    "It does not change your saved holdings and does not connect to a wallet.\n"
    "Never paste a seed phrase or private key.\n\n" + NFA
)


def cfg():
    c = dict(DEFAULTS)
    try:
        with open(CFG_PATH, encoding="utf-8") as f:
            top = json.load(f)
        section = top.get("portfolio_mix") if isinstance(top, dict) else None
        if isinstance(section, dict):
            c.update(section)
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("portfolio_mix config read failed: %s\n" % type(e).__name__)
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
    m = re.match(r"^\s*/portfoliomix(?:@\w+)?(?![A-Za-z0-9_])(.*)$", s, re.I | re.S)
    if not m:
        return None
    rest = (m.group(1) or "").strip()
    if not rest:
        return None
    return "/portfoliomix [input not logged]"


def mod_input_ok(rest):
    return False


def _pct(part, whole):
    if whole <= 0:
        return "0.00%"
    return format((part / whole * Decimal(100)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP), ",.2f") + "%"


def _bar(part, whole):
    if whole <= 0:
        return ""
    filled = int((part / whole * Decimal(10)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    filled = max(0, min(10, filled))
    return "\u2588" * filled + "\u2591" * (10 - filled)


def show_mix(uid, private=True):
    rows = MH._user_rows(uid)
    if not rows:
        return (ICON + " Portfolio Mix\n\n"
                "You have no saved holdings yet.\n"
                "Save some first, like /myholdings add btc 0.5, then send /portfoliomix.\n\n" + NFA)
    prices = {}
    try:
        prices = MH.fetch_prices([str(r.get("id") or "") for r in rows])
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("portfolio_mix price lookup failed: %s\n" % type(e).__name__)
    valued = []
    missing = []
    for row in rows:
        cid = str(row.get("id") or "")
        label = MH._coin_label(row)
        try:
            amount = Decimal(str(row.get("amount") or "0"))
        except Exception:  # noqa: BLE001
            amount = Decimal(0)
        if cid in prices and amount > 0:
            valued.append((label, amount * prices[cid]))
        else:
            missing.append(label)
    if not valued:
        return (ICON + " Portfolio Mix\n\n"
                "Live prices are unavailable right now. Your saved holdings are still there.\n\n" + NFA)
    valued.sort(key=lambda item: item[1], reverse=True)
    total = sum((v for _, v in valued), Decimal(0))
    if total <= 0:
        return (ICON + " Portfolio Mix\n\n"
                "The priced holdings add up to zero, so shares cannot be calculated right now.\n\n" + NFA)
    lines = [ICON + " Portfolio Mix", ""]
    for label, value in valued:
        lines.append("%s %s: %s (%s)" % (_bar(value, total), label, _pct(value, total), MH._money(value)))
    lines.append("")
    lines.append("Total live value: %s across %d coin%s" % (MH._money(total), len(valued), "" if len(valued) == 1 else "s"))
    top_label, top_value = valued[0]
    if len(valued) == 1:
        lines.append("All of this value is in one coin, %s." % top_label)
    elif top_value / total >= Decimal("0.7"):
        lines.append("%s is %s of the total, so most of the value depends on one coin." % (top_label, _pct(top_value, total)))
    else:
        lines.append("Largest share: %s at %s." % (top_label, _pct(top_value, total)))
    if missing:
        lines.append("Left out because a live price or amount was unavailable: %s." % ", ".join(missing))
    lines += [
        "",
        "Shares use the coins saved with /myholdings and live CoinGecko prices, which can change quickly.",
        "This is not advice.",
        "",
        NFA,
    ]
    if not private:
        lines += ["", "This result is visible to the group. You can use a private chat with me if you want it private."]
    return "\n".join(lines)


def apply_command(uid, rest, private=True):
    text = str(rest or "").strip().lower()
    if text in ("", "show", "list"):
        return show_mix(uid, private)
    return ICON + " Send /portfoliomix on its own to see your mix.\n\n" + USAGE


def _work(B, msg, rest, private):
    uid = (msg.get("from") or {}).get("id")
    try:
        text = apply_command(uid, rest, private)
    except Exception as e:  # noqa: BLE001
        B.log("portfolio_mix_error", error=type(e).__name__)
        text = ICON + " I couldn't work out your mix right now. Please try again.\n\n" + NFA
    for part in RS.split_reply(text):
        GB.send(B, msg, part, private, "command:/portfoliomix")


def _pasted_secret(rest):
    s = str(rest or "").strip()
    if not s:
        return False
    try:
        import dm_secret_guard
        if dm_secret_guard._strict_secret(s):
            return True
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("portfolio_mix strict secret check failed: %s\n" % type(e).__name__)
    try:
        import dm_secret_guard
        return bool(dm_secret_guard._last_resort(s))
    except Exception:  # noqa: BLE001
        return len(s.split()) >= 12


def run_secret_refusal(B, msg, private):
    GB.delete(B, msg, private, "portfolio_mix_secret_paste")
    B.log("portfolio_mix_secret_refused", private=private)
    GB.send(B, msg, "STOP. That looks like a seed phrase or private key. I deleted it if I could. "
            "Never share it with anyone, not even a bot. Portfolio Mix only needs /portfoliomix.",
            private, "portfolio_mix_secret_warning")
    return True


BOT_USERNAME = "CostcopussycatCCAT_bot"


def deep_link():
    return "https://t.me/%s?start=%s" % (BOT_USERNAME, KEY)


GROUP_REDIRECT_LIMIT = 3
GROUP_REDIRECT_WINDOW = 30.0
_GROUP_HITS = {}
_GROUP_LOCK = threading.Lock()


def _group_limit_ok(chat_id):
    now = time.monotonic()
    with _GROUP_LOCK:
        hits = [t for t in _GROUP_HITS.get(chat_id, []) if now - t < GROUP_REDIRECT_WINDOW]
        ok = len(hits) < GROUP_REDIRECT_LIMIT
        if ok:
            hits.append(now)
        _GROUP_HITS[chat_id] = hits
        if len(_GROUP_HITS) > 2000:
            _GROUP_HITS.clear()
    return ok


def group_redirect(B, msg):
    """Review 1 (HIGH): personal tools never show or change saved data in a group."""
    try:
        deleted_ok = bool(GB.delete(B, msg, False, "portfolio_mix_group_redirect"))
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("portfolio_mix group delete failed: %s\n" % type(e).__name__)
        deleted_ok = False
    # v3 N13: if the command is still visible in the group, say so in the reply (reply limits unchanged).
    note = "" if deleted_ok else " I could not delete your message, so please delete it yourself."
    uid = (msg.get("from") or {}).get("id")
    chat_id = (msg.get("chat") or {}).get("id")
    if not COOL.hit("g:%s" % uid, float(cfg().get("user_cooldown_seconds", 10))) and _group_limit_ok(chat_id):
        markup = {"inline_keyboard": [[{"text": ICON + " Open Portfolio Mix", "url": deep_link()}]]}
        GB.send(B, msg, ICON + " Portfolio Mix works ONLY in a private chat with me, so your saved data stays private." + note + " Tap below.",
                False, "command:/portfoliomix:group", markup=markup)
    return True


def run(B, msg, rest, private):
    m = mode()
    if m not in ("admins", "public") or (m == "admins" and not B.is_privileged(msg)):
        return False
    if not private:
        return group_redirect(B, msg)
    if msg.get("sender_chat") or not isinstance((msg.get("from") or {}).get("id"), int):
        return True
    if rest and _pasted_secret(rest):
        return run_secret_refusal(B, msg, private)
    uid = (msg.get("from") or {}).get("id")
    if COOL.hit("u:%s" % uid, float(cfg().get("user_cooldown_seconds", 10))) and not B.is_privileged(msg):
        if not COOL.hit("c:%s" % uid, float(cfg().get("user_cooldown_seconds", 10))):
            GB.send(B, msg, "One moment, please. Try again in a few seconds.", private, "portfolio_mix_cooldown")
        return True
    src_mode = MH.mode()
    if src_mode not in ("admins", "public") or (src_mode == "admins" and not B.is_privileged(msg)):
        GB.send(B, msg, ICON + " My Holdings is unavailable right now, so this cannot read your saved holdings.\n\n" + NFA, private, "portfolio_mix_source_off")
        return True
    if not JOBS.try_start(_work, (B, msg, rest, private), sync=SYNC):
        GB.send(B, msg, ICON + " Portfolio Mix is busy right now. Please try again in a minute.", private,
                "portfolio_mix_busy")
    return True
