#!/usr/bin/env python3
"""/rugsim (alias /rugproof) Rug-Proof Simulator for the Costco Cat group (Dec 25 2026).

Runs Rug-Proof Simulator (/workspace/tools/rug-proof-sim): a 10-mission fictional crypto-safety practice game with
inline A/B/C/D buttons, instant feedback, retry drills, ranks and a certificate badge.
- /rugsim: welcome screen with a Start Mission 1 button.
- /rugsim start | next | retry | restart | share | cert
- /rugsim a|b|c|d (or 1-4): answer the current mission without buttons.
- /rugsim name <display name>: set the name shown on the badge (sanitized, max 24 characters).
No network calls. Never connects a wallet.

Ported from the Costco Cat Rug-Proof Simulator web app v2 with automated parity tests.

Seed phrases (12/24 words), Solana/EVM private keys, WIF keys and JSON keypairs are refused before any logging,
never echoed or logged, and the pasted message is deleted when possible.
Label-safe: no @ mentions and no clickable links in answers. bot.send disables link previews.
Config: config.json -> "rug_proof_sim": {"mode": "off|admins|public", "user_cooldown_seconds": 3}.
Edit live, no restart.
"""
import datetime
import json
import os
import re
import secrets
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
RPS_DIR = os.environ.get("RUG_PROOF_SIM_DIR") or "/workspace/tools/rug-proof-sim"
if RPS_DIR not in sys.path:
    sys.path.insert(0, RPS_DIR)
from rpsim import engine as E  # noqa: E402
from rpsim import render as R  # noqa: E402
from rpsim import secret_guard as SG  # noqa: E402
from rpsim.certificate import render_certificate  # noqa: E402
from rpsim.data import DEFAULT_HANDLE  # noqa: E402
from rpsim.sanitize import sanitize_handle  # noqa: E402
from rpsim.share import format_completion_date  # noqa: E402

CFG_PATH = os.path.join(HERE, "config.json")
STATE_PATH = os.environ.get("RUG_PROOF_SIM_STATE") or os.path.join(HERE, "data", "rug_proof_sim_sessions.json")
DEFAULTS = {"mode": "off", "user_cooldown_seconds": 3}
COMMANDS = ("rugsim", "rugproof")
MENU_BUTTON = {"text": "\U0001F3AE Rug-Proof Sim (/rugsim)", "callback_data": "rugsim:menu"}
SESSION_TTL = 6 * 3600
MAX_SESSIONS = 2000
SYNC = False
_cool = {}
_lock = threading.RLock()
_cache = {"sessions": None}


def cfg():
    c = dict(DEFAULTS)
    try:
        with open(CFG_PATH, encoding="utf-8") as f:
            c.update(json.load(f).get("rug_proof_sim") or {})
    except Exception as e:
        sys.stderr.write("rug_proof_sim config read failed: %s\n" % type(e).__name__)
    return c


def mode():
    return str(cfg().get("mode", "off")).lower()


def is_on():
    return mode() == "public"


def handles(cmd):
    return cmd in COMMANDS


def _allowed(B, msg_like):
    m = mode()
    return not (m == "off" or (m == "admins" and not B.is_privileged(msg_like)))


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


# ---------------------------------------------------------------- sessions
def _load():
    if _cache["sessions"] is None:
        try:
            with open(STATE_PATH, encoding="utf-8") as f:
                data = json.load(f)
            _cache["sessions"] = data if isinstance(data, dict) else {}
        except Exception:  # noqa: BLE001 - missing or broken state starts fresh
            _cache["sessions"] = {}
    return _cache["sessions"]


def _save():
    try:
        os.makedirs(os.path.dirname(STATE_PATH), exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=os.path.dirname(STATE_PATH), prefix=".rps_", suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(_cache["sessions"], f)
        os.replace(tmp, STATE_PATH)
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("rug_proof_sim: could not save sessions: %s\n" % type(e).__name__)


def _prune(sessions):
    now = time.time()
    for k in [k for k, v in sessions.items() if now - float(v.get("t", 0)) > SESSION_TTL]:
        sessions.pop(k, None)
    if len(sessions) > MAX_SESSIONS:
        for k in sorted(sessions, key=lambda k: sessions[k].get("t", 0))[:len(sessions) - MAX_SESSIONS]:
            sessions.pop(k, None)


def get_session(uid):
    with _lock:
        s = _load().get(str(uid))
        if s and time.time() - float(s.get("t", 0)) > SESSION_TTL:
            return None
        return json.loads(json.dumps(s)) if s else None


def put_session(uid, sess):
    with _lock:
        sessions = _load()
        sess["t"] = time.time()
        sessions[str(uid)] = sess
        _prune(sessions)
        _save()


def new_session(old=None):
    return {"state": E.initial_state(), "nonce": secrets.token_hex(3),
            "handle": (old or {}).get("handle") or DEFAULT_HANDLE}


# ---------------------------------------------------------------- secret guard
LOG_CMD_RE = re.compile(r"(?i)^\s*/(?:rugsim|rugproof)(?:@\w+)?(?:\s|$)")


def is_secret(rest):
    rest = (rest or "").strip()
    if not rest:
        return False
    try:
        return SG.is_secret(rest[:20000])
    except Exception:  # noqa: BLE001 - fail closed
        return True


def redact_for_log(text):
    s = str(text or "")
    m = LOG_CMD_RE.match(s)
    if not m:
        return None
    if is_secret(s[m.end():]):
        return s[:m.end()].strip() + " [redacted potential secret]"
    return s


def _delete_secret(B, msg):
    try:
        if not getattr(B, "DRY_RUN", False):
            B.act("deleteMessage", "rugsim_secret_paste", chat_id=B.CHAT_ID, message_id=int(msg.get("message_id")))
        else:
            B.log("WOULD_deleteMessage", why="rugsim_secret_paste", message_id=msg.get("message_id"))
    except Exception:  # noqa: BLE001
        sys.stderr.write("rug_proof_sim: could not delete secret paste\n")


# ---------------------------------------------------------------- views
def _cb(action, uid, nonce, extra=""):
    return "rugsim:%s:%s:%s%s" % (action, uid, nonce, (":" + extra) if extra else "")


def view(sess, uid):
    """Return (text, inline_keyboard) for the session's current screen."""
    st = sess["state"]
    nonce = sess["nonce"]
    screen = st["screen"]
    if screen == "welcome":
        return R.welcome(), [[{"text": "\u25B6\uFE0F Start Mission 1", "callback_data": _cb("s", uid, nonce)}]]
    if screen == "mission":
        m = E.current_mission(st)
        row = [{"text": R.LETTERS[i], "callback_data": _cb("c", uid, nonce, c["id"])}
               for i, c in enumerate(m["choices"])]
        return R.mission_text(st), [row]
    if screen == "feedback":
        last = st["queueIndex"] >= len(st["queue"]) - 1
        label = "\U0001F3C1 See results" if last else "Next mission \u27A1\uFE0F"
        return R.feedback_text(st), [[{"text": label, "callback_data": _cb("n", uid, nonce)}]]
    s = E.summary(st)
    rows = [[{"text": "\U0001F3C5 Certificate badge", "callback_data": _cb("p", uid, nonce)},
             {"text": "\U0001F4E3 Share text", "callback_data": _cb("h", uid, nonce)}]]
    if s["missed"]:
        rows.append([{"text": "\U0001F501 Retry missed missions", "callback_data": _cb("r", uid, nonce)}])
    rows.append([{"text": "\u21A9\uFE0F Restart bootcamp", "callback_data": _cb("x", uid, nonce)}])
    return R.results_text(st, sess.get("handle") or DEFAULT_HANDLE), rows


def _send_view(B, sess, uid, why, reply_to=None, thread=None):
    text, kb = view(sess, uid)
    B.send(text, why, reply_to=reply_to, thread=thread, reply_markup={"inline_keyboard": kb})


def _send_certificate(B, sess, thread=None):
    st = sess["state"]
    s = E.summary(st)
    data = {"handle": sess.get("handle") or DEFAULT_HANDLE, "score": s["score"], "total": s["total"],
            "rank": s["rank"], "completedOn": format_completion_date(datetime.datetime.now(datetime.timezone.utc))}
    png = render_certificate(data)
    fd, path = tempfile.mkstemp(prefix="rugsim_cert_", suffix=".png")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(png)
        B.send_photos([path], "command:/rugsim:cert", caption=R.share_text(st, data["handle"]), thread=thread)
    finally:
        try:
            os.remove(path)
        except OSError:
            pass


def apply_action(sess, action, arg=None, rng=None):
    """Apply a game action to a session. Returns (status, note).
    status: "view" (send current view), "cert", "share", "noop" (note explains why)."""
    st = sess["state"]
    screen = st["screen"]
    if action in ("start", "restart"):
        handle = sess.get("handle")
        sess.update(new_session({"handle": handle}))
        sess["state"] = E.start_run(rng)
        return "view", None
    if action == "choose":
        if screen == "welcome":
            return "noop", "Tap Start Mission 1 first."
        if screen == "feedback":
            return "noop", "Tap Next mission first."
        if screen == "results":
            return "noop", "Bootcamp complete. Tap Retry or Restart."
        m = E.current_mission(st)
        choice_id = arg
        if arg is not None and len(str(arg)) == 1 and str(arg).upper() in R.LETTERS:
            i = R.LETTERS.index(str(arg).upper())
            choice_id = m["choices"][i]["id"] if m and i < len(m["choices"]) else None
        elif arg is not None and str(arg) in ("1", "2", "3", "4") and m and not any(
                c["id"] == str(arg) for c in m["choices"]):
            i = int(arg) - 1
            choice_id = m["choices"][i]["id"] if i < len(m["choices"]) else None
        new, changed = E.choose(st, choice_id)
        if not changed:
            return "noop", "Pick one of the answers shown."
        sess["state"] = new
        return "view", None
    if action == "next":
        if screen != "feedback":
            return "noop", "Answer the current mission first." if screen == "mission" else "Nothing to continue."
        new, _ = E.continue_after_feedback(st)
        sess["state"] = new
        return "view", None
    if action == "retry":
        if screen != "results":
            return "noop", "Retry is available on the results screen."
        new, changed = E.retry_missed(st, rng)
        if not changed:
            return "noop", "No missed missions to retry."
        sess["state"] = new
        return "view", None
    if action in ("cert", "share"):
        if screen != "results":
            return "noop", "Finish the bootcamp to get your certificate."
        return action, None
    return "noop", "Unknown action."


_TEXT_ACTIONS = {
    "": "welcome", "help": "welcome", "play": "welcome",
    "start": "start", "go": "start", "begin": "start",
    "next": "next", "continue": "next",
    "retry": "retry", "drill": "retry",
    "restart": "restart", "reset": "restart",
    "share": "share", "flex": "share",
    "cert": "cert", "certificate": "cert", "badge": "cert",
}


def parse_rest(rest):
    """Return (action, arg)."""
    s = (rest or "").strip()
    low = s.lower()
    if low in _TEXT_ACTIONS:
        return _TEXT_ACTIONS[low], None
    if low.startswith("name"):
        return "name", s[4:].strip()
    if len(low) == 1 and (low in "abcd" or low in "1234"):
        return "choose", low
    return "unknown", None


def _work_command(B, msg, cmd, rest, tid):
    uid = (msg.get("from") or {}).get("id") or 0
    reply_to = msg.get("message_id")
    if is_secret(rest):
        _delete_secret(B, msg)
        B.log("rug_proof_sim_secret_refused", cmd=cmd)
        B.send(R.blocked(), "command:/%s" % cmd, reply_to=None, thread=tid)
        return
    try:
        action, arg = parse_rest(rest)
        with _lock:
            sess = get_session(uid) or new_session()
            if action == "welcome":
                if sess["state"]["screen"] == "welcome" or get_session(uid) is None:
                    sess["state"] = E.initial_state()
                    put_session(uid, sess)
                    _send_view(B, sess, uid, "command:/%s" % cmd, reply_to, tid)
                else:
                    put_session(uid, sess)
                    _send_view(B, sess, uid, "command:/%s" % cmd, reply_to, tid)
                return
            if action == "unknown":
                B.send(R.usage(), "command:/%s" % cmd, reply_to=reply_to, thread=tid)
                return
            if action == "name":
                if not arg:
                    B.send(R.ICON + " Type /rugsim name followed by the display name for your badge "
                           "(max 24 characters).", "command:/%s" % cmd, reply_to=reply_to, thread=tid)
                    return
                sess["handle"] = sanitize_handle(arg)
                put_session(uid, sess)
                B.send(R.ICON + " Badge name set to: " + R.label_safe(sess["handle"]), "command:/%s" % cmd,
                       reply_to=reply_to, thread=tid)
                if sess["state"]["screen"] == "results":
                    _send_view(B, sess, uid, "command:/%s" % cmd, None, tid)
                return
            status, note = apply_action(sess, action, arg)
            put_session(uid, sess)
        if status == "view":
            _send_view(B, sess, uid, "command:/%s" % cmd, reply_to, tid)
        elif status == "cert":
            _send_certificate(B, sess, tid)
        elif status == "share":
            B.send(R.share_text(sess["state"], sess.get("handle") or DEFAULT_HANDLE), "command:/%s" % cmd,
                   reply_to=reply_to, thread=tid)
        else:
            B.send(R.ICON + " " + (note or ""), "command:/%s" % cmd, reply_to=reply_to, thread=tid)
            if sess["state"]["screen"] != "welcome":
                _send_view(B, sess, uid, "command:/%s" % cmd, None, tid)
    except Exception as e:  # noqa: BLE001
        B.log("rug_proof_sim_error", error=B.redact(type(e).__name__))
        B.send(R.ICON + " Couldn't run Rug-Proof Simulator right now. Please try again shortly. " + R.NFA,
               "command:/%s" % cmd, reply_to=reply_to, thread=tid)


def on_command(B, st, msg, cmd, rest):
    if not _allowed(B, msg):
        return False
    uid = (msg.get("from") or {}).get("id") or 0
    if not is_secret(rest) and not B.is_privileged(msg):
        if _cooldown("user:%s" % uid, float(cfg().get("user_cooldown_seconds", 3))):
            B.log("command_cooldown", cmd=cmd, key="rug_proof_sim")
            return True
    tid = B.msg_thread(msg)
    if SYNC:
        _work_command(B, msg, cmd, rest, tid)
    else:
        threading.Thread(target=_work_command, args=(B, msg, cmd, rest, tid), daemon=True).start()
    return True


# ---------------------------------------------------------------- callbacks
_CB_RE = re.compile(r"^rugsim:(menu|s|c|n|r|x|h|p):?(\d+)?:?([0-9a-f]{6})?(?::([0-9]{1,2}[a-z]))?$")
_CB_ACTION = {"s": "start", "c": "choose", "n": "next", "r": "retry", "x": "restart", "h": "share", "p": "cert"}


def _answer(B, cb, text=None, alert=False):
    try:
        kw = {"callback_query_id": cb.get("id")}
        if text:
            kw["text"] = text[:190]
        if alert:
            kw["show_alert"] = True
        B.act("answerCallbackQuery", "rugsim_ack", **kw)
    except Exception:  # noqa: BLE001
        sys.stderr.write("rug_proof_sim: could not answer callback\n")


def on_menu_callback(B, cb):
    data = str(cb.get("data") or "")
    if data == "rugsim:menu":
        return _menu(B, cb)
    return on_game_callback(B, cb)


def _menu(B, cb):
    _answer(B, cb, "Tap Start Mission 1 to play")
    if not _allowed(B, {"from": cb.get("from") or {}}):
        return False
    uid = (cb.get("from") or {}).get("id") or 0
    if _cooldown("menu:%s" % uid, 3):
        return True
    msg = cb.get("message") or {}
    tid = B.msg_thread(msg) if msg else None
    with _lock:
        sess = get_session(uid) or new_session()
        put_session(uid, sess)
    _send_view(B, sess, uid, "command:/rugsim:menu", msg.get("message_id"), tid)
    return True


def on_game_callback(B, cb):
    m = _CB_RE.match(str(cb.get("data") or ""))
    if not m or m.group(1) == "menu":
        _answer(B, cb)
        return False
    if not _allowed(B, {"from": cb.get("from") or {}}):
        _answer(B, cb)
        return False
    action_key, owner, nonce, choice = m.group(1), m.group(2), m.group(3), m.group(4)
    uid = (cb.get("from") or {}).get("id") or 0
    if owner is None or int(owner) != int(uid):
        _answer(B, cb, "This game belongs to another player. Type /rugsim to start your own.", True)
        return True
    if _cooldown("cb:%s" % uid, 0.8):
        _answer(B, cb)
        return True
    msg = cb.get("message") or {}
    tid = B.msg_thread(msg) if msg else None
    with _lock:
        sess = get_session(uid)
        if sess is None or sess.get("nonce") != nonce:
            _answer(B, cb, "That game button expired. Type /rugsim to keep playing.", True)
            if sess is not None:
                _send_view(B, sess, uid, "command:/rugsim:resume", None, tid)
            return True
        status, note = apply_action(sess, _CB_ACTION[action_key], choice)
        put_session(uid, sess)
    if status == "noop":
        _answer(B, cb, note)
        return True
    _answer(B, cb)
    try:
        if status == "view":
            _send_view(B, sess, uid, "command:/rugsim:button", None, tid)
        elif status == "cert":
            _send_certificate(B, sess, tid)
        elif status == "share":
            B.send(R.share_text(sess["state"], sess.get("handle") or DEFAULT_HANDLE), "command:/rugsim:share",
                   thread=tid)
    except Exception as e:  # noqa: BLE001
        B.log("rug_proof_sim_error", error=B.redact(type(e).__name__))
    return True


if __name__ == "__main__":
    print(R.usage())
