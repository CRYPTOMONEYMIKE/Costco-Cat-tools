#!/usr/bin/env python3
"""/taskscam Task Scam Warning for the Costco Cat group (Dec 30 2026).

Beginner safety help for fake jobs that ask you to pay crypto to unlock earnings.
/taskscam
/taskscam signs | protect | happened
Explains task and job scams, how to avoid paying to unlock earnings, and what to do if money was already sent.
"""
import json
import math
import os
import re
import sys

import guided_base as GB

HERE = os.path.dirname(os.path.abspath(__file__))
KEY = "taskscam"
CFG_PATH = os.path.join(HERE, "config.json")
DEFAULTS = {"mode": "off", "user_cooldown_seconds": 10}
LIMITS = {"user_cooldown_seconds": (0.0, 3600.0)}
MOD_EXEMPT = False
RUN_ON_OPEN = False
COMMANDS = ("taskscam",)
MENU_BUTTON = {"text": "\U0001F4BC Task Scam Warning", "callback_data": "taskscam:open"}
ICON = "\U0001F4BC"
NFA = "NFA \u00B7 DYOR \U0001F431\U0001F6E1\uFE0F"
JOBS = GB.Jobs(max_running=2, max_waiting=6)
COOL = GB.Cooldown()
SYNC = False

USAGE = (
    ICON + " Task Scam Warning\n\n"
    "A task scam offers easy pay for small online tasks, then asks you to deposit crypto before you can withdraw.\n"
    "Pick a topic:\n"
    "/taskscam signs - signs a job or task offer is a scam\n"
    "/taskscam protect - how to avoid paying to unlock earnings\n"
    "/taskscam happened - what to do if you already sent crypto\n\n"
    "Never paste a seed phrase or private key.\n\n" + NFA
)

CASES = {
    "signs": [
        "Someone offers easy money for simple tasks, such as liking posts, rating apps, or completing orders.",
        "The first small tasks pay a little, so the offer feels real.",
        "Later, the site says you must deposit crypto to unlock a bigger task or to withdraw your earnings.",
        "They pressure you to deposit more to recover what you already put in.",
    ],
    "protect": [
        "A real job does not ask you to pay crypto to get paid.",
        "Do not deposit crypto to unlock earnings, finish a task, or withdraw a balance.",
        "Do not connect a wallet or share a seed phrase for a job offer.",
        "Check the company yourself. A message from a stranger is not proof of a real job.",
    ],
    "happened": [
        "Stop sending money. Another deposit will not release the balance.",
        "Save chats, the site address, wallet addresses, and transaction IDs.",
        "Do not share your seed phrase with anyone who offers to recover the money.",
        "Anyone who contacts you later offering to recover the funds for a fee is a scammer.",
    ],
}

ALIASES = {
    "sign": "signs",
    "job": "signs",
    "before": "protect",
    "sent": "happened",
    "lost": "happened",
}


def cfg():
    c = dict(DEFAULTS)
    try:
        with open(CFG_PATH, encoding="utf-8") as f:
            top = json.load(f)
        section = top.get("task_scam") if isinstance(top, dict) else None
        if isinstance(section, dict):
            c.update(section)
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("task_scam config read failed: %s\n" % type(e).__name__)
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
    m = re.match(r"^\s*/taskscam(?:@\w+)?(?:\s+(.*))?$", s, re.I | re.S)
    if not m:
        return None
    rest = (m.group(1) or "").strip()
    if not rest:
        return None
    return "/taskscam [input not logged]"


def mod_input_ok(rest):
    return False


def answer(rest):
    text = str(rest or "").strip().lower()
    if not text:
        return USAGE
    parts = text.split()
    if len(parts) != 1:
        return ICON + " Send one word: signs, protect, or happened.\n\n" + USAGE
    key = ALIASES.get(parts[0], parts[0])
    if key not in CASES:
        return ICON + " Send one word: signs, protect, or happened.\n\n" + USAGE
    titles = {
        "signs": "Signs of a task or job scam",
        "protect": "How to avoid paying to unlock earnings",
        "happened": "If you already sent crypto",
    }
    lines = [ICON + " Task Scam Warning", "", titles[key], ""]
    for i, item in enumerate(CASES[key], 1):
        lines.append("%d. %s" % (i, item))
    lines += ["", NFA]
    return "\n".join(lines)


def _work(B, msg, rest, private):
    try:
        text = answer(rest)
    except Exception as e:  # noqa: BLE001
        B.log("task_scam_error", error=type(e).__name__)
        text = ICON + " I couldn't do that check right now. Please try again.\n\n" + NFA
    GB.send(B, msg, text, private, "command:/taskscam")


def _pasted_secret(rest):
    s = str(rest or "").strip()
    if not s:
        return False
    try:
        import dm_secret_guard
        if dm_secret_guard._strict_secret(s):
            return True
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("task_scam strict secret check failed: %s\n" % type(e).__name__)
    try:
        return bool(GB.is_secret(s))
    except Exception:  # noqa: BLE001
        return len(s.split()) >= 12


def run_secret_refusal(B, msg, private):
    GB.delete(B, msg, private, "task_scam_secret_paste")
    B.log("task_scam_secret_refused", private=private)
    GB.send(B, msg, "STOP. That looks like a seed phrase or private key. I deleted it if I could. "
            "Never share it with anyone, not even a bot. Task Scam Warning only needs one word: signs, protect, or happened.",
            private, "task_scam_secret_warning")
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
            GB.send(B, msg, "One moment, please. Try again in a few seconds.", private, "task_scam_cooldown")
        return True
    if not JOBS.try_start(_work, (B, msg, rest, private), sync=SYNC):
        GB.send(B, msg, ICON + " Task Scam Warning is busy right now. Please try again in a minute.", private,
                "task_scam_busy")
    return True
