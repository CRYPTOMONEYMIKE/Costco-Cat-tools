#!/usr/bin/env python3
"""/redflagwall (alias /flagwall) Red Flag Wall for the Costco Cat group (Dec 25 2026).

Runs Red Flag Wall (/workspace/tools/red-flag-wall): a read-only archive of fictionalized rug-pull & scam case studies
with search, category and severity filters, case timelines, 15-second checklists, share summaries and PNG receipt cards.
- /redflagwall: the wall (numbered cases, filter buttons).
- /redflagwall <words>: search.  /redflagwall <number>: open a case.
- /redflagwall case|checklist|share|card <number or id>
- /redflagwall cat <category> | sev <severity> | all | help
No network calls. Never connects a wallet.

Ported from the Costco Cat Red-Flag Wall web app v2 with automated parity tests.

Seed phrases (12/24 words), Solana/EVM private keys, WIF keys and JSON keypairs are refused before any logging,
never echoed or logged, and the pasted message is deleted when possible.
Label-safe: no @ mentions and no clickable links in answers. bot.send disables link previews.
Config: config.json -> "red_flag_wall": {"mode": "off|admins|public", "user_cooldown_seconds": 3}.
Edit live, no restart.
"""
import json
import os
import re
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
RFW_DIR = os.environ.get("RED_FLAG_WALL_DIR") or "/workspace/tools/red-flag-wall"
if RFW_DIR not in sys.path:
    sys.path.insert(0, RFW_DIR)
from rfw import render as R  # noqa: E402
from rfw import secret_guard as SG  # noqa: E402
from rfw.data import CASE_STUDIES, CATEGORIES, SEVERITIES  # noqa: E402
from rfw.receipt_card import render_receipt_card  # noqa: E402
from rfw.sanitize import sanitize_id, sanitize_search_query  # noqa: E402
from rfw.search import find_case_by_id  # noqa: E402

CFG_PATH = os.path.join(HERE, "config.json")
STATE_PATH = os.environ.get("RED_FLAG_WALL_STATE") or os.path.join(HERE, "data", "red_flag_wall_views.json")
DEFAULTS = {"mode": "off", "user_cooldown_seconds": 3}
COMMANDS = ("redflagwall", "flagwall")
MENU_BUTTON = {"text": "\U0001F6A9 Red Flag Wall (/redflagwall)", "callback_data": "rfw:menu"}
VIEW_TTL = 6 * 3600
MAX_VIEWS = 2000
SYNC = False
_cool = {}
_lock = threading.RLock()
_cache = {"views": None}


def cfg():
    c = dict(DEFAULTS)
    try:
        with open(CFG_PATH, encoding="utf-8") as f:
            c.update(json.load(f).get("red_flag_wall") or {})
    except Exception as e:
        sys.stderr.write("red_flag_wall config read failed: %s\n" % type(e).__name__)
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


# ---------------------------------------------------------------- saved views (last search/filters per user)
def _load():
    if _cache["views"] is None:
        try:
            with open(STATE_PATH, encoding="utf-8") as f:
                data = json.load(f)
            _cache["views"] = data if isinstance(data, dict) else {}
        except Exception:  # noqa: BLE001 - missing or broken state starts fresh
            _cache["views"] = {}
    return _cache["views"]


def _save():
    try:
        os.makedirs(os.path.dirname(STATE_PATH), exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=os.path.dirname(STATE_PATH), prefix=".rfw_", suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(_cache["views"], f)
        os.replace(tmp, STATE_PATH)
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("red_flag_wall: could not save views: %s\n" % type(e).__name__)


def _prune(views):
    now = time.time()
    for k in [k for k, v in views.items() if now - float(v.get("t", 0)) > VIEW_TTL]:
        views.pop(k, None)
    if len(views) > MAX_VIEWS:
        for k in sorted(views, key=lambda k: views[k].get("t", 0))[:len(views) - MAX_VIEWS]:
            views.pop(k, None)


def new_view():
    return {"query": "", "category": "All", "severity": "All", "page": 0}


def get_view(uid):
    with _lock:
        v = _load().get(str(uid))
        if not v or time.time() - float(v.get("t", 0)) > VIEW_TTL:
            return new_view()
        out = new_view()
        out.update({k: v[k] for k in ("query", "category", "severity", "page") if k in v})
        if out["category"] not in ["All", *CATEGORIES]:
            out["category"] = "All"
        if out["severity"] not in ["All", *SEVERITIES]:
            out["severity"] = "All"
        out["query"] = sanitize_search_query(out["query"]) if isinstance(out["query"], str) else ""
        return out


def put_view(uid, view):
    with _lock:
        views = _load()
        view = dict(view)
        view["t"] = time.time()
        views[str(uid)] = view
        _prune(views)
        _save()


# ---------------------------------------------------------------- secret guard
LOG_CMD_RE = re.compile(r"(?i)^\s*/(?:redflagwall|flagwall)(?:@\w+)?(?:\s|$)")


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
            B.act("deleteMessage", "rfw_secret_paste", chat_id=B.CHAT_ID, message_id=int(msg.get("message_id")))
        else:
            B.log("WOULD_deleteMessage", why="rfw_secret_paste", message_id=msg.get("message_id"))
    except Exception:  # noqa: BLE001
        sys.stderr.write("red_flag_wall: could not delete secret paste\n")


# ---------------------------------------------------------------- resolving cases
def resolve_case(arg):
    s = (arg or "").strip()
    if not s:
        return None
    m = re.fullmatch(r"#?(\d{1,3})", s)
    if m:
        n = int(m.group(1))
        return CASE_STUDIES[n - 1] if 1 <= n <= len(CASE_STUDIES) else None
    return find_case_by_id(CASE_STUDIES, sanitize_id(s))


def _match_filter(value, options):
    s = re.sub(r"[^a-z0-9]", "", (value or "").lower())
    if not s:
        return None
    if s == "all":
        return "All"
    for o in options:
        if re.sub(r"[^a-z0-9]", "", o.lower()) == s:
            return o
    hits = [o for o in options if re.sub(r"[^a-z0-9]", "", o.lower()).startswith(s)]
    return hits[0] if len(hits) == 1 else None


# ---------------------------------------------------------------- keyboards
def list_keyboard(view):
    res = R.results_for(view)
    pages = max(1, (len(res) + R.PAGE - 1) // R.PAGE)
    page = min(max(0, int(view.get("page", 0))), pages - 1)
    rows = []
    nums = [{"text": str(R.case_number(st)), "callback_data": "rfw:o:%d" % R.case_number(st)}
            for st in res[page * R.PAGE:(page + 1) * R.PAGE]]
    if nums:
        rows.append(nums)
    if pages > 1:
        nav = []
        if page > 0:
            nav.append({"text": "\u2B05\uFE0F Prev", "callback_data": "rfw:p:%d" % (page - 1)})
        if page < pages - 1:
            nav.append({"text": "Next \u27A1\uFE0F", "callback_data": "rfw:p:%d" % (page + 1)})
        rows.append(nav)
    cat = view.get("category", "All")
    rows.append([{"text": ("\u2022 " if cat == "All" else "") + "All types", "callback_data": "rfw:c:0"}] +
                [{"text": ("\u2022 " if cat == c else "") + c, "callback_data": "rfw:c:%d" % (i + 1)}
                 for i, c in enumerate(CATEGORIES[:2])])
    rows.append([{"text": ("\u2022 " if cat == c else "") + c, "callback_data": "rfw:c:%d" % (i + 3)}
                 for i, c in enumerate(CATEGORIES[2:5])])
    rows.append([{"text": ("\u2022 " if cat == c else "") + c, "callback_data": "rfw:c:%d" % 6} for c in CATEGORIES[5:]])
    sev = view.get("severity", "All")
    rows.append([{"text": ("\u2022 " if sev == s else "") + ("Any severity" if s == "All" else s),
                  "callback_data": "rfw:s:%d" % i} for i, s in enumerate(["All", *SEVERITIES])])
    rows.append([{"text": "\U0001F504 Clear search & filters", "callback_data": "rfw:x"},
                 {"text": "\u2753 Help", "callback_data": "rfw:h"}])
    return rows


def case_keyboard(study):
    n = R.case_number(study)
    return [
        [{"text": "\u2705 15-second checklist", "callback_data": "rfw:k:%d" % n},
         {"text": "\U0001F4E3 Share text", "callback_data": "rfw:t:%d" % n}],
        [{"text": "\U0001F9FE PNG receipt card", "callback_data": "rfw:r:%d" % n}],
        [{"text": "\u2B05\uFE0F Back to wall", "callback_data": "rfw:b"},
         {"text": "Next case \u27A1\uFE0F", "callback_data": "rfw:o:%d" % (n % len(CASE_STUDIES) + 1)}],
    ]


def _send_list(B, view, why, reply_to=None, thread=None):
    B.send(R.list_text(view), why, reply_to=reply_to, thread=thread,
           reply_markup={"inline_keyboard": list_keyboard(view)})


def _send_case(B, study, why, reply_to=None, thread=None):
    B.send(R.case_text(study), why, reply_to=reply_to, thread=thread,
           reply_markup={"inline_keyboard": case_keyboard(study)})


def _send_card(B, study, thread=None):
    png = render_receipt_card(study)
    fd, path = tempfile.mkstemp(prefix="rfw_card_", suffix=".png")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(png)
        B.send_photos([path], "command:/redflagwall:card", caption=R.share_text(study)[:1024], thread=thread)
    finally:
        try:
            os.remove(path)
        except OSError:
            pass


# ---------------------------------------------------------------- commands
_SUBS = {"case": "case", "open": "case", "checklist": "checklist", "check": "checklist", "list15": "checklist",
         "share": "share", "summary": "share", "card": "card", "png": "card", "receipt": "card",
         "cat": "cat", "category": "cat", "sev": "sev", "severity": "sev"}


def _work_command(B, msg, cmd, rest, tid):
    uid = (msg.get("from") or {}).get("id") or 0
    reply_to = msg.get("message_id")
    why = "command:/%s" % cmd
    if is_secret(rest):
        _delete_secret(B, msg)
        B.log("red_flag_wall_secret_refused", cmd=cmd)
        B.send(R.blocked(), why, reply_to=None, thread=tid)
        return
    try:
        s = (rest or "").strip()
        low = s.lower()
        view = get_view(uid)
        if low in ("help", "?"):
            B.send(R.usage(), why, reply_to=reply_to, thread=tid)
            return
        if low in ("", "list", "wall"):
            put_view(uid, view)
            _send_list(B, view, why, reply_to, tid)
            return
        if low in ("all", "clear", "reset"):
            view = new_view()
            put_view(uid, view)
            _send_list(B, view, why, reply_to, tid)
            return
        head, _, tail = s.partition(" ")
        sub = _SUBS.get(head.lower())
        if sub in ("case", "checklist", "share", "card"):
            study = resolve_case(tail)
            if study is None:
                B.send(R.not_found(tail or "?"), why, reply_to=reply_to, thread=tid)
                return
            if sub == "case":
                _send_case(B, study, why, reply_to, tid)
            elif sub == "checklist":
                B.send(R.checklist_text(study), why, reply_to=reply_to, thread=tid,
                       reply_markup={"inline_keyboard": case_keyboard(study)})
            elif sub == "share":
                B.send(R.share_text(study), why, reply_to=reply_to, thread=tid)
            else:
                _send_card(B, study, tid)
            return
        if sub in ("cat", "sev"):
            opts = CATEGORIES if sub == "cat" else SEVERITIES
            val = _match_filter(tail, opts)
            if val is None:
                B.send(R.ICON + " Pick one: All, " + ", ".join(opts) + ".", why, reply_to=reply_to, thread=tid)
                return
            view["category" if sub == "cat" else "severity"] = val
            view["page"] = 0
            put_view(uid, view)
            _send_list(B, view, why, reply_to, tid)
            return
        study = resolve_case(s) if re.fullmatch(r"#?\d{1,3}", s) or find_case_by_id(CASE_STUDIES, sanitize_id(s)) else None
        if study is not None:
            _send_case(B, study, why, reply_to, tid)
            return
        if re.fullmatch(r"#?\d{1,3}", s):
            B.send(R.not_found(s), why, reply_to=reply_to, thread=tid)
            return
        view["query"] = sanitize_search_query(s)
        view["page"] = 0
        put_view(uid, view)
        _send_list(B, view, why, reply_to, tid)
    except Exception as e:  # noqa: BLE001
        B.log("red_flag_wall_error", error=B.redact(type(e).__name__))
        B.send(R.ICON + " Couldn't open Red Flag Wall right now. Please try again shortly. " + R.NFA,
               why, reply_to=reply_to, thread=tid)


def on_command(B, st, msg, cmd, rest):
    if not _allowed(B, msg):
        return False
    uid = (msg.get("from") or {}).get("id") or 0
    if not is_secret(rest) and not B.is_privileged(msg):
        if _cooldown("user:%s" % uid, float(cfg().get("user_cooldown_seconds", 3))):
            B.log("command_cooldown", cmd=cmd, key="red_flag_wall")
            return True
    tid = B.msg_thread(msg)
    if SYNC:
        _work_command(B, msg, cmd, rest, tid)
    else:
        threading.Thread(target=_work_command, args=(B, msg, cmd, rest, tid), daemon=True).start()
    return True


# ---------------------------------------------------------------- callbacks
_CB_RE = re.compile(r"^rfw:(menu|o|p|c|s|x|h|b|k|t|r)(?::(\d{1,2}))?$")


def _answer(B, cb, text=None, alert=False):
    try:
        kw = {"callback_query_id": cb.get("id")}
        if text:
            kw["text"] = text[:190]
        if alert:
            kw["show_alert"] = True
        B.act("answerCallbackQuery", "rfw_ack", **kw)
    except Exception:  # noqa: BLE001
        sys.stderr.write("red_flag_wall: could not answer callback\n")


def on_menu_callback(B, cb):
    m = _CB_RE.match(str(cb.get("data") or ""))
    if not m:
        _answer(B, cb)
        return False
    if not _allowed(B, {"from": cb.get("from") or {}}):
        _answer(B, cb)
        return False
    action, num = m.group(1), m.group(2)
    uid = (cb.get("from") or {}).get("id") or 0
    if _cooldown("cb:%s" % uid, 0.8):
        _answer(B, cb)
        return True
    msg = cb.get("message") or {}
    tid = B.msg_thread(msg) if msg else None
    why = "command:/redflagwall:button"
    try:
        view = get_view(uid)
        n = int(num) if num is not None else None
        if action in ("o", "k", "t", "r"):
            study = CASE_STUDIES[n - 1] if n is not None and 1 <= n <= len(CASE_STUDIES) else None
            if study is None:
                _answer(B, cb, "That case is not on the wall.", True)
                return True
            _answer(B, cb)
            if action == "o":
                _send_case(B, study, why, None, tid)
            elif action == "k":
                B.send(R.checklist_text(study), why, thread=tid, reply_markup={"inline_keyboard": case_keyboard(study)})
            elif action == "t":
                B.send(R.share_text(study), why, thread=tid)
            else:
                _send_card(B, study, tid)
            return True
        if action == "menu":
            _answer(B, cb, "Red Flag Wall: tap a case number to open it")
            why = "command:/redflagwall:menu"
        else:
            _answer(B, cb)
        if action == "p" and n is not None:
            view["page"] = n
        elif action == "c" and n is not None and n <= len(CATEGORIES):
            view["category"] = (["All", *CATEGORIES])[n]
            view["page"] = 0
        elif action == "s" and n is not None and n <= len(SEVERITIES):
            view["severity"] = (["All", *SEVERITIES])[n]
            view["page"] = 0
        elif action == "x":
            view = new_view()
        elif action == "h":
            B.send(R.usage(), why, thread=tid)
            return True
        put_view(uid, view)
        _send_list(B, view, why, msg.get("message_id") if action == "menu" else None, tid)
    except Exception as e:  # noqa: BLE001
        B.log("red_flag_wall_error", error=B.redact(type(e).__name__))
    return True


if __name__ == "__main__":
    print(R.usage())
