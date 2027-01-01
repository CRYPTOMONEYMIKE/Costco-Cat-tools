#!/usr/bin/env python3
"""/ledger <handle>, /receipts <mint|$TICKER> and /leaderboard for the Costco Cat group (Phase 1 Dec 24 2026, /leaderboard Phase 2).

Reads the Costco Cat Receipts Ledger (/workspace/tools/receipts-ledger/data/receipts_ledger.db) READ-ONLY and replies
in the same topic. /caller stays the existing live X caller lookup (caller_lookup.py); /ledger is the saved scorecard.
  /ledger handle         caller scorecard: logged calls, crash rate, post-crash claims, coordinated-push flags, risk score
  /scorecard handle      alias of /ledger
  /receipts $TICKER|CA   token receipts: crash timeline, callers (first post each), coordinated pushes
Label-safe: callers named without @, CAs truncated, no buy/DEX links, NFA footer (enforced again in rledger.fmt.safe).
Config: config.json -> "receipts_ledger": {"mode": "off|admins|public", "user_cooldown_seconds": 20}. Edit live, no restart.
"""
import json
import os
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
LEDGER_DIR = os.environ.get("RECEIPTS_LEDGER_DIR") or "/workspace/tools/receipts-ledger"
if LEDGER_DIR not in sys.path:
    sys.path.insert(0, LEDGER_DIR)
from rledger import db as RD  # noqa: E402
from rledger import fmt as RF  # noqa: E402
from rledger import query as RQ  # noqa: E402

CFG_PATH = os.path.join(HERE, "config.json")
DB_PATH = os.environ.get("RECEIPTS_LEDGER_DB") or os.path.join(LEDGER_DIR, "data", "receipts_ledger.db")
DEFAULTS = {"mode": "off", "user_cooldown_seconds": 20}
COMMANDS = ("ledger", "scorecard", "receipts", "leaderboard")
MENU_BUTTON = {"text": "\U0001F9FE Caller & Token Receipts (/ledger /receipts)", "callback_data": "ledger:how"}
SYNC = False          # tests set True to run inline
_cool = {}
_lock = threading.Lock()


def cfg():
    c = dict(DEFAULTS)
    try:
        with open(CFG_PATH, encoding="utf-8") as f:
            c.update(json.load(f).get("receipts_ledger") or {})
    except Exception as e:
        sys.stderr.write("receipts_ledger config read failed: %s\n" % type(e).__name__)
    return c


def mode():
    return str(cfg().get("mode", "off")).lower()


def is_on():
    """True while the ledger is public (the /tools menu shows its button only then)."""
    return mode() == "public" and os.path.exists(DB_PATH)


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
    return ("\U0001F9FE COSTCO CAT RECEIPTS LEDGER\n\n"
            "\u2022 /ledger handle  (example: /ledger SomeCaller)\n   A caller's logged calls, how many of those tokens crashed, "
            "gain claims posted after a crash, and coordinated-push flags.\n\n"
            "\u2022 /receipts $TICKER  or  /receipts <contract address>\n   A token's crash timeline and every logged account that pushed it.\n\n"
            "\u2022 /leaderboard\n   Highest-risk callers: /leaderboard risk. Worst crash rates: /leaderboard crashes. Bare /leaderboard stays the paper-trading board.\n\n"
            + RF.NFA)


def build(cmd, rest, db_path=None):
    arg = (rest or "").split()
    arg = arg[0] if arg else ""
    conn = RD.connect(db_path or DB_PATH, readonly=True)
    try:
        if cmd == "leaderboard":
            kind = arg.lower() if arg.lower() in ("risk", "crashes", "postcrash", "active") else "risk"
            title = "Worst crash rates in the ledger" if kind == "crashes" else "Highest-risk callers in the ledger"
            rows = RQ.get_top_risk_callers(conn, 10, 2) if kind == "risk" else RQ.leaderboard(conn, kind, 10, 2)
            return RF.leaderboard_text(rows, title=title)
        if not arg:
            return usage_text()
        if cmd == "receipts":
            return RF.receipts_card(RQ.receipts(conn, arg))
        return RF.caller_card(RQ.caller(conn, arg))
    finally:
        conn.close()


def _work(B, msg, cmd, rest, tid):
    try:
        text = build(cmd, rest)
    except FileNotFoundError:
        text = "\U0001F9FE The receipts ledger is updating. Please try again in a few minutes. " + RF.NFA
    except Exception as e:
        B.log("receipts_ledger_error", error=B.redact("%s: %s" % (type(e).__name__, e)))
        text = "\U0001F9FE Couldn't read the receipts ledger right now. Please try again shortly. " + RF.NFA
    B.send(text, "command:/%s" % cmd, reply_to=msg.get("message_id"), thread=tid)


LB_KINDS = ("risk", "crashes", "postcrash", "active", "callers", "receipts")


def on_command(B, st, msg, cmd, rest):
    """Returns False while mode is off (or admins-only for a non-admin) so the bot treats it as an unknown command.

    Bare /leaderboard stays the existing paper-trading leaderboard (features.py). The receipts board answers
    /leaderboard risk|crashes|postcrash|active|callers|receipts.
    """
    if cmd == "leaderboard":
        arg = ((rest or "").split() or [""])[0].lower()
        if arg not in LB_KINDS:
            return False
    m = mode()
    if m == "off" or (m == "admins" and not B.is_privileged(msg)):
        return False
    uid = (msg.get("from") or {}).get("id") or 0
    if _cooldown("user:%s" % uid, float(cfg().get("user_cooldown_seconds", 20))) and not B.is_privileged(msg):
        B.log("command_cooldown", cmd=cmd, key="receipts_ledger")
        return True
    tid = B.msg_thread(msg)
    if SYNC:
        _work(B, msg, cmd, rest, tid)
    else:
        threading.Thread(target=_work, args=(B, msg, cmd, rest, tid), daemon=True).start()
    return True


def on_menu_callback(B, cb):
    """Tap on the /tools menu 'Caller & Token Receipts' button: answer the tap and post how to use it in the same topic."""
    try:
        B.act("answerCallbackQuery", "ledger_menu_ack", callback_query_id=cb.get("id"),
              text="Type /ledger handle or /receipts $TICKER")
    except Exception:
        sys.stderr.write("receipts_ledger: could not answer menu tap\n")
    m = mode()
    if m == "off" or (m == "admins" and not B.is_privileged({"from": cb.get("from") or {}})):
        return False
    uid = (cb.get("from") or {}).get("id") or 0
    if _cooldown("menu:%s" % uid, 20):
        return True
    msg = cb.get("message") or {}
    tid = B.msg_thread(msg) if msg else None
    markup = {"inline_keyboard": [[{"text": "\U0001F4CB Copy /ledger ", "copy_text": {"text": "/ledger "}},
                                   {"text": "\U0001F4CB Copy /receipts $", "copy_text": {"text": "/receipts $"}}]]}
    B.send(usage_text(), "command:/ledger:menu", reply_to=msg.get("message_id"), thread=tid, reply_markup=markup)
    return True


if __name__ == "__main__":
    a = sys.argv[1:]
    if len(a) >= 2 and a[0] in COMMANDS:
        print(build(a[0], " ".join(a[1:])))
    else:
        print("usage: receipts_ledger_tg.py ledger HANDLE | receipts QUERY | leaderboard [crashes]")
