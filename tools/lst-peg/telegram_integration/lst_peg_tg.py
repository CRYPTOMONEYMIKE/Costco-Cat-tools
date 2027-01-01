#!/usr/bin/env python3
"""/lst [ticker or mint] (alias /lstpeg) for the Costco Cat group (Dec 25 2026).

Runs LST Peg (/workspace/tools/lst-peg): compares a Solana liquid staking token's live market price (Jupiter) with
the SOL it can actually redeem on-chain (SPL Stake Pool total_lamports / pool_token_supply, or Marinade msol_price),
gives a plain-English peg verdict (Healthy, Slight Discount/Premium, Depeg Warning, Trading Above Fair Value), and
optionally a Sell Now vs Unstake comparison for an amount ("/lst JitoSOL 10"). "/lst" alone shows all curated LSTs.
Ported from the LST Depeg & Exit Check web v1 that Kepler #2 APPROVED on Dec 23 2026, with its optional notes handled.

Public ticker / mint / stake pool address only: seed phrases (incl. numbered and leading prose), private keys (incl.
64-hex / 0x 32-byte seeds), keypair files and PEM/xprv/nsec1 secrets are refused before any network call, never echoed
or logged, and the pasted message is deleted when possible. Label-safe: no @ mentions, no links.
Config: config.json -> "lst_peg": {"mode": "off|admins|public", "user_cooldown_seconds": 20}. Edit live, no restart.
"""
import json
import os
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
LP_DIR = os.environ.get("LST_PEG_DIR") or "/workspace/tools/lst-peg"
if LP_DIR not in sys.path:
    sys.path.insert(0, LP_DIR)
from lp import fmt as FMT  # noqa: E402
from lp.guard import inspect_lst_input  # noqa: E402
from lp.inspect import run_check  # noqa: E402
from lp.net import LstClient  # noqa: E402

CFG_PATH = os.path.join(HERE, "config.json")
DEFAULTS = {"mode": "off", "user_cooldown_seconds": 20}
COMMANDS = ("lst", "lstpeg")
MENU_BUTTON = {"text": "\U0001F4C8 LST Peg Check (/lst)", "callback_data": "lstpeg:how"}
SYNC = False          # tests set True to run inline
MAX_CONCURRENT_CHECKS = 4
CLIENT_FACTORY = LstClient   # tests swap in a fake
_cool = {}
_lock = threading.Lock()
_checks = threading.BoundedSemaphore(MAX_CONCURRENT_CHECKS)


def cfg():
    c = dict(DEFAULTS)
    try:
        with open(CFG_PATH, encoding="utf-8") as f:
            c.update(json.load(f).get("lst_peg") or {})
    except Exception as e:
        sys.stderr.write("lst_peg config read failed: %s\n" % type(e).__name__)
    return c


def mode():
    return str(cfg().get("mode", "off")).lower()


def is_on():
    """True while the tool is public (the /tools menu shows its button only then)."""
    return mode() == "public"


def handles(cmd):
    return cmd in COMMANDS


def _cooldown(key, seconds):
    now = time.time()
    with _lock:
        if now - _cool.get(key, 0) < seconds:
            return True
        _cool[key] = now
        if len(_cool) > 5000:
            for k in sorted(_cool, key=_cool.get)[:2500]:
                _cool.pop(k, None)
    return False


def usage_text():
    return FMT.usage()


def build(rest):
    """Return (text, secret_refused). Each call has its own result; nothing is shared between requests."""
    rest = (rest or "").strip()
    if rest:
        g = inspect_lst_input(rest[:4000])
        if not g["ok"] and g["refused_private"]:
            # Refuse secrets before anything else (no semaphore wait, no network call).
            return FMT.render({"ok": False, "verdict": "secret-blocked", "reason": g["reason"]}), True
    if not _checks.acquire(timeout=60):
        return ("\U0001F4C8 LST Peg Check is busy with other checks right now. Please try again in a minute. "
                + FMT.NFA), False
    try:
        res = run_check(rest[:4000], CLIENT_FACTORY())
    finally:
        _checks.release()
    text = FMT.render(res)
    return (text[:4000] if len(text) > 4096 else text), res.get("verdict") == "secret-blocked"


def _work(B, msg, cmd, rest, tid):
    secret = False
    try:
        text, secret = build(rest)
    except Exception as e:
        # Log only the error type: the pasted text may be sensitive and is never logged.
        B.log("lst_peg_error", error=B.redact(type(e).__name__))
        text = "\U0001F4C8 Couldn't run LST Peg Check right now. Please try again shortly. " + FMT.NFA
    if secret:
        # A seed phrase / private key was pasted after /lst: remove it from the group if we can. Never quote it.
        try:
            if not getattr(B, "DRY_RUN", False):
                B.act("deleteMessage", "lstpeg_secret_paste", chat_id=B.CHAT_ID, message_id=int(msg.get("message_id")))
            else:
                B.log("WOULD_deleteMessage", why="lstpeg_secret_paste", message_id=msg.get("message_id"))
        except Exception:
            sys.stderr.write("lst_peg: could not delete secret paste\n")
        B.log("lst_peg_secret_refused", cmd=cmd)
    B.send(text, "command:/%s" % cmd, reply_to=None if secret else msg.get("message_id"), thread=tid)


def on_command(B, st, msg, cmd, rest):
    """Returns False while mode is off (or admins-only for a non-admin) so the bot treats it as an unknown command."""
    m = mode()
    if m == "off" or (m == "admins" and not B.is_privileged(msg)):
        return False
    uid = (msg.get("from") or {}).get("id") or 0
    if _cooldown("user:%s" % uid, float(cfg().get("user_cooldown_seconds", 20))) and not B.is_privileged(msg):
        B.log("command_cooldown", cmd=cmd, key="lst_peg")
        return True
    tid = B.msg_thread(msg)
    if SYNC:
        _work(B, msg, cmd, rest, tid)
    else:
        threading.Thread(target=_work, args=(B, msg, cmd, rest, tid), daemon=True).start()
    return True


def on_menu_callback(B, cb):
    """Tap on the /tools menu 'LST Peg Check' button: answer the tap and post how to use it in the same topic."""
    try:
        B.act("answerCallbackQuery", "lstpeg_menu_ack", callback_query_id=cb.get("id"),
              text="Type /lst, or /lst then a ticker like JitoSOL")
    except Exception:
        sys.stderr.write("lst_peg: could not answer menu tap\n")
    m = mode()
    if m == "off" or (m == "admins" and not B.is_privileged({"from": cb.get("from") or {}})):
        return False
    uid = (cb.get("from") or {}).get("id") or 0
    if _cooldown("menu:%s" % uid, 20):
        return True
    msg = cb.get("message") or {}
    tid = B.msg_thread(msg) if msg else None
    markup = {"inline_keyboard": [[{"text": "\U0001F4CB Copy /lst ", "copy_text": {"text": "/lst "}}]]}
    B.send(usage_text(), "command:/lst:menu", reply_to=msg.get("message_id"), thread=tid, reply_markup=markup)
    return True


if __name__ == "__main__":
    print(build(" ".join(sys.argv[1:]))[0])
