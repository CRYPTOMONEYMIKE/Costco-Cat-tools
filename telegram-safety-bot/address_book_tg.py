#!/usr/bin/env python3
"""/addressbook Saved Address Book for the Costco Cat bot (Dec 30 2026).

Saved public deposit addresses with a format check.
/addressbook
/addressbook add <label> <public address>
/addressbook show <label>
/addressbook remove <label>
/addressbook clear

Each person can save up to 20 labeled public addresses. The book is stored by Telegram user id.
Adding an address checks its format with the Deposit Network Check rules, including checksums.
Public addresses only. Seed phrases and private keys are refused.
Config: config.json -> "address_book": {"mode": "off|admins|public", "user_cooldown_seconds": 10}.
"""
import json
import math
import os
import re
import sys
import time
import threading

import guided_base as GB
import reply_split as RS
import saved_store_guard as SG

HERE = os.path.dirname(os.path.abspath(__file__))
KEY = "addressbook"
CFG_PATH = os.path.join(HERE, "config.json")
STORE_PATH = os.environ.get("ADDRESS_BOOK_PATH") or os.path.join(HERE, "address_book.json")
DEFAULTS = {"mode": "off", "user_cooldown_seconds": 10}
LIMITS = {"user_cooldown_seconds": (0.0, 3600.0)}
MOD_EXEMPT = False
RUN_ON_OPEN = True
COMMANDS = ("addressbook",)
MENU_BUTTON = {"text": "\U0001F4D3 Address Book", "callback_data": "addressbook:open"}
ICON = "\U0001F4D3"
NFA = "NFA \u00B7 DYOR \U0001F431\U0001F6E1\uFE0F"
JOBS = GB.Jobs(max_running=2, max_waiting=6)
COOL = GB.Cooldown()
SYNC = False
MAX_ENTRIES = 20
STORE_LOCK = threading.Lock()
USER_LOCKS = {}
USER_LOCKS_GUARD = threading.Lock()


def _user_lock(uid):
    """Review 3: one user's commands run one at a time, so two at once cannot drop a change."""
    with USER_LOCKS_GUARD:
        lock = USER_LOCKS.get(str(uid))
        if lock is None:
            lock = threading.RLock()
            USER_LOCKS[str(uid)] = lock
        return lock
LABEL_OK = re.compile(r"^[A-Za-z0-9_-]{1,24}$")

USAGE = (
    ICON + " Address Book\n\n"
    "Save public deposit addresses under a short label, then look them up later.\n"
    "/addressbook - list your saved labels\n"
    "/addressbook add exchange bc1... - save a public address\n"
    "/addressbook show exchange - show one saved address and its format\n"
    "/addressbook remove exchange - remove one label\n"
    "/addressbook clear confirm - remove all of your saved addresses\n\n"
    "Labels can use letters, numbers, underscores, or hyphens, up to 24 characters.\n"
    "Save public addresses only. Never paste a seed phrase or private key.\n"
    "A format check does not say an address is safe.\n\n" + NFA
)


def cfg():
    c = dict(DEFAULTS)
    try:
        with open(CFG_PATH, encoding="utf-8") as f:
            top = json.load(f)
        section = top.get("address_book") if isinstance(top, dict) else None
        if isinstance(section, dict):
            c.update(section)
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("address_book config read failed: %s\n" % type(e).__name__)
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
    m = re.match(r"^\s*/addressbook(?:@\w+)?(?![A-Za-z0-9_])(.*)$", s, re.I | re.S)
    if not m:
        return None
    rest = (m.group(1) or "").strip()
    if not rest:
        return None
    return "/addressbook [input not logged]"


def mod_input_ok(rest):
    return False


def _load_store():
    """Review 2: {} only when the file is missing. Any other error raises StoreError and keeps a copy."""
    return SG.load(STORE_PATH, "address_book")


def _save_store(data):
    """Review 2: flush and fsync before the atomic replace."""
    SG.save(STORE_PATH, data, "address_book_")



def _user_book(uid):
    return SG.read_user(STORE_PATH, STORE_LOCK, "address_book", uid, dict)


def _set_user_book(uid, book):
    SG.write_user(STORE_PATH, STORE_LOCK, "address_book", "address_book_", uid, book)


def _update_user(uid, fn):
    """Review 3: the whole read-modify-write runs under one lock. fn(book) -> (new_book, result)."""
    return SG.update_user(STORE_PATH, STORE_LOCK, "address_book", "address_book_", uid, fn, dict)


def _format_note(addr):
    try:
        import deposit_check_tg
        shape = deposit_check_tg._shape(addr)
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("address_book format check failed: %s\n" % type(e).__name__)
        return None
    if not shape:
        return None
    return shape[0] + " " + shape[1] + " This is only a format check."


def _list(uid, private):
    book = _user_book(uid)
    if not book:
        return USAGE
    lines = [ICON + " Address Book", ""]
    for label in sorted(book, key=str.lower):
        lines.append("%s" % label)
    lines += ["", "Send /addressbook show <label> to see one saved address.", "", NFA]
    if not private:
        lines += ["", "This list is visible to the group. You can use a private chat with me if you want it private."]
    return "\n".join(lines)


def apply_command(uid, rest, private=True):
    with _user_lock(uid):
        words = str(rest or "").strip().split()
        action = words[0].lower() if words else ""
        mutating = action in ("add", "set", "remove", "clear")
        if mutating:
            SG.begin_mutation()
        try:
            return _apply_command(uid, rest, private)
        finally:
            if mutating:
                SG.end_mutation()


def _apply_command(uid, rest, private=True):
    text = str(rest or "").strip()
    if not text or text.lower() in ("list", "show"):
        return _list(uid, private)
    parts = text.split()
    action = parts[0].lower()
    if action == "clear":
        if len(parts) == 1:
            return ICON + " This removes all of your saved entries. Send /addressbook clear confirm to do it.\n\n" + NFA
        if len(parts) != 2 or parts[1].lower() != "confirm":
            return ICON + " Send /addressbook clear confirm to remove all of your saved entries.\n\n" + NFA
        _set_user_book(uid, {})
        return ICON + " Your address book is cleared.\n\n" + NFA
    if action == "show":
        if len(parts) != 2 or not LABEL_OK.match(parts[1]):
            return ICON + " Send one label, like /addressbook show exchange.\n\n" + NFA
        book = _user_book(uid)
        label = parts[1]
        match = next((k for k in book if k.lower() == label.lower()), None)
        if match is None:
            return ICON + " That label is not in your address book.\n\n" + NFA
        addr = str(book[match])
        note = _format_note(addr) or "I could not tell the address type. Check it against the deposit page."
        lines = [ICON + " Address Book", "", "%s:" % match, addr, "", note,
                 "Check the whole address before you send.", "", NFA]
        if not private:
            lines += ["", "This result is visible to the group. You can use a private chat with me if you want it private."]
        return "\n".join(lines)
    if action == "remove":
        if len(parts) != 2 or not LABEL_OK.match(parts[1]):
            return ICON + " Send one label, like /addressbook remove exchange.\n\n" + NFA
        book = _user_book(uid)
        match = next((k for k in book if k.lower() == parts[1].lower()), None)
        if match is None:
            return ICON + " That label is not in your address book.\n\n" + NFA
        book.pop(match)
        _set_user_book(uid, book)
        return ICON + " Removed %s from your address book.\n\n" % match + NFA
    if action == "add":
        if len(parts) != 3:
            return ICON + " Send a label and one public address, like /addressbook add exchange <address>.\n\n" + NFA
        label, addr = parts[1], parts[2]
        if not LABEL_OK.match(label):
            return ICON + " Use a short label with letters, numbers, underscores, or hyphens.\n\n" + NFA
        note = _format_note(addr)
        if note is None:
            return ICON + " That does not look like a supported public address. Check it and try again.\n\n" + NFA
        book = _user_book(uid)
        existing = next((k for k in book if k.lower() == label.lower()), None)
        if existing is None and len(book) >= MAX_ENTRIES:
            return ICON + " You can save up to %d addresses. Remove one before adding another.\n\n" % MAX_ENTRIES + NFA
        if existing is not None:
            book.pop(existing)
        book[label] = addr
        _set_user_book(uid, book)
        verb = "Updated" if existing is not None else "Saved"
        return ICON + " %s %s.\n%s\n%s\n\nSend /addressbook show %s to see it again.\n\n" % (verb, label, addr, note, label) + NFA
    return ICON + " Send /addressbook, or add, show, remove, or clear.\n\n" + USAGE


def _work(B, msg, rest, private):
    uid = (msg.get("from") or {}).get("id")
    try:
        text = apply_command(uid, rest, private)
    except SG.StoreError:
        text = ICON + " Your saved data is temporarily unavailable, so nothing was changed. Please try again later.\n\n" + NFA
    except SG.StoreFull:
        text = ICON + " Saved storage is full, so nothing was changed.\n\n" + NFA
    except Exception as e:  # noqa: BLE001
        B.log("address_book_error", error=type(e).__name__)
        text = ICON + " I couldn't update your address book right now. Please try again.\n\n" + NFA
    for part in RS.split_reply(text):
        GB.send(B, msg, part, private, "command:/addressbook")


def _pasted_secret(rest):
    s = str(rest or "").strip()
    if not s:
        return False
    try:
        import dm_secret_guard
        if dm_secret_guard._strict_secret(s):
            return True
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("address_book strict secret check failed: %s\n" % type(e).__name__)
    try:
        import dm_secret_guard
        return bool(dm_secret_guard._last_resort(s))
    except Exception:  # noqa: BLE001
        return len(s.split()) >= 12


def run_secret_refusal(B, msg, private):
    GB.delete(B, msg, private, "address_book_secret_paste")
    B.log("address_book_secret_refused", private=private)
    GB.send(B, msg, "STOP. That looks like a seed phrase or private key. I deleted it if I could. "
            "Never share it with anyone, not even a bot. Address Book only needs a label and a public address.",
            private, "address_book_secret_warning")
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
        deleted_ok = bool(GB.delete(B, msg, False, "address_book_group_redirect"))
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("address_book group delete failed: %s\n" % type(e).__name__)
        deleted_ok = False
    # v3 N13: if the command is still visible in the group, say so in the reply (reply limits unchanged).
    note = "" if deleted_ok else " I could not delete your message, so please delete it yourself."
    uid = (msg.get("from") or {}).get("id")
    chat_id = (msg.get("chat") or {}).get("id")
    if not COOL.hit("g:%s" % uid, float(cfg().get("user_cooldown_seconds", 10))) and _group_limit_ok(chat_id):
        markup = {"inline_keyboard": [[{"text": ICON + " Open Address Book", "url": deep_link()}]]}
        GB.send(B, msg, ICON + " Address Book works ONLY in a private chat with me, so your saved data stays private." + note + " Tap below.",
                False, "command:/addressbook:group", markup=markup)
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
            GB.send(B, msg, "One moment, please. Try again in a few seconds.", private, "address_book_cooldown")
        return True
    if not JOBS.try_start(_work, (B, msg, rest, private), sync=SYNC):
        GB.send(B, msg, ICON + " Address Book is busy right now. Please try again in a minute.", private,
                "address_book_busy")
    return True
