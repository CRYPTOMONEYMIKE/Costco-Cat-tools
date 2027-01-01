#!/usr/bin/env python3
"""/apecheck Ape Checklist for the Costco Cat group (Dec 29 2026, v2). Free for everyone.

Runs @0xbenarrd's GMGN "starter filters" on one Solana coin as a pass/fail list: LP burnt or locked, mint off, freeze off,
age 15 min+, liquidity $20K+, market cap $100K-$1M, top 10 under 30% (pools excluded), dev under 5%, insiders/bundlers
under 10%. Smart money is shown as not checked. Engine: /workspace/tools/ape-check. Reached through guided_tools.py.
Seed phrases and private keys are refused before any network call, never echoed or logged, and deleted when possible.
Read-only. Config: config.json -> "ape_check": {"mode": "off|admins|public", "user_cooldown_seconds": 15, "rules": {...}}.
"""
import json
import os
import re
import sys

import dm_waiting
import guided_base as GB

HERE = os.path.dirname(os.path.abspath(__file__))
AC_DIR = os.environ.get("APE_CHECK_DIR") or "/workspace/tools/ape-check"
# P6-L2: in a review bundle the engine sits in ../tools/ape-check next to telegram/; use it only when the
# deployed /workspace/tools copy is missing, so the live bot keeps using /workspace/tools.
if not os.environ.get("APE_CHECK_DIR") and not os.path.isdir(AC_DIR):
    _bundled = os.path.join(os.path.dirname(HERE), "tools", "ape-check")
    if os.path.isdir(_bundled):
        AC_DIR = _bundled
if AC_DIR not in sys.path:
    sys.path.insert(0, AC_DIR)
from apecheck import core as C  # noqa: E402
from apecheck import render as R  # noqa: E402

KEY = "apecheck"
CFG_PATH = os.path.join(HERE, "config.json")
DEFAULTS = {"mode": "off", "user_cooldown_seconds": 15}
MOD_EXEMPT = True   # a group command with exactly one address / explorer link skips link moderation (guided_tools)
COMMANDS = ("apecheck",)
MENU_BUTTON = {"text": "\U0001F4CB Ape Checklist (before you buy)", "callback_data": "apecheck:open"}
TRANSPORT = None   # tests replace the RugCheck / DexScreener transport
SYNC = False
JOBS = GB.Jobs(max_running=2, max_waiting=4)
COOL = GB.Cooldown()
LOG_CMD_RE = GB.cmd_re(COMMANDS)


def cfg():
    c = dict(DEFAULTS)
    try:
        with open(CFG_PATH, encoding="utf-8") as f:
            c.update(json.load(f).get("ape_check") or {})
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("ape_check config read failed: %s\n" % type(e).__name__)
    return c


def mode():
    return str(cfg().get("mode", "off")).lower()


def is_on():
    return mode() == "public"


def handles(cmd):
    return cmd in COMMANDS and mode() in ("admins", "public")


def prompt_text():
    return R.prompt()


def is_secret(text):
    return C.parse(text)[0] == "secret"


_ANY_CMD_RE = re.compile(r"^\s*/(?:%s)(?:@\w+)?(?![A-Za-z0-9_])" % "|".join(COMMANDS), re.I)


def redact_for_log(text):
    """review #6: the same command forms the bot accepts (/apecheck,<x> and /apecheck:<x> too); any secret is redacted."""
    s = str(text or "")
    m = _ANY_CMD_RE.match(s)
    if not m:
        return None
    rest = s[m.end():]
    if is_secret(rest) or is_secret(rest.lstrip(" ,:;=-|")):
        return s[:m.end()].strip() + " [redacted potential secret]"
    return s


def _rule_log(B):
    def log(name, why):
        try:
            B.log("ape_check_bad_rule", rule=str(name)[:40], reason=why)
        except Exception as e:  # noqa: BLE001
            sys.stderr.write("ape_check: rule log failed: %s\n" % type(e).__name__)
    return log


def build(rest):
    """Return (text, secret_refused). Used by tests and the CLI; the bot path is run()."""
    kind, addr = C.parse(rest)
    if kind == "secret":
        return R.blocked(), True
    if kind == "empty":
        return R.usage(), False
    if kind == "ticker":
        return R.ticker(), False
    if kind != "address":
        return R.invalid(), False
    return R.render(C.check(addr, TRANSPORT, rules=cfg().get("rules") or None)), False


def _work(B, msg, addr, private):
    try:
        text = R.render(C.check(addr, TRANSPORT, rules=cfg().get("rules") or None, log=_rule_log(B)))
    except Exception as e:  # noqa: BLE001
        B.log("ape_check_error", error=B.redact(type(e).__name__))
        text = "\U0001F4CB Couldn't run Ape Checklist right now. Please try again shortly. " + R.NFA
    if len(text.encode("utf-16-le")) // 2 > 4000:
        text = text[:3600].rsplit("\n", 1)[0] + "\n(Shortened.)\n\n" + R.NFA
    GB.send(B, msg, text, private, "command:/apecheck")


def run(B, msg, rest, private):
    m = mode()
    if m not in ("admins", "public") or (m == "admins" and not B.is_privileged(msg)):   # unknown mode = off
        return False
    kind, addr = C.parse(rest)
    if kind == "secret":
        GB.delete(B, msg, private, "ape_check_secret_paste")
        B.log("ape_check_secret_refused", private=private)
        GB.send(B, msg, R.blocked(), private, "command:/apecheck", reply=False)
        return True
    uid = (msg.get("from") or {}).get("id")
    if kind != "address":
        if not COOL.hit("bad:%s" % uid, 5):
            GB.send(B, msg, {"empty": R.usage(cfg().get("rules") or None), "ticker": R.ticker()}.get(kind, R.invalid()), private, "command:/apecheck")
        return True
    if COOL.hit("u:%s" % uid, float(cfg().get("user_cooldown_seconds", 15))) and not B.is_privileged(msg):
        if private:
            dm_waiting.restore(uid, KEY, 600)
        GB.send(B, msg, "\U0001F4CB One check at a time, please. Try again in a few seconds.", private, "ape_check_cooldown")
        return True
    if not JOBS.try_start(_work, (B, msg, addr, private), sync=SYNC):
        if private:
            dm_waiting.restore(uid, KEY)   # review #12: a busy queue keeps the consumed prompt
        GB.send(B, msg, "\U0001F4CB Ape Checklist is busy right now. Please try again in a minute.", private, "ape_check_busy")
    return True


if __name__ == "__main__":
    print(build(" ".join(sys.argv[1:]))[0])
