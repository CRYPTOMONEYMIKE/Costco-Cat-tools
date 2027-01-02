#!/usr/bin/env python3
"""/feemeter Fee Meter for the Costco Cat group (Dec 25 2026).

Upgrades the old /feemeter web-link shortcut into a full in-chat tool. Runs Fee Meter (/workspace/tools/fee-meter,
package fmeter): compares what swaps really cost on Jupiter Direct, Phantom, MetaMask, Solana trading bots and a custom
venue (platform fee, priority fee, Jito tip, slippage, base network fee), with round-trip cost, break-even gain,
monthly / annual burn and savings vs the recommended route. Ported from the Fee Meter web v2 that Kepler #2 marked
APPROVED / Ready to ship on Dec 23 2026, keeping its fixes (Fees >= trade label, zero-trade tie-break, Custom only
recommended when selected, singular "1 time a day", Solana-chain SOL price preference, 7 s quote timeout).

The web app stays available as an optional URL button under each reply.
/fees is NOT used: it is the existing SOL & ETH gas / pump.fun creator fee command.

Seed phrases (incl. numbered, 13-word, leading prose and prefixed), private keys (incl. 64-hex / 0x 32-byte seeds),
keypair files (incl. quoted numbers) and PEM/xprv/nsec1 secrets are refused before any network call, never echoed or
logged (recent.jsonl / queue via redact_for_log), and the pasted message is deleted when possible.
Label-safe text: no @ mentions, no links in the text.
Config: config.json -> "fee_meter": {"mode": "off|admins|public", "user_cooldown_seconds": 10}. Edit live, no restart.
While mode is off (or admins-only for a non-admin) /feemeter falls back to the old web-link shortcut.
"""
import json
import os
import re
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
FM_DIR = os.environ.get("FEE_METER_DIR") or "/workspace/tools/fee-meter"
if FM_DIR not in sys.path:
    sys.path.insert(0, FM_DIR)
from fmeter import render as R  # noqa: E402
from fmeter import solprice  # noqa: E402
from fmeter.check import run  # noqa: E402
from fmeter.parse import parse  # noqa: E402

CFG_PATH = os.path.join(HERE, "config.json")
DEFAULTS = {"mode": "off", "user_cooldown_seconds": 10}
COMMANDS = ("feemeter",)
MENU_BUTTON = {"text": "\U0001F4B8 Fee Meter in chat (/feemeter)", "callback_data": "feemeter:how"}
WEB_BUTTON = {"text": "\U0001F310 Open Fee Meter web app", "url": R.WEB_URL}
TRANSPORT = None      # tests replace the DexScreener GET transport
SYNC = False          # tests set True to run inline
_cool = {}
_lock = threading.Lock()


def cfg():
    c = dict(DEFAULTS)
    try:
        with open(CFG_PATH, encoding="utf-8") as f:
            c.update(json.load(f).get("fee_meter") or {})
    except Exception as e:
        sys.stderr.write("fee_meter config read failed: %s\n" % type(e).__name__)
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


LOG_CMD_RE = re.compile(r"(?i)^\s*/feemeter(?:@\w+)?(?:\s|$)")


def is_secret(rest):
    rest = (rest or "").strip()
    if not rest:
        return False
    return parse(rest[:20000])["kind"] == "secret"


def redact_for_log(text):
    """Return a redacted copy of a '/feemeter <secret>' line for recent.jsonl / the queue, or None if not ours."""
    s = str(text or "")
    m = LOG_CMD_RE.match(s)
    if not m:
        return None
    if is_secret(s[m.end():]):
        return s[:m.end()].strip() + " [redacted potential secret]"
    return s


def usage_text():
    return R.usage()


def build(rest):
    """Return (text, secret_refused)."""
    rest = (rest or "").strip()
    if is_secret(rest):
        # Refuse secrets before anything else (no network call).
        return R.refusal_text(parse(rest[:20000])["message"]), True
    text, secret, _ = run(rest[:4000], transport=TRANSPORT or solprice.http_get_json)
    if len(text.encode("utf-16-le")) // 2 > 4096:
        text = text[:3800].rsplit("\n", 1)[0] + "\n\n(Shortened.) " + R.NFA
    return text, secret


def _markup():
    return {"inline_keyboard": [[dict(WEB_BUTTON)]]}


def _work(B, msg, cmd, rest, tid):
    secret = False
    try:
        text, secret = build(rest)
    except Exception as e:
        # Log only the error type: the pasted text may be sensitive and is never logged.
        B.log("fee_meter_error", error=B.redact(type(e).__name__))
        text = "\U0001F4B8 Couldn't run Fee Meter right now. Please try again shortly. " + R.NFA
    if secret:
        try:
            if not getattr(B, "DRY_RUN", False):
                B.act("deleteMessage", "feemeter_secret_paste", chat_id=B.CHAT_ID, message_id=int(msg.get("message_id")))
            else:
                B.log("WOULD_deleteMessage", why="feemeter_secret_paste", message_id=msg.get("message_id"))
        except Exception:
            sys.stderr.write("fee_meter: could not delete secret paste\n")
        B.log("fee_meter_secret_refused", cmd=cmd)
    B.send(text, "command:/%s" % cmd, reply_to=None if secret else msg.get("message_id"), thread=tid,
           reply_markup=None if secret else _markup())


def on_command(B, st, msg, cmd, rest):
    """Returns False while mode is off (or admins-only for a non-admin) so /feemeter falls back to the web shortcut."""
    m = mode()
    if m == "off" or (m == "admins" and not B.is_privileged(msg)):
        return False
    uid = (msg.get("from") or {}).get("id") or 0
    # A pasted secret is answered with STOP right away, even during the per-user gap, so the member is warned.
    if not is_secret(rest):
        if _cooldown("user:%s" % uid, float(cfg().get("user_cooldown_seconds", 10))) and not B.is_privileged(msg):
            B.log("command_cooldown", cmd=cmd, key="fee_meter")
            return True
    tid = B.msg_thread(msg)
    if SYNC:
        _work(B, msg, cmd, rest, tid)
    else:
        threading.Thread(target=_work, args=(B, msg, cmd, rest, tid), daemon=True).start()
    return True


def on_menu_callback(B, cb):
    """Tap on the /tools menu 'Fee Meter in chat' button: answer the tap and post how to use it in the same topic."""
    try:
        B.act("answerCallbackQuery", "feemeter_menu_ack", callback_query_id=cb.get("id"),
              text="Type /feemeter, or /feemeter small-bag for an example")
    except Exception:
        sys.stderr.write("fee_meter: could not answer menu tap\n")
    m = mode()
    if m == "off" or (m == "admins" and not B.is_privileged({"from": cb.get("from") or {}})):
        return False
    uid = (cb.get("from") or {}).get("id") or 0
    if _cooldown("menu:%s" % uid, 20):
        return True
    msg = cb.get("message") or {}
    tid = B.msg_thread(msg) if msg else None
    markup = {"inline_keyboard": [[{"text": "\U0001F4CB Copy /feemeter ", "copy_text": {"text": "/feemeter "}}],
                                  [dict(WEB_BUTTON)]]}
    B.send(usage_text(), "command:/feemeter:menu", reply_to=msg.get("message_id"), thread=tid, reply_markup=markup)
    return True


if __name__ == "__main__":
    print(build(" ".join(sys.argv[1:]))[0])
