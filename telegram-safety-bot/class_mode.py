#!/usr/bin/env python3
"""Crypto Class: a daily lesson + 60-minute Q&A window + quiz polls for the Costco Cat ($CCAT) group.

Lessons are pre-written in class/lessons.json (source: class/build_lessons.py). No AI calls: during class mode the bot
answers only from each lesson's vetted FAQ (plus a small common FAQ). Anything not covered is logged to
open_questions.jsonl and queued for the helper/Mike. State lives in class/state.json (shared by bot.py and tg.py).
"""
import json, os, re, time, html

HERE = os.path.dirname(os.path.abspath(__file__))
CLASS_DIR = os.path.join(HERE, "class")
LESSONS_PATH = os.path.join(CLASS_DIR, "lessons.json")
STATE_PATH = os.path.join(CLASS_DIR, "state.json")
OPEN_Q_PATH = os.path.join(HERE, "open_questions.jsonl")
B = None                                    # bot module, bound by bot.py / tg.py
USER_GAP = 20                               # seconds between class answers per member
MAX_ANSWERS = 80                            # per class
LESSON_USER_GAP = 120                       # /lesson n per member
LESSON_SAME_GAP = 300                       # same lesson reposted group-wide
LIST_GAP = 60                               # /lessons group-wide
QUIZ_POINTS_WINDOW = 24 * 3600              # quiz answers count for points within this window

_cache = {"mtime": None, "data": None}
_cool = {}

def lessons_data():
    mt = os.path.getmtime(LESSONS_PATH)
    if _cache["mtime"] != mt:
        _cache.update(mtime=mt, data=json.load(open(LESSONS_PATH)))
    return _cache["data"]

def lessons(): return lessons_data()["lessons"]
def meta(): return lessons_data()["meta"]
def class_time(): return meta().get("class_time", "6:00 PM PT")
def window_seconds(): return int(meta().get("window_minutes", 60)) * 60
def lesson(n):
    for l in lessons():
        if l["n"] == int(n): return l
    return None

# ---------------- state ----------------
def _default():
    return {"next": 1, "taught": [], "active": None, "history": [], "polls": {}}

def state_load():
    try: st = json.load(open(STATE_PATH))
    except Exception: st = {}
    for k, v in _default().items(): st.setdefault(k, v)
    return st

def state_save(st):
    os.makedirs(os.path.dirname(STATE_PATH), exist_ok=True)
    if len(st["polls"]) > 90:                                   # keep the newest polls only
        st["polls"] = dict(sorted(st["polls"].items(), key=lambda kv: kv[1].get("at", 0))[-90:])
    st["history"] = st["history"][-120:]
    tmp = STATE_PATH + ".tmp"; json.dump(st, open(tmp, "w"), ensure_ascii=False, indent=1); os.replace(tmp, STATE_PATH)

def active(st=None, t=None):
    """The open class dict, or None. Auto-expires at 'until' even if 'class end' never ran."""
    st = st or state_load(); a = st.get("active")
    if a and not a.get("ended") and (t or time.time()) < a.get("until", 0): return a
    return None

# ---------------- texts ----------------
def footer(): return meta().get("footer", "Education only. NFA, DYOR.")

def lesson_text(l, replay=False):
    head = f"📚 Crypto Class #{l['n']} (replay): {l['title']}" if replay else f"🎓 Crypto Class #{l['n']}: {l['title']}"
    parts = [head, l["body"], "👉 Try it yourself: " + l["try"]]
    if replay:
        parts.append(f"New class every day at {class_time()}. All lessons: /lessons")
    else:
        mins = window_seconds() // 60
        parts.append(f"❓ Class is open for the next {mins} minutes. Ask anything about today's topic right here and I'll answer. "
                     "Quiz near the end: right answers earn points 🏅")
    parts.append(footer())
    return "\n\n".join(parts)

def draft_lesson(path):
    """Load the first lesson from a draft file in lessons.json format (e.g. class/draft_lesson_contract_scan.json)."""
    try:
        d = json.load(open(path if os.path.isabs(path) else os.path.join(HERE, path)))
        return (d.get("lessons") or [None])[0]
    except Exception:
        return None

def step_posts(l):
    """Photo-ready posts for a lesson with "steps": [{title, text, images}]. Image paths are relative to class/.
    One image and text <= 1024 chars -> one photo with caption; otherwise text, then the photo(s) as an album."""
    out = []
    base = os.path.join(HERE, "class")
    for i, s in enumerate(l.get("steps") or [], 1):
        text = (f"🎓 {l['title']}\n\n" if i == 1 else "") + f"{s['title']}\n\n{s['text']}"
        imgs = [p if os.path.isabs(p) else os.path.join(base, p) for p in (s.get("images") or [])][:10]
        out.append({"text": text, "images": imgs, "how": "photo_caption" if len(imgs) == 1 and len(text) <= 1024 else "text_then_album"})
    if out:
        out[-1]["text"] += "\n\n" + footer()
    return out

def quiz_intro(l):
    return (f"📝 Pop quiz on today's lesson: {l['title']}\n3 questions below. Each right answer earns 3 points (/points). "
            "Your answer shows to the group, so no peeking 😼")

def end_text(l):
    return (f"Class dismissed 🎓 Thanks for joining today's lesson: {l['title']}\n"
            f"Next lesson tomorrow at {class_time()}. Missed it? /lessons\n"
            "NFA, DYOR.")

def lessons_list_text(taught):
    if not taught:
        return (f"📚 Crypto Class starts soon: a new lesson every day at {class_time()}, with a live Q&A hour and a quiz for points. "
                "Lessons will be listed here.")
    lines = ["📚 Crypto Class lessons so far:"]
    for n in sorted(set(taught))[-30:]:
        l = lesson(n)
        if l: lines.append(f"{n}. {l['title']}")
    lines.append(f"\nRepost one: /lesson <number> (e.g. /lesson {sorted(set(taught))[-1]})")
    lines.append(f"New class every day at {class_time()}.")
    return "\n".join(lines)

def quiz_preview(l):
    out = []
    for i, q in enumerate(l["quiz"], 1):
        out.append(f"Q{i}/3: {q['q']}")
        for j, o in enumerate(q["options"]):
            out.append(f"  {'✅' if j == q['answer'] else '▫️'} {o}")
        out.append(f"  ℹ️ {q['explain']}")
    return "\n".join(out)

# ---------------- matching ----------------
WORD = re.compile(r"[a-z0-9$/][a-z0-9$/\-\.]*")
def words(text):
    return [w.strip(".-") for w in WORD.findall((text or "").lower().replace("’", "'").replace("'", ""))]

def phrase_hit(phrase, ws):
    """Every word of the phrase must appear in the question (prefix match for words of 4+ letters, exact for short ones)."""
    return all(any((w.startswith(p) if len(p) >= 4 else w == p) for w in ws) for p in words(phrase))

def faq_match(text, l):
    ws = words(text)
    best, score = None, 0
    pools = (l.get("faq") or []) + (lessons_data().get("common_faq") or [])
    for f in pools:
        for k in f["keys"]:
            s = len(words(k))
            if s > score and phrase_hit(k, ws):
                best, score = f, s
    if not best: return None
    return best["a"].replace("{TIME}", class_time())

def about_lesson(text, l, msg):
    ws = words(text)
    if any(phrase_hit(k, ws) for k in l.get("keywords") or []): return True
    if re.search(r"(?i)\b(class|lesson|quiz|teacher)\b", text): return True
    rt = msg.get("reply_to_message") or {}
    return ((rt.get("from") or {}).get("username") or "").lower() == B.BOT_USER

def looks_question(text, msg):
    low = text.lower().strip()
    first = re.sub(r"[^a-z]", "", (low.split() or [""])[0])
    rt = msg.get("reply_to_message") or {}
    return ("?" in text or first in B.CFG["question_starts"] or "@" + B.BOT_USER in low
            or ((rt.get("from") or {}).get("username") or "").lower() == B.BOT_USER)

# ---------------- bot hooks ----------------
def on_message(msg):
    """Called by bot.process for non-admin, unmoderated, non-command messages.
    Returns 'answered' | 'open' | None (None = not a class question, normal flow continues)."""
    st = state_load(); a = active(st)
    if not a: return None
    text = (msg.get("text") or msg.get("caption") or "").strip()
    if not text or text.startswith("/") or not looks_question(text, msg): return None
    l = lesson(a["lesson"])
    if not l: return None
    ans = faq_match(text, l)
    if not ans and not about_lesson(text, l, msg): return None
    frm = msg.get("from") or {}; uid = frm.get("id") or 0
    if time.time() - _cool.get(f"q:{uid}", 0) < USER_GAP or a.get("answers", 0) >= MAX_ANSWERS:
        B.log("class_answer_skipped", user_id=uid, why="rate")
        return None
    _cool[f"q:{uid}"] = time.time()
    if ans:
        reply = "🎓 " + ans
        res = B.send(reply, f"class:answer:{a['lesson']}", reply_to=msg["message_id"])
        outcome = "answered"
    else:
        reply = ("🎓 Good question! It isn't covered in today's class notes and I don't guess, "
                 f"so the helper or Mike will follow up here. Meanwhile: /lesson {a['lesson']}")
        res = B.send(reply, f"class:open_question:{a['lesson']}", reply_to=msg["message_id"])
        B.append_jsonl(OPEN_Q_PATH, {"ts": int(time.time()), "user_id": uid, "username": frm.get("username"),
                                     "message_id": msg["message_id"], "question": text[:1000], "status": "asked"})
        outcome = "open"
    with B.locked():
        st = state_load()
        if st.get("active"):
            st["active"]["answers"] = st["active"].get("answers", 0) + 1
            st["active"]["open_questions" if outcome == "open" else "answered"] = st["active"].get("open_questions" if outcome == "open" else "answered", 0) + 1
            state_save(st)
    B.log("class_" + outcome, user_id=uid, lesson=a["lesson"], ok=res.get("ok"))
    return outcome

def quiz_answer(pa):
    """For poll_answer updates. Returns None if the poll isn't a class quiz, else True/False (correct)."""
    st = state_load(); p = st["polls"].get(str(pa.get("poll_id")))
    if not p: return None
    if time.time() - p.get("at", 0) > QUIZ_POINTS_WINDOW: return False
    return list(pa.get("option_ids") or []) == [p["correct"]]

def handles(cmd): return cmd in ("lessons", "lesson")

def handle(cmd, rest, msg, privileged=False):
    frm = msg.get("from") or {}; uid = frm.get("id") or 0; mid = msg["message_id"]; now = time.time()
    st = state_load(); taught = st.get("taught") or []
    if cmd == "lessons":
        if now - _cool.get("lessons", 0) < LIST_GAP: B.log("command_cooldown", cmd="lessons"); return
        _cool["lessons"] = now
        B.send(lessons_list_text(taught), "command:/lessons", reply_to=mid); return
    arg = (rest.split() or [""])[0].lstrip("#")
    if not arg.isdigit():
        if now - _cool.get(f"lessonusage:{uid}", 0) < 60: return
        _cool[f"lessonusage:{uid}"] = now
        B.send("Usage: /lesson <number>. See the list with /lessons", "command:/lesson:usage", reply_to=mid); return
    n = int(arg)
    l = lesson(n)
    if not l or (n not in taught and not privileged):
        if now - _cool.get(f"lessonusage:{uid}", 0) < 60: return
        _cool[f"lessonusage:{uid}"] = now
        B.send(f"Lesson {n} hasn't been taught yet. See the past ones with /lessons", "command:/lesson:unknown", reply_to=mid); return
    if now - _cool.get(f"lesson:{uid}", 0) < LESSON_USER_GAP or now - _cool.get(f"lessonn:{n}", 0) < LESSON_SAME_GAP:
        B.log("command_cooldown", cmd="lesson", n=n, user_id=uid); return
    _cool[f"lesson:{uid}"] = now; _cool[f"lessonn:{n}"] = now
    B.send(lesson_text(l, replay=True), f"command:/lesson:{n}", reply_to=mid)
