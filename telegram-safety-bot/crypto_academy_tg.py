#!/usr/bin/env python3
"""/cryptoacademy Crypto Safety Academy for the Costco Cat ($CCAT) group bot (Dec 30 2026).

A 12-lesson beginner course in a private chat with the bot:
- Each lesson is one short screen, then a 3-question quiz (pass = 2 of 3). One-tap inline buttons throughout.
- Progress is saved per Telegram user id in data/academy_progress.json (no names, no messages, no wallets), so
  /cryptoacademy (or the /tools button) always resumes where the member left off, including mid-quiz.
- Passing lesson 12 with all lessons done sends a certificate message.
- Links out to the existing /learn topics and the Scam Survival Academy web app instead of repeating them.

Hooks into guided_tools.py (KEY, COMMANDS, MENU_BUTTON, mode(), run(), RUN_ON_OPEN) plus CALLBACK_PREFIX/on_callback
for the lesson and quiz buttons. In a group, /cryptoacademy only replies with a button that opens the private chat.
Offline: no network calls besides Telegram messages.

Dec 30 2026, Kepler #2 review fixes:
- M1: group replies to /cryptoacademy and /safetycourse have a per-user and a per-chat cooldown, and the group
  button message deletes itself after group_delete_seconds so the group stays tidy.
- L6: quiz option order is salted with the attempt number, so a retry shows a new order, and the right answer is
  spread evenly over A-D.
- L7: starting a quiz on another lesson while one is in progress keeps the in-progress quiz (toast explains).
- L8: the per-user lock dict (which could be cleared while held) is gone; "Show my certificate" has a short cooldown.
- L9: "Delete my academy data" removes the member's whole record; a corrupt progress file writes an admin log line.

Dec 30 2026, Kepler #2 v2 fix-check:
- M1: the admin log never imports bot (the live bot runs as __main__); it logs through the already-loaded module.
- L1: answer and next buttons carry the attempt number, so buttons from an earlier attempt are closed.
- L2: a stale tap from a member with no saved record no longer writes a stub record.
- L3: the group-button delete is queued in the bot's saved pending-deletes list, so it survives a restart.
"""
import hashlib
import json
import os
import re
import sys
import tempfile
import threading
import time

import crypto_academy_content as CONTENT

try:
    import fcntl
except ImportError:  # pragma: no cover - non-POSIX
    fcntl = None

HERE = os.path.dirname(os.path.abspath(__file__))
KEY = "cryptoacademy"
COMMANDS = ("cryptoacademy", "safetycourse")
CALLBACK_PREFIX = "cacad:"
CFG_PATH = os.path.join(HERE, "config.json")
STATE_PATH = os.path.join(HERE, "data", "academy_progress.json")
DEFAULTS = {"mode": "off", "min_correct": 2, "group_user_cooldown_seconds": 60, "group_chat_cooldown_seconds": 60,
            "group_delete_seconds": 120}
MOD_EXEMPT = False
RUN_ON_OPEN = True
BOT_USERNAME = "CostcopussycatCCAT_bot"
ICON = "\U0001F393"
NAME = "Crypto Safety Academy"
MENU_BUTTON = {"text": ICON + " Crypto Safety Academy", "callback_data": KEY + ":open"}
WEB_ACADEMY = "https://scam-academy.apps.grok.bot"
FOOTER = "Education only. NFA, DYOR. Not affiliated with Costco Wholesale."
LESSONS = CONTENT.LESSONS
TOTAL = len(LESSONS)
QUIZ_LEN = 3
LETTERS = "ABCD"
TAP_GAP_SECONDS = 0.6
_CB_RE = re.compile(r"^cacad:(home|list|reset|resetyes|cert|delete|deleteyes|l:(\d{1,2})|q:(\d{1,2})|a:(\d{1,2}):(\d):(\d{1,6}):(\d)|nx:(\d{1,2}):(\d):(\d{1,6})|a:(\d{1,2}):(\d):(\d)|nx:(\d{1,2}):(\d))$")
# groups: l 2 | q 3 | a+attempt 4,5,6(att),7(pick) | nx+attempt 8,9,10(att) | old a 11,12,13(pick) | old nx 14,15
_NO_SAVE = object()   # returned by an update_user fn to mean "nothing changed, do not write"


def _bot_module():
    """The already-loaded bot module, without importing it. The live bot runs as "python3 bot.py", so it is
    sys.modules["__main__"]; importing "bot" there would load and run a second copy of bot.py (v2 M1)."""
    m = sys.modules.get("bot")
    if m is not None and hasattr(m, "log"):
        return m
    m = sys.modules.get("__main__")
    if m is not None and hasattr(m, "log") and hasattr(m, "process") and hasattr(m, "CHAT_ID"):
        return m
    return None

_lock = threading.RLock()
_last_tap = {}
_group_user_hits = {}   # (chat_id, uid) -> monotonic time of the last group button reply
_group_chat_hits = {}   # chat_id -> monotonic time of the last group button reply
_cert_sent = {}         # uid -> monotonic time of the last certificate message
CERT_GAP_SECONDS = 30.0
SHUFFLE_SALT = 30       # L6: keeps the right answer spread over A-D on every attempt (checked for attempts 0-7)


# ---------- config ----------
def cfg():
    c = dict(DEFAULTS)
    try:
        with open(CFG_PATH, encoding="utf-8") as f:
            top = json.load(f)
        section = top.get("crypto_academy") if isinstance(top, dict) else None
        if isinstance(section, dict):
            c.update(section)
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("crypto_academy config read failed: %s\n" % type(e).__name__)
    try:
        c["min_correct"] = min(QUIZ_LEN, max(1, int(c.get("min_correct", 2))))
    except (TypeError, ValueError):
        c["min_correct"] = 2
    for k, lo, hi in (("group_user_cooldown_seconds", 0, 3600), ("group_chat_cooldown_seconds", 0, 3600),
                      ("group_delete_seconds", 0, 3600)):
        try:
            c[k] = min(hi, max(lo, float(c.get(k, DEFAULTS[k]))))
        except (TypeError, ValueError):
            c[k] = DEFAULTS[k]
    return c


def _admin_log(action, **kw):
    """Write a line to the bot's actions log (admins read it); fall back to stderr. Never imports bot."""
    try:
        b = _bot_module()
        if b is not None:
            b.log(action, **kw)
            return
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("crypto_academy: admin log failed: %s\n" % type(e).__name__)
    sys.stderr.write("crypto_academy: %s %s\n" % (action, kw))


def mode():
    m = str(cfg().get("mode", "off")).lower()
    return m if m in ("off", "admins", "public") else "off"


def is_on():
    return mode() == "public"


def handles(cmd):
    return cmd in COMMANDS and mode() in ("admins", "public")


def allowed(B, frm):
    m = mode()
    if m == "public":
        return True
    if m == "admins":
        try:
            return bool(B.is_privileged({"from": frm or {}}))
        except Exception:  # noqa: BLE001
            return False
    return False


def prompt_text():
    return ICON + " " + NAME + ": tap /cryptoacademy to start or continue."


def redact_for_log(text):
    """Only our own command with extra text is redacted (the extra text is never needed)."""
    s = str(text or "").strip()
    m = re.match(r"(?i)^/(cryptoacademy|safetycourse)(?:@\w+)?(?![A-Za-z0-9_])(.*)$", s, re.S)
    if m and m.group(2).strip():
        return "/" + m.group(1).lower() + " [input not logged]"
    return None


def mod_input_ok(rest):
    return False


# ---------- quiz option order ----------
def _order(n, qi, attempt=0):
    """Deterministic shuffle of the 4 options for lesson n question qi on attempt number 'attempt', so the right
    answer isn't always B and a retry shows a different order (L6)."""
    keys = list(range(4))
    keys.sort(key=lambda i: hashlib.sha256(("ccat-academy:%d:%d:%d:%d:%d" % (SHUFFLE_SALT, int(attempt), n, qi, i))
                                          .encode()).hexdigest())
    return keys


def question(n, qi, attempt=0):
    """(question text, options in display order, index of the right option in display order, explanation)."""
    q = LESSONS[n - 1]["quiz"][qi]
    order = _order(n, qi, attempt)
    opts = [q["options"][i] for i in order]
    return q["q"], opts, order.index(q["answer"]), q["explain"]


def quiz_attempt(qz):
    try:
        return max(0, int((qz or {}).get("attempt", 0)))
    except (TypeError, ValueError):
        return 0


# ---------- progress store ----------
def _empty():
    return {"version": 1, "users": {}}


def _load():
    try:
        with open(STATE_PATH, encoding="utf-8") as f:
            d = json.load(f)
        if isinstance(d, dict) and isinstance(d.get("users"), dict):
            return d
        raise ValueError("bad shape")
    except FileNotFoundError:
        return _empty()
    except Exception as e:  # noqa: BLE001 - keep the broken file for inspection, never overwrite it silently
        bad = STATE_PATH + ".corrupt-%d" % int(time.time())
        try:
            os.replace(STATE_PATH, bad)
        except OSError:
            pass
        sys.stderr.write("crypto_academy: progress file unreadable (%s), moved aside\n" % type(e).__name__)
        _admin_log("academy_progress_corrupt", error=type(e).__name__, moved_to=os.path.basename(bad),
                   note="academy progress reset; the broken file was kept for inspection")
        return _empty()


def _save(d):
    folder = os.path.dirname(STATE_PATH)
    os.makedirs(folder, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".academy_", dir=folder)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(d, f, separators=(",", ":"))
            f.flush()
            os.fsync(f.fileno())
        os.chmod(tmp, 0o600)
        os.replace(tmp, STATE_PATH)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


class _FileLock:
    def __enter__(self):
        os.makedirs(os.path.dirname(STATE_PATH), exist_ok=True)
        self.f = open(STATE_PATH + ".lock", "a")  # noqa: SIM115
        if fcntl is not None:
            fcntl.flock(self.f, fcntl.LOCK_EX)
        return self

    def __exit__(self, *a):
        try:
            if fcntl is not None:
                fcntl.flock(self.f, fcntl.LOCK_UN)
        finally:
            self.f.close()


def _new_user():
    return {"done": {}, "quiz": None, "started": int(time.time()), "updated": int(time.time()), "cert": None,
            "tries": {}}


def _clean_user(u):
    if not isinstance(u, dict):
        return _new_user()
    done = u.get("done") if isinstance(u.get("done"), dict) else {}
    u["done"] = {str(k): int(v) for k, v in done.items()
                 if str(k).isdigit() and 1 <= int(k) <= TOTAL and isinstance(v, int) and 0 <= v <= QUIZ_LEN}
    qz = u.get("quiz")
    if not (isinstance(qz, dict) and isinstance(qz.get("n"), int) and 1 <= qz["n"] <= TOTAL
            and isinstance(qz.get("qi"), int) and 0 <= qz["qi"] < QUIZ_LEN and isinstance(qz.get("ok"), int)):
        u["quiz"] = None
    if isinstance(qz, dict) and u["quiz"] is not None:
        u["quiz"]["attempt"] = quiz_attempt(qz)
    tries = u.get("tries") if isinstance(u.get("tries"), dict) else {}
    u["tries"] = {str(k): int(v) for k, v in tries.items()
                  if str(k).isdigit() and 1 <= int(k) <= TOTAL and isinstance(v, int) and not isinstance(v, bool)
                  and 0 <= v <= 100000}
    u.setdefault("started", int(time.time()))
    u.setdefault("cert", None)
    return u


def get_user(uid):
    with _lock:
        return _clean_user(_load()["users"].get(str(uid)))


def update_user(uid, fn):
    """Read-modify-write one member's progress under both locks. fn(user) mutates and returns a result."""
    with _lock, _FileLock():
        d = _load()
        existed = str(uid) in d["users"]
        u = _clean_user(d["users"].get(str(uid)))
        before = json.dumps(u, sort_keys=True)
        res = fn(u)
        if res is _NO_SAVE or (not existed and json.dumps(u, sort_keys=True) == before):
            return res   # v2 L2: never recreate a record that was deleted (or never existed) for a no-op tap
        u["updated"] = int(time.time())
        d["users"][str(uid)] = u
        _save(d)
        return res


def delete_user(uid):
    """Remove the member's whole academy record (progress, quiz, tries, certificate). Returns True if one existed."""
    with _lock, _FileLock():
        d = _load()
        existed = d["users"].pop(str(uid), None) is not None
        if existed:
            _save(d)
        return existed


def next_lesson(u):
    for x in LESSONS:
        if str(x["n"]) not in u["done"]:
            return x["n"]
    return None


def unlocked(u, n):
    nl = next_lesson(u)
    return 1 <= n <= TOTAL and (nl is None or n <= nl)


def total_score(u):
    return sum(u["done"].values())


# ---------- screens ----------
def deep_link():
    return "https://t.me/%s?start=%s" % (BOT_USERNAME, KEY)


def _bar(k):
    return "\U0001F7E9" * k + "\u2B1C" * (TOTAL - k)


def _btn(text, data):
    return {"text": text, "callback_data": CALLBACK_PREFIX + data}


def _more_line(lesson):
    keys = lesson.get("more") or []
    if not keys:
        return ""
    return "\n\U0001F4DA Go deeper: " + " \u00B7 ".join("/learn " + k for k in keys)


def home_screen(u, first_name=None):
    done = len(u["done"])
    nl = next_lesson(u)
    hi = ("Hi %s! " % _safe_name(first_name)) if first_name else ""
    lines = [ICON + " Costco Cat " + NAME, "",
             hi + "%d short lessons on keeping your crypto safe, from wallet basics to rug pulls. "
             "Each one takes about 2 minutes and ends with a 3-question quiz. Your progress is saved, so you can stop "
             "and come back any time." % TOTAL, "",
             "Progress: %d/%d" % (done, TOTAL), _bar(done)]
    rows = []
    qz = u.get("quiz")
    if qz:
        lines += ["", "\u23F8\uFE0F You were in the Lesson %d quiz (question %d of %d)." % (qz["n"], qz["qi"] + 1, QUIZ_LEN)]
        rows.append([_btn("\u25B6\uFE0F Resume the quiz", "q:%d" % qz["n"])])
    if nl is not None:
        x = LESSONS[nl - 1]
        lines += ["", ("Next up: " if done else "Start with: ") + "Lesson %d \u00B7 %s" % (nl, x["title"])]
        if not (qz and qz["n"] == nl):   # the Resume button already goes there
            rows.append([_btn(("\u25B6\uFE0F Continue: Lesson %d" if done else "\u25B6\uFE0F Start Lesson %d") % nl, "l:%d" % nl)])
    else:
        lines += ["", "\U0001F3C5 You finished the whole course. Score: %d/%d." % (total_score(u), TOTAL * QUIZ_LEN)]
        rows.append([_btn("\U0001F3C5 Show my certificate", "cert")])
    rows.append([_btn("\U0001F4DA All lessons", "list")])
    rows.append([{"text": "\U0001F310 Scam Survival Academy (web)", "url": WEB_ACADEMY}])
    if done or qz:
        rows.append([_btn("\U0001F501 Start over", "reset")])
    if done or qz or u.get("cert") or u.get("tries"):
        rows.append([_btn("\U0001F5D1\uFE0F Delete my academy data", "delete")])
    lines += ["", FOOTER]
    return "\n".join(lines), {"inline_keyboard": rows}


def list_screen(u):
    lines = [ICON + " All lessons", "", "\u2705 passed \u00B7 \u25B6\uFE0F next \u00B7 \U0001F512 locked", ""]
    nl = next_lesson(u)
    row, rows = [], []
    for x in LESSONS:
        n = x["n"]
        if str(n) in u["done"]:
            mark = "\u2705"
            lines.append("%s %d. %s (%d/%d)" % (mark, n, x["title"], u["done"][str(n)], QUIZ_LEN))
        elif n == nl:
            mark = "\u25B6\uFE0F"
            lines.append("%s %d. %s" % (mark, n, x["title"]))
        else:
            mark = "\U0001F512"
            lines.append("%s %d. %s" % (mark, n, x["title"]))
        row.append(_btn("%s %d %s" % (mark, n, x["short"]), "l:%d" % n))
        if len(row) == 2:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    rows.append([_btn("\u2B05\uFE0F Course menu", "home")])
    return "\n".join(lines), {"inline_keyboard": rows}


def lesson_screen(u, n):
    x = LESSONS[n - 1]
    lines = [ICON + " Lesson %d of %d" % (n, TOTAL), x["title"], "", x["body"], "", "\u270D\uFE0F Try it: " + x["try"]]
    more = _more_line(x)
    if more:
        lines.append(more)
    label = "\U0001F4DD Take the quiz (3 questions)"
    if str(n) in u["done"]:
        label = "\U0001F4DD Retake the quiz (best %d/%d)" % (u["done"][str(n)], QUIZ_LEN)
    rows = [[_btn(label, "q:%d" % n)]]
    nav = []
    if n > 1:
        nav.append(_btn("\u2B05\uFE0F Lesson %d" % (n - 1), "l:%d" % (n - 1)))
    if n < TOTAL and unlocked(u, n + 1):
        nav.append(_btn("Lesson %d \u27A1\uFE0F" % (n + 1), "l:%d" % (n + 1)))
    if nav:
        rows.append(nav)
    rows.append([_btn("\U0001F3E0 Course menu", "home")])
    return "\n".join(lines), {"inline_keyboard": rows}


def question_screen(n, qi, ok_so_far, attempt=0):
    q, opts, _right, _ex = question(n, qi, attempt)
    lines = ["\U0001F4DD Lesson %d quiz \u00B7 Question %d of %d" % (n, qi + 1, QUIZ_LEN), "", q, ""]
    for i, o in enumerate(opts):
        lines.append("%s) %s" % (LETTERS[i], o))
    lines += ["", "Tap your answer:"]
    rows = [[_btn(LETTERS[i], "a:%d:%d:%d:%d" % (n, qi, int(attempt), i)) for i in range(len(opts))],
            [_btn("\U0001F4D6 Re-read the lesson", "l:%d" % n)]]
    return "\n".join(lines), {"inline_keyboard": rows}


def feedback_screen(n, qi, picked, attempt=0):
    q, opts, right, ex = question(n, qi, attempt)
    if picked == right:
        head = "\u2705 Correct!"
    else:
        head = "\u274C Not quite. The answer is %s) %s" % (LETTERS[right], opts[right])
    lines = ["\U0001F4DD Lesson %d quiz \u00B7 Question %d of %d" % (n, qi + 1, QUIZ_LEN), "", q, "",
             "You picked %s) %s" % (LETTERS[picked], opts[picked]), "", head, ex]
    label = "Next question \u25B6\uFE0F" if qi + 1 < QUIZ_LEN else "See my result \U0001F3AF"
    return "\n".join(lines), {"inline_keyboard": [[_btn(label, "nx:%d:%d:%d" % (n, qi, int(attempt)))]]}


def result_screen(u, n, score, passed):
    lines = ["\U0001F3AF Lesson %d quiz: %d/%d" % (n, score, QUIZ_LEN), ""]
    rows = []
    if passed:
        lines.append("\u2705 Lesson %d passed! %s" % (n, LESSONS[n - 1]["title"]))
        lines += ["", "Progress: %d/%d" % (len(u["done"]), TOTAL), _bar(len(u["done"]))]
        nl = next_lesson(u)
        if nl is not None:
            rows.append([_btn("\u25B6\uFE0F Next: Lesson %d" % nl, "l:%d" % nl)])
        else:
            lines += ["", "\U0001F3C5 That's the whole course! Your certificate is below."]
            rows.append([_btn("\U0001F3C5 Show my certificate", "cert")])
    else:
        lines.append("You need %d of %d to pass. Have another look at the lesson and try again, you've got this." %
                     (cfg()["min_correct"], QUIZ_LEN))
        rows.append([_btn("\U0001F4D6 Re-read the lesson", "l:%d" % n), _btn("\U0001F501 Retry the quiz", "q:%d" % n)])
    rows.append([_btn("\U0001F3E0 Course menu", "home")])
    return "\n".join(lines), {"inline_keyboard": rows}


def _safe_name(first_name):
    s = re.sub(r"[\x00-\x1f\x7f]", "", str(first_name or "")).strip()
    s = re.sub(r"\s+", " ", s)[:40]
    return s or "Costco Cat student"


def certificate_text(u, first_name=None):
    c = u.get("cert") or {}
    when = time.strftime("%b %d, %Y", time.gmtime(c.get("at") or time.time()))
    lines = ["\U0001F3C5\U0001F393 CERTIFICATE OF COMPLETION \U0001F393\U0001F3C5", "",
             "Costco Cat ($CCAT) " + NAME, "",
             "This certifies that", "\u2B50 %s \u2B50" % _safe_name(first_name),
             "completed all %d lessons and quizzes." % TOTAL, "",
             "Score: %d/%d" % (c.get("score", total_score(u)), TOTAL * QUIZ_LEN),
             "Completed: %s (UTC)" % when,
             "Certificate ID: %s" % c.get("id", "-"), "",
             "Your %d safety rules:" % len(CONTENT.GOLDEN_RULES)]
    lines += ["%d. %s" % (i, r) for i, r in enumerate(CONTENT.GOLDEN_RULES, 1)]
    lines += ["", "Keep practising: /learn topics, the weekday Cat Safety Quiz and the 11 AM PT Crypto Class in the group, and the Scam Survival Academy (web).",
              "Proud of it? Screenshot this and share it in the group \U0001F431", "", FOOTER]
    return "\n".join(lines)


def _cert_id(uid, at):
    return "CCAT-ACAD-" + hashlib.sha256(("%s:%s" % (uid, at)).encode()).hexdigest()[:8].upper()


# ---------- Telegram helpers ----------
def _answer_cb(B, cb, text=None):
    try:
        p = {"callback_query_id": cb.get("id")}
        if text:
            p["text"] = text
        B.act("answerCallbackQuery", "academy_tap", **p)
    except Exception:  # noqa: BLE001
        sys.stderr.write("crypto_academy: could not answer tap\n")


def _show(B, cb, text, markup, why):
    """Edit the message the button was on; if that fails (too old, deleted), send a new one."""
    msg = cb.get("message") or {}
    chat_id = (msg.get("chat") or {}).get("id")
    mid = msg.get("message_id")
    if chat_id is not None and mid is not None:
        try:
            res = B.act("editMessageText", why, chat_id=chat_id, message_id=int(mid), text=text, reply_markup=markup,
                        link_preview_options={"is_disabled": True})
            if res and (res.get("ok") or "not modified" in str(res.get("description") or "").lower()):
                return res
        except Exception:  # noqa: BLE001
            sys.stderr.write("crypto_academy: edit failed, sending new\n")
    uid = (cb.get("from") or {}).get("id")
    return B.send(text, why, chat_id=chat_id if chat_id is not None else uid, reply_markup=markup)


def _too_fast(uid, data):
    now = time.monotonic()
    with _lock:
        last = _last_tap.get(uid)
        _last_tap[uid] = (data, now)
        if len(_last_tap) > 5000:
            _last_tap.clear()
    return bool(last and last[0] == data and now - last[1] < TAP_GAP_SECONDS)


def _secret(rest):
    s = str(rest or "").strip()
    if not s:
        return False
    try:
        import dm_secret_guard
        if dm_secret_guard._strict_secret(s):
            return True
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("crypto_academy strict secret check failed: %s\n" % type(e).__name__)
    try:
        import guided_tools
        return bool(guided_tools._secret(s))
    except Exception:  # noqa: BLE001
        return len(s.split()) >= 12 or len(s) >= 64


_pasted_secret = _secret


def run_secret_refusal(B, msg, private):
    try:
        import guided_base as GB
        GB.delete(B, msg, private, "academy_secret_paste")
        GB.send(B, msg, "\U0001F6D1 STOP. That looks like a seed phrase or private key. I deleted it if I could. Never "
                "share it with anyone, not even a bot. The academy never needs anything typed, just tap the buttons.",
                private, "academy_secret_warning")
    except Exception as e:  # noqa: BLE001
        B.log("academy_error", error=type(e).__name__)
    B.log("academy_secret_refused", private=private)
    return True


# ---------- group reply cooldown (M1) ----------
def _trim(d, cap=5000):
    if len(d) > cap:
        for k in sorted(d, key=d.get)[:cap // 2]:
            d.pop(k, None)


def group_cooldown_hit(chat_id, uid, now=None):
    """True if this group reply should be skipped: the same member, or the same chat, got a button recently."""
    c = dict(DEFAULTS)
    c.update(cfg())
    now = time.monotonic() if now is None else now
    with _lock:
        lu = _group_user_hits.get((chat_id, uid))
        lc = _group_chat_hits.get(chat_id)
        if lu is not None and now - lu < c["group_user_cooldown_seconds"]:
            return True
        if lc is not None and now - lc < c["group_chat_cooldown_seconds"]:
            return True
        _group_user_hits[(chat_id, uid)] = now
        _group_chat_hits[chat_id] = now
        _trim(_group_user_hits)
        _trim(_group_chat_hits)
    return False


def _schedule_group_delete(B, chat_id, message_id, seconds):
    """Delete the group button message after the given number of seconds (0 = never).

    Queued in the bot's saved pending-deletes list (mod_state.json), which survives a restart (v2 L3). The list
    deletes in the main group chat only, so it is used only when chat_id is that chat. Otherwise, or if the queue
    fails, fall back to an in-memory daemon timer."""
    if not seconds or chat_id is None or not message_id:
        return None
    b = _bot_module()
    if b is not None and hasattr(b, "schedule_delete") and str(chat_id) == str(getattr(b, "CHAT_ID", None)):
        try:
            b.schedule_delete(int(message_id), float(seconds))
            return "pending_deletes"
        except Exception:  # noqa: BLE001
            sys.stderr.write("crypto_academy: could not queue group button delete, using timer\n")

    def _del():
        try:
            B.act("deleteMessage", "academy_group_button_expired", chat_id=chat_id, message_id=int(message_id))
        except Exception:  # noqa: BLE001
            sys.stderr.write("crypto_academy: could not delete group button\n")
    t = threading.Timer(float(seconds), _del)
    t.daemon = True
    t.start()
    return t


def _cert_too_soon(uid):
    now = time.monotonic()
    with _lock:
        last = _cert_sent.get(uid)
        if last is not None and now - last < CERT_GAP_SECONDS:
            return True
        _cert_sent[uid] = now
        _trim(_cert_sent)
    return False


# ---------- entry points ----------
def run(B, msg, rest, private):
    """/cryptoacademy, /start cryptoacademy or the menu button. Group: one button to the private chat."""
    frm = msg.get("from") or {}
    if not allowed(B, frm):
        return False
    if rest and _secret(rest):
        return run_secret_refusal(B, msg, private)
    if not private:
        chat_id = (msg.get("chat") or {}).get("id")
        if chat_id is None:
            try:
                chat_id = B.CHAT_ID
            except Exception:  # noqa: BLE001
                chat_id = "group"
        if group_cooldown_hit(chat_id, frm.get("id")):
            B.log("academy_group_cooldown")
            return True
        markup = {"inline_keyboard": [[{"text": ICON + " Open the Academy", "url": deep_link()}]]}
        try:
            import guided_base as GB
            res = GB.send(B, msg, ICON + " The " + NAME + " runs in a private chat with me, so the group stays tidy. "
                          "Tap below to start or pick up where you left off.", False, "command:/cryptoacademy:group",
                          markup=markup)
            mid = ((res or {}).get("result") or {}).get("message_id") if isinstance(res, dict) else None
            _schedule_group_delete(B, chat_id if chat_id != "group" else None, mid, cfg().get("group_delete_seconds", DEFAULTS["group_delete_seconds"]))
        except Exception as e:  # noqa: BLE001
            B.log("academy_error", error=type(e).__name__)
        return True
    uid = frm.get("id")
    if not uid:
        return False
    u = get_user(uid)
    text, kb = home_screen(u, frm.get("first_name"))
    B.send(text, "private:/cryptoacademy", chat_id=(msg.get("chat") or {}).get("id") or uid, reply_markup=kb)
    return True


def on_callback(B, cb):
    data = str(cb.get("data") or "")
    frm = cb.get("from") or {}
    uid = frm.get("id")
    m = _CB_RE.match(data)
    if not m or not uid:
        _answer_cb(B, cb, "That button has expired. Type /cryptoacademy.")
        return True
    if not allowed(B, frm):
        _answer_cb(B, cb, "The academy is switched off right now.")
        return True
    msg = cb.get("message") or {}
    if (msg.get("chat") or {}).get("type") != "private":
        try:
            B.act("answerCallbackQuery", "academy_open_private", callback_query_id=cb.get("id"), url=deep_link())
        except Exception:  # noqa: BLE001
            sys.stderr.write("crypto_academy: could not answer tap\n")
        return True
    if _too_fast(uid, data):
        _answer_cb(B, cb)
        return True
    try:
        return _handle(B, cb, m, uid, frm)
    except Exception as e:  # noqa: BLE001
        B.log("academy_error", error=type(e).__name__)
        _answer_cb(B, cb, "Something went wrong. Please try /cryptoacademy again.")
        return True


def _handle(B, cb, m, uid, frm):
    act = m.group(1)
    first = frm.get("first_name")
    if act == "home":
        _answer_cb(B, cb)
        text, kb = home_screen(get_user(uid), first)
        _show(B, cb, text, kb, "academy:home")
        return True
    if act == "list":
        _answer_cb(B, cb)
        text, kb = list_screen(get_user(uid))
        _show(B, cb, text, kb, "academy:list")
        return True
    if act == "reset":
        _answer_cb(B, cb)
        kb = {"inline_keyboard": [[_btn("\u2705 Yes, start over", "resetyes"), _btn("\u274C No, keep it", "home")]]}
        _show(B, cb, "\U0001F501 Start the course over?\n\nThis clears your progress and quiz scores. "
              "A certificate you already earned is kept.", kb, "academy:reset")
        return True
    if act == "resetyes":
        def _reset(u):
            u["done"], u["quiz"], u["started"] = {}, None, int(time.time())
        update_user(uid, _reset)
        _answer_cb(B, cb, "Progress cleared")
        text, kb = home_screen(get_user(uid), first)
        _show(B, cb, text, kb, "academy:reset_done")
        return True
    if act == "delete":
        _answer_cb(B, cb)
        kb = {"inline_keyboard": [[_btn("\U0001F5D1\uFE0F Yes, delete my data", "deleteyes"),
                                   _btn("\u274C No, keep it", "home")]]}
        _show(B, cb, "\U0001F5D1\uFE0F Delete your academy data?\n\nThis removes everything the academy saved for you: "
              "your progress, quiz scores and any certificate. It can't be undone.", kb, "academy:delete")
        return True
    if act == "deleteyes":
        delete_user(uid)
        with _lock:
            _cert_sent.pop(uid, None)
        _answer_cb(B, cb, "Your academy data was deleted")
        B.log("academy_data_deleted")
        text, kb = home_screen(get_user(uid), first)
        _show(B, cb, text, kb, "academy:delete_done")
        return True
    if act == "cert":
        u = get_user(uid)
        if not u.get("cert"):
            _answer_cb(B, cb, "Finish all %d lessons to earn it." % TOTAL)
            return True
        if _cert_too_soon(uid):
            _answer_cb(B, cb, "Your certificate was just sent. Scroll up to see it.")
            return True
        _answer_cb(B, cb)
        B.send(certificate_text(u, first), "academy:certificate", chat_id=(cb.get("message") or {}).get("chat", {}).get("id") or uid)
        return True
    if m.group(2):   # open lesson
        n = int(m.group(2))
        u = get_user(uid)
        if not 1 <= n <= TOTAL:
            _answer_cb(B, cb, "That lesson doesn't exist.")
            return True
        if not unlocked(u, n):
            _answer_cb(B, cb, "Pass Lesson %d first to unlock this one." % next_lesson(u))
            return True
        _answer_cb(B, cb)
        text, kb = lesson_screen(u, n)
        _show(B, cb, text, kb, "academy:lesson")
        return True
    if m.group(3):   # start or resume quiz
        n = int(m.group(3))
        if not 1 <= n <= TOTAL or not unlocked(get_user(uid), n):
            _answer_cb(B, cb, "Pass the earlier lessons first.")
            return True

        def _start(u):
            qz = u.get("quiz")
            if qz and qz["n"] != n:
                return ("busy", dict(qz))   # L7: never silently throw away a quiz in progress
            if not qz:
                att = u["tries"].get(str(n), 0)
                u["tries"][str(n)] = att + 1
                u["quiz"] = qz = {"n": n, "qi": 0, "ok": 0, "picked": None, "attempt": att}
            return ("ok", dict(qz))
        status, qz = update_user(uid, _start)
        if status == "busy":
            _answer_cb(B, cb, "You're still in the Lesson %d quiz. Finish it first, or tap Resume on the course menu."
                       % qz["n"])
            return True
        _answer_cb(B, cb)
        att = quiz_attempt(qz)
        if qz.get("picked") is not None:
            text, kb = feedback_screen(n, qz["qi"], qz["picked"], att)
        else:
            text, kb = question_screen(n, qz["qi"], qz["ok"], att)
        _show(B, cb, text, kb, "academy:question")
        return True
    if m.group(4) or m.group(11):   # answer (with attempt; old buttons without attempt count as attempt 0)
        if m.group(4):
            n, qi, btn_att, picked = int(m.group(4)), int(m.group(5)), int(m.group(6)), int(m.group(7))
        else:
            n, qi, btn_att, picked = int(m.group(11)), int(m.group(12)), 0, int(m.group(13))
        if not (1 <= n <= TOTAL and 0 <= qi < QUIZ_LEN and 0 <= picked < 4):
            _answer_cb(B, cb, "That button has expired.")
            return True

        def _answer(u):
            qz = u.get("quiz")
            if not (qz and qz["n"] == n and qz["qi"] == qi):
                return "stale"
            if quiz_attempt(qz) != btn_att:
                return "stale"   # v2 L1: button from an earlier attempt of this lesson
            if qz.get("picked") is not None:
                return "dup"
            right = question(n, qi, quiz_attempt(qz))[2]
            qz["picked"] = picked
            if picked == right:
                qz["ok"] += 1
            return ("right" if picked == right else "wrong", quiz_attempt(qz))
        r = update_user(uid, _answer)
        if r == "stale":
            _answer_cb(B, cb, "That quiz question is closed.")
            text, kb = home_screen(get_user(uid), first)
            _show(B, cb, text, kb, "academy:stale")
            return True
        if r == "dup":
            _answer_cb(B, cb, "Already answered")
            return True
        _answer_cb(B, cb, "\u2705 Correct!" if r[0] == "right" else "\u274C Not quite")
        text, kb = feedback_screen(n, qi, picked, r[1])
        _show(B, cb, text, kb, "academy:feedback")
        return True
    if m.group(8) or m.group(14):   # next question / result
        if m.group(8):
            n, qi, btn_att = int(m.group(8)), int(m.group(9)), int(m.group(10))
        else:
            n, qi, btn_att = int(m.group(14)), int(m.group(15)), 0
        min_correct = cfg()["min_correct"]

        def _next(u):
            qz = u.get("quiz")
            if not (qz and qz["n"] == n and qz["qi"] == qi and qz.get("picked") is not None):
                return ("stale",)
            if quiz_attempt(qz) != btn_att:
                return ("stale",)   # v2 L1
            if qi + 1 < QUIZ_LEN:
                qz["qi"], qz["picked"] = qi + 1, None
                return ("q", qi + 1, qz["ok"], quiz_attempt(qz))
            score = qz["ok"]
            u["quiz"] = None
            passed = score >= min_correct
            new_cert = False
            if passed:
                u["done"][str(n)] = max(score, u["done"].get(str(n), 0))
                if next_lesson(u) is None and not u.get("cert"):
                    at = int(time.time())
                    u["cert"] = {"id": _cert_id(uid, at), "at": at, "score": total_score(u)}
                    new_cert = True
            return ("result", score, passed, new_cert)
        r = update_user(uid, _next)
        if r[0] == "stale":
            _answer_cb(B, cb, "Already done")
            return True
        _answer_cb(B, cb)
        if r[0] == "q":
            text, kb = question_screen(n, r[1], r[2], r[3])
            _show(B, cb, text, kb, "academy:question")
            return True
        _score, passed, new_cert = r[1], r[2], r[3]
        u = get_user(uid)
        text, kb = result_screen(u, n, _score, passed)
        _show(B, cb, text, kb, "academy:result")
        B.log("academy_quiz_done", lesson=n, score=_score, passed=passed)
        if new_cert:
            B.log("academy_certificate", score=u["cert"]["score"])
            B.send(certificate_text(u, first), "academy:certificate",
                   chat_id=(cb.get("message") or {}).get("chat", {}).get("id") or uid)
        return True
    _answer_cb(B, cb)
    return True


on_menu_callback = on_callback
