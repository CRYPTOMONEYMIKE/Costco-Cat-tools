#!/usr/bin/env python3
"""/program <program id> (aliases /programguard, /pguard) for the Costco Cat group (Dec 25 2026).

Runs Program Guard (/workspace/tools/program-guard): "Who can change this app?" Reads a PUBLIC Solana Program ID
with read-only public RPC (getAccountInfo, getBlockTime) and says whether the program is frozen forever (Immutable),
still upgradeable by a program-controlled admin (multisig / governance / off-curve PDA), or still upgradeable by one
wallet (caution). Also explains when the pasted address is a wallet, token mint, or token account instead.
Ported from the Program Upgrade Guard web v2 that Kepler #2 APPROVED on Dec 23 2026, with all 5 v1 review items.

Public Program ID only: seed phrases, private keys (incl. 64-hex / 0x 32-byte seeds), keypair files and
PEM/xprv/nsec1 secrets are refused before any network call, never echoed or logged, and the pasted message is
deleted when possible. Label-safe: no @ mentions, no links.
Config: config.json -> "program_guard": {"mode": "off|admins|public", "user_cooldown_seconds": 20}. Edit live, no restart.
"""
import json
import os
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
PG_DIR = os.environ.get("PROGRAM_GUARD_DIR") or "/workspace/tools/program-guard"
if PG_DIR not in sys.path:
    sys.path.insert(0, PG_DIR)
from pg import fmt as FMT  # noqa: E402
from pg.analyze import analyze_program  # noqa: E402
from pg.guard import inspect_program_input  # noqa: E402
from pg.rpc import SolanaRpcClient  # noqa: E402

CFG_PATH = os.path.join(HERE, "config.json")
DEFAULTS = {"mode": "off", "user_cooldown_seconds": 20}
COMMANDS = ("program", "programguard", "pguard")
MENU_BUTTON = {"text": "\U0001F6E1\uFE0F Program Guard (/program)", "callback_data": "pguard:how"}
SYNC = False          # tests set True to run inline
MAX_CONCURRENT_CHECKS = 4
RPC_FACTORY = SolanaRpcClient   # tests swap in a fake
_cool = {}
_lock = threading.Lock()
_checks = threading.BoundedSemaphore(MAX_CONCURRENT_CHECKS)


def cfg():
    c = dict(DEFAULTS)
    try:
        with open(CFG_PATH, encoding="utf-8") as f:
            c.update(json.load(f).get("program_guard") or {})
    except Exception as e:
        sys.stderr.write("program_guard config read failed: %s\n" % type(e).__name__)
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
    if not rest:
        return usage_text(), False
    g = inspect_program_input(rest[:4000])
    if not g["ok"] and g["refused_private"]:
        # Refuse secrets before anything else (no semaphore wait, no network call).
        return FMT.render({"ok": False, "verdict": "secret-blocked", "title": "Secret blocked",
                           "kidSummary": g["reason"]}), True
    if not _checks.acquire(timeout=60):
        return ("\U0001F6E1\uFE0F Program Guard is busy with other checks right now. Please try again in a minute. "
                + FMT.NFA), False
    try:
        res = analyze_program(rest[:4000], RPC_FACTORY())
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
        B.log("program_guard_error", error=B.redact(type(e).__name__))
        text = "\U0001F6E1\uFE0F Couldn't run Program Guard right now. Please try again shortly. " + FMT.NFA
    if secret:
        # A seed phrase / private key was pasted after /program: remove it from the group if we can. Never quote it.
        try:
            if not getattr(B, "DRY_RUN", False):
                B.act("deleteMessage", "pguard_secret_paste", chat_id=B.CHAT_ID, message_id=int(msg.get("message_id")))
            else:
                B.log("WOULD_deleteMessage", why="pguard_secret_paste", message_id=msg.get("message_id"))
        except Exception:
            sys.stderr.write("program_guard: could not delete secret paste\n")
        B.log("program_guard_secret_refused", cmd=cmd)
    B.send(text, "command:/%s" % cmd, reply_to=None if secret else msg.get("message_id"), thread=tid)


def on_command(B, st, msg, cmd, rest):
    """Returns False while mode is off (or admins-only for a non-admin) so the bot treats it as an unknown command."""
    m = mode()
    if m == "off" or (m == "admins" and not B.is_privileged(msg)):
        return False
    uid = (msg.get("from") or {}).get("id") or 0
    if _cooldown("user:%s" % uid, float(cfg().get("user_cooldown_seconds", 20))) and not B.is_privileged(msg):
        B.log("command_cooldown", cmd=cmd, key="program_guard")
        return True
    tid = B.msg_thread(msg)
    if SYNC:
        _work(B, msg, cmd, rest, tid)
    else:
        threading.Thread(target=_work, args=(B, msg, cmd, rest, tid), daemon=True).start()
    return True


def on_menu_callback(B, cb):
    """Tap on the /tools menu 'Program Guard' button: answer the tap and post how to use it in the same topic."""
    try:
        B.act("answerCallbackQuery", "pguard_menu_ack", callback_query_id=cb.get("id"),
              text="Type /program then a public Program ID")
    except Exception:
        sys.stderr.write("program_guard: could not answer menu tap\n")
    m = mode()
    if m == "off" or (m == "admins" and not B.is_privileged({"from": cb.get("from") or {}})):
        return False
    uid = (cb.get("from") or {}).get("id") or 0
    if _cooldown("menu:%s" % uid, 20):
        return True
    msg = cb.get("message") or {}
    tid = B.msg_thread(msg) if msg else None
    markup = {"inline_keyboard": [[{"text": "\U0001F4CB Copy /program ", "copy_text": {"text": "/program "}}]]}
    B.send(usage_text(), "command:/program:menu", reply_to=msg.get("message_id"), thread=tid, reply_markup=markup)
    return True


if __name__ == "__main__":
    print(build(" ".join(sys.argv[1:]))[0])
