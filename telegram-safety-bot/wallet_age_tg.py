#!/usr/bin/env python3
"""/walletage (alias /whofunded) Wallet Age & Funder Check for the Costco Cat group (Dec 29 2026, v2). Free for everyone.

Paste any PUBLIC Solana wallet: its age and transaction count, who first sent it SOL, what that funder is (exchange from a
public seed list, older wallet, or fresh throwaway) and whether the funder recently sent SOL to many other wallets.
Engine: /workspace/tools/wallet-age (walletage.core / walletage.render). Reached through guided_tools.py.
Seed phrases and private keys are refused before any network call, never echoed or logged, and deleted when possible.
Read-only. Config: config.json -> "wallet_age": {"mode": "off|admins|public", "user_cooldown_seconds": 20}. Edit live.
"""
import json
import os
import sys
import time

import dm_waiting
import guided_base as GB

HERE = os.path.dirname(os.path.abspath(__file__))
WA_DIR = os.environ.get("WALLET_AGE_DIR") or "/workspace/tools/wallet-age"
# P6-L2: in a review bundle the engine sits in ../tools/wallet-age next to telegram/; use it only when the
# deployed /workspace/tools copy is missing, so the live bot keeps using /workspace/tools.
if not os.environ.get("WALLET_AGE_DIR") and not os.path.isdir(WA_DIR):
    _bundled = os.path.join(os.path.dirname(HERE), "tools", "wallet-age")
    if os.path.isdir(_bundled):
        WA_DIR = _bundled
if WA_DIR not in sys.path:
    sys.path.insert(0, WA_DIR)
from walletage import core as C  # noqa: E402
from walletage import render as R  # noqa: E402

KEY = "walletage"
CFG_PATH = os.path.join(HERE, "config.json")
DEFAULTS = {"mode": "off", "user_cooldown_seconds": 20}
MOD_EXEMPT = True   # a group command with exactly one address / explorer link skips link moderation (guided_tools)
COMMANDS = ("walletage", "whofunded")
MENU_BUTTON = {"text": "\U0001F9EC Wallet Age & Who Funded It", "callback_data": "walletage:open"}
TRANSPORT = None   # tests replace the Solana RPC transport
SYNC = False       # tests run inline
JOBS = GB.Jobs(max_running=2, max_waiting=4)
COOL = GB.Cooldown()
LOG_CMD_RE = GB.cmd_re(COMMANDS)


def cfg():
    c = dict(DEFAULTS)
    try:
        with open(CFG_PATH, encoding="utf-8") as f:
            c.update(json.load(f).get("wallet_age") or {})
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("wallet_age config read failed: %s\n" % type(e).__name__)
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
    return C.classify_input(text)[0] == "secret"


def redact_for_log(text):
    """None unless the text is one of our commands; secrets after the command (any separator) are redacted."""
    s = str(text or "")
    m = LOG_CMD_RE.match(s)
    if not m:
        return None
    if is_secret(s[m.end():]):
        return s[:m.end()].strip() + " [redacted potential secret]"
    return s


def _work(B, msg, wallet, private, queued_at=None):
    # review #8: time spent waiting in the queue counts against the check's deadline
    left = C.DEADLINE_SECONDS - (time.monotonic() - queued_at if queued_at is not None else 0.0)
    if left < 8:
        GB.send(B, msg, R.ICON + " Wallet Age Check was too busy to get to that in time. Please try again in a minute.",
                private, "wallet_age_busy")
        return
    try:
        text = R.render(C.check(wallet, TRANSPORT, deadline=left))
    except Exception as e:  # noqa: BLE001
        B.log("wallet_age_error", error=B.redact(type(e).__name__))
        text = R.ICON + " Couldn't run Wallet Age Check right now. Please try again shortly. " + R.NFA
    GB.send(B, msg, text, private, "command:/walletage")


def run(B, msg, rest, private):
    m = mode()
    if m not in ("admins", "public") or (m == "admins" and not B.is_privileged(msg)):   # unknown mode = off
        return False
    kind, wallet = C.classify_input(rest)
    if kind == "secret":
        GB.delete(B, msg, private, "wallet_age_secret_paste")
        B.log("wallet_age_secret_refused", private=private)
        GB.send(B, msg, R.blocked(), private, "command:/walletage", reply=False)
        return True
    uid = (msg.get("from") or {}).get("id")
    if kind == "empty":
        GB.send(B, msg, R.usage(), private, "command:/walletage")
        return True
    if kind != "wallet":
        if not COOL.hit("bad:%s" % uid, 5):
            GB.send(B, msg, R.invalid(kind), private, "command:/walletage")
        return True
    if COOL.hit("u:%s" % uid, float(cfg().get("user_cooldown_seconds", 20))) and not B.is_privileged(msg):
        if private:
            dm_waiting.restore(uid, KEY, 600)   # the guided prompt was consumed; keep it so the user can resend
        GB.send(B, msg, R.ICON + " One check at a time, please. Try again in a few seconds.", private, "wallet_age_cooldown")
        return True
    if not JOBS.try_start(_work, (B, msg, wallet, private, time.monotonic()), sync=SYNC):
        if private:
            dm_waiting.restore(uid, KEY)   # review #12: a busy queue keeps the consumed prompt
        GB.send(B, msg, R.ICON + " Wallet Age Check is busy right now. Please try again in a minute.", private, "wallet_age_busy")
        return True
    if private and not SYNC:
        GB.send(B, msg, R.ICON + " Checking that wallet's history. This takes about 20 seconds\u2026", True, "wallet_age_wait")
    return True


if __name__ == "__main__":
    print(R.render(C.check(" ".join(sys.argv[1:]).strip())))
