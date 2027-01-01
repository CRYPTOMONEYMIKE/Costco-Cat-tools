#!/usr/bin/env python3
"""/sidewallets (alias /kolwallets) KOL Side-Wallet Finder v3.1 in the Costco Cat bot (Dec 29 2026). ADMINS ONLY.

Follows /workspace/tools/kol-side-wallets/INTEGRATION.md:
- runs kolside.check.run in a worker thread and replies with kolside.render.render_telegram (plain text, <= 4000 UTF-16 units)
- replies are sent without parse_mode
- pasted secrets are refused before anything else, deleted when possible, never logged
- 1 lookup at a time across the bot; after a timeout the lock is held 5 more seconds
- daily cap for all users combined (Pacific Time day), per-user cooldown
- /sidewallets_all shows hidden tokens (same checks and limits)
Config: config.json -> "kol_side_wallets": {"mode": "off|admins|public", "user_cooldown_seconds": 30, "daily_cap": 100}.
"""
import json
import os
import sys
import threading
import time
from datetime import datetime
from zoneinfo import ZoneInfo

import dm_waiting
import guided_base as GB

HERE = os.path.dirname(os.path.abspath(__file__))
KOL_DIR = os.environ.get("KOL_SIDE_WALLETS_DIR") or os.path.join(os.path.dirname(HERE), "tools", "kol-side-wallets")
if KOL_DIR not in sys.path:
    sys.path.insert(0, KOL_DIR)
CACHE_DIR = os.environ.get("KOL_SIDE_WALLETS_CACHE") or os.path.join(HERE, "kol_side_wallets_cache")

KEY = "sidewallets"
CFG_PATH = os.path.join(HERE, "config.json")
DEFAULTS = {"mode": "off", "user_cooldown_seconds": 30, "daily_cap": 100, "lookup_timeout_seconds": 90}
MOD_EXEMPT = False
COMMANDS = ("sidewallets", "kolwallets", "sidewallets_all")
MENU_BUTTON = {"text": "\U0001F575 KOL Side Wallets (/sidewallets)", "callback_data": "sidewallets:open"}
ICON = "\U0001F575"
PT = ZoneInfo("America/Vancouver")
COOL = GB.Cooldown()
LOG_CMD_RE = GB.cmd_re(COMMANDS)
RUN_FN = None      # test hook
PARSE_FN = None
SYNC = False
_lookup_lock = threading.Lock()
_hold_until = [0.0]
_all_waiting = {}   # L1: uid -> expiry, set when a DM prompt came from /sidewallets_all
_daily_lock = threading.Lock()
TIMEOUT_HOLD = 5.0


def cfg():
    c = dict(DEFAULTS)
    try:
        with open(CFG_PATH, encoding="utf-8") as f:
            c.update(json.load(f).get("kol_side_wallets") or {})
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("kol_side_wallets config read failed: %s\n" % type(e).__name__)
    return c


def mode():
    return str(cfg().get("mode", "off")).lower()


def is_on():
    return mode() == "public"


def handles(cmd):
    return cmd in COMMANDS and mode() in ("admins", "public")


def prompt_text():
    return (ICON + " KOL Side-Wallet Finder (admins only)\n\nSend a caller handle (like gake) or a PUBLIC Solana wallet. "
            "I'll list other wallets that sent or received transfers with it. Those are leads, not proof.\n\n"
            "Never send a seed phrase or private key.")


def _parse(text):
    if PARSE_FN is not None:
        return PARSE_FN(text)
    from kolside.inputs import parse_input
    return parse_input(text)


def redact_for_log(text):
    s = str(text or "")
    m = LOG_CMD_RE.match(s)
    if not m:
        return None
    try:
        if _parse(s[m.end():]).get("kind") == "secret":
            return s[:m.end()].strip() + " [redacted potential secret]"
    except Exception:  # noqa: BLE001
        return s[:m.end()].strip() + " [redacted]"
    return s


def _today():
    return datetime.now(PT).strftime("%Y-%m-%d")


def _daily_path():
    return os.path.join(CACHE_DIR, "daily_count.json")


def _take_daily_slot():
    cap = int(cfg().get("daily_cap", 100))
    with _daily_lock:
        os.makedirs(CACHE_DIR, exist_ok=True)
        day, n = _today(), 0
        try:
            with open(_daily_path(), encoding="utf-8") as f:
                d = json.load(f)
            if d.get("day") == day:
                n = int(d.get("count") or 0)
        except Exception:  # noqa: BLE001
            n = 0
        if n >= cap:
            return False
        tmp = _daily_path() + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"day": day, "count": n + 1}, f)
        os.replace(tmp, _daily_path())
        return True


def _run_lookup(text, show_spam):
    if RUN_FN is not None:
        return RUN_FN(text, show_spam)
    from kolside import check, render
    os.makedirs(CACHE_DIR, exist_ok=True)
    res = check.run(text, show_spam=show_spam, cache_dir=CACHE_DIR)
    return render.render_telegram(res)


def note_prompt(uid, why):
    """L1: remember that the DM prompt was opened with /sidewallets_all (or the plain command)."""
    try:
        uid = int(uid)
    except Exception:  # noqa: BLE001
        return
    if "sidewallets_all" in str(why):
        _all_waiting[uid] = time.time() + 900
    else:
        _all_waiting.pop(uid, None)


def _timeout_seconds():
    try:
        v = float(cfg().get("lookup_timeout_seconds", 90))
        if not 0 < v <= 600:
            raise ValueError("out of range")
        return v
    except Exception:  # noqa: BLE001 - M1: a bad value must not strand the lock
        return 90.0


def _work(B, msg, text, show_spam, private):
    box = {}
    out = ICON + " I couldn't finish that lookup, so the result is unknown. Please try again in a few minutes."
    timed_out = False

    def target():
        try:
            box["text"] = _run_lookup(text, show_spam)
        except Exception as e:  # noqa: BLE001
            box["error"] = type(e).__name__

    try:
        timeout = _timeout_seconds()   # M1: inside the try, so the lock is always released
        th = threading.Thread(target=target, daemon=True)
        th.start()
        th.join(timeout)
        if th.is_alive():
            timed_out = True
            B.log("kol_side_wallets_timeout")
            out = ICON + " That lookup took too long, so I stopped waiting. Please try again in a minute."
        elif "error" in box:
            B.log("kol_side_wallets_error", error=box["error"])
        else:
            got = str(box.get("text") or "")
            if got.strip():
                out = got
    except Exception as e:  # noqa: BLE001
        B.log("kol_side_wallets_error", error=type(e).__name__)
    finally:
        if timed_out:
            _hold_until[0] = time.time() + TIMEOUT_HOLD
        _lookup_lock.release()
    GB.send(B, msg, out, private, "command:/sidewallets")


def run(B, msg, rest, private):
    m = mode()
    if m not in ("admins", "public") or (m == "admins" and not B.is_privileged(msg)):
        return False
    text = (rest or "").strip()
    try:
        kind = _parse(text).get("kind") if text else "empty"
    except Exception:  # noqa: BLE001
        kind = "invalid"
    if kind == "secret":
        GB.delete(B, msg, private, "kol_side_wallets_secret_paste")
        B.log("kol_side_wallets_secret_refused", private=private)
        GB.send(B, msg, "\U0001F6D1 STOP. That looks like a seed phrase or private key. I deleted it if I could. "
                "Never share it with anyone, not even a bot.", private, "command:/sidewallets", reply=False)
        return True
    if kind == "empty":
        GB.send(B, msg, prompt_text(), private, "command:/sidewallets")
        return True
    uid = (msg.get("from") or {}).get("id")
    if COOL.hit("u:%s" % uid, float(cfg().get("user_cooldown_seconds", 30))):   # M2: applies to admins too
        if private:
            dm_waiting.restore(uid, KEY)   # P5-L6: keep the prompt (and the saved _all intent) for the retry
        GB.send(B, msg, "\u23F3 One lookup at a time, please. Try again in a few seconds.", private, "kol_side_wallets_cooldown")
        return True
    if time.time() < _hold_until[0] or not _lookup_lock.acquire(blocking=False):
        if private:
            dm_waiting.restore(uid, KEY)   # P5-L6
        GB.send(B, msg, ICON + " Another side-wallet lookup is running. Please try again in a minute.",
                private, "kol_side_wallets_busy")
        return True
    try:
        if not _take_daily_slot():
            _lookup_lock.release()
            GB.send(B, msg, ICON + " Today's lookup limit is reached. Please try again tomorrow.",
                    private, "kol_side_wallets_daily_cap")
            return True
    except Exception:
        _lookup_lock.release()
        raise
    raw = str(msg.get("text") or msg.get("caption") or "").strip().lower()
    show_spam = raw.startswith("/sidewallets_all") or raw.startswith("/start sidewallets_all")
    if private and not raw.startswith("/"):   # L1: a DM reply to the /sidewallets_all prompt
        try:
            if _all_waiting.pop(int(uid or 0), 0) > time.time():
                show_spam = True
        except Exception:  # noqa: BLE001
            pass
    if SYNC:
        _work(B, msg, text, show_spam, private)
    else:
        try:
            threading.Thread(target=_work, args=(B, msg, text, show_spam, private), daemon=True).start()
        except Exception as e:  # noqa: BLE001 - M1: a failed thread start releases the lock
            _lookup_lock.release()
            B.log("kol_side_wallets_error", error=type(e).__name__)
            GB.send(B, msg, ICON + " I couldn't start that lookup. Please try again in a minute.",
                    private, "kol_side_wallets_error")
    return True
