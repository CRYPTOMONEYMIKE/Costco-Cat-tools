"""Growth-plan commands (Dec 9 2026, Mike: YES to all 5 changes). Called from tg.py.
  tg.py safetyquiz [--force] [--date YYYY-MM-DD]   weekday Cat Safety Quiz: graphic + native quiz poll in General (1/day)
  tg.py clip [--auto] [--force] [--date YYYY-MM-DD] today's APPROVED native cat clip/art in the Content topic (1/day)
Dry-run:  DRY_RUN=1 python3 tg.py safetyquiz --date 2026-12-10     (DRY_RUN must be set explicitly; --date is dry-run only)
Never links X, never asks for like/repost/reply, no prices."""
import json, os, re, sys, time
B = None   # bot module (set by tg.py)
T = None   # tg module (set by tg.py)
HERE = os.path.dirname(os.path.abspath(__file__))
QDIR = os.path.join(HERE, "safety_quiz"); QBANK = os.path.join(QDIR, "bank.json"); QSTATE = os.path.join(QDIR, "state.json")
import datetime, zoneinfo
PT = zoneinfo.ZoneInfo("America/Los_Angeles")  # all schedule times are Pacific, whatever the box clock says
CLIPDIR = os.path.join(HERE, "cat_clips"); CLIPSCHED = os.environ.get("CLIP_SCHEDULE_TEST") or os.path.join(CLIPDIR, "schedule.json")
BAD_CAPTION = re.compile(r"(?i)(\braid\b|like,? repost|\bretweet|\brepost|x\.com|twitter\.com|t\.co/|follow (us|me)|\bgiveaway|\bprice\b|\bpump\b|\bmoon\b|\b\d+x\b|@\w)")

def _jload(p, d):
    try: return json.load(open(p))
    except Exception: return d

def _jsave(p, obj):
    tmp = p + ".tmp"; json.dump(obj, open(tmp, "w"), ensure_ascii=False, indent=1); os.replace(tmp, p)

def _flag(a, name, val=True):
    if name not in a: return None
    i = a.index(name)
    if val:
        v = a[i + 1] if i + 1 < len(a) else T.die(f"{name} needs a value"); del a[i:i + 2]; return v
    del a[i]; return True

def _today(a):
    """(day string, weekday 0=Mon, 'now' epoch). --date only allowed in dry-run."""
    ds = _flag(a, "--date")
    if ds:
        if not B.DRY_RUN: T.die("--date is only allowed in dry-run (set DRY_RUN=1)")
        t = time.mktime(time.strptime(ds, "%Y-%m-%d")) + 10 * 3600
        return ds, time.localtime(t).tm_wday, t
    n = datetime.datetime.now(PT)
    return n.strftime("%Y-%m-%d"), n.weekday(), time.time()

# ---------------- Cat Safety Quiz ----------------
def quiz_answer(pa):
    """For poll_answer updates: None if not a Safety Quiz poll, else True/False (correct)."""
    st = _jload(QSTATE, {}); p = (st.get("polls") or {}).get(str(pa.get("poll_id")))
    if not p: return None
    if time.time() - p.get("at", 0) > 24 * 3600: return False
    return list(pa.get("option_ids") or []) == [p["correct"]]

def _recap_line(st):
    h = (st.get("history") or [])
    if not h: return ""
    last = h[-1]; q = next((x for x in _jload(QBANK, []) if x["id"] == last["id"]), None)
    if not q: return ""
    first = re.split(r"(?<=[.!?]) ", q["explain"])[0]
    return f"✅ Last quiz's answer: {q['options'][q['answer']]}. {first}\n\n"

def safetyquiz(a):
    force = bool(_flag(a, "--force", False)); day, wd, now = _today(a)
    bank = _jload(QBANK, []); st = _jload(QSTATE, {"next": 1, "history": [], "polls": {}})
    if not bank: T.die("no question bank")
    if wd >= 5 and not force: T.die("weekdays only (Mon-Fri); nothing to post today", 0)
    if any(h.get("day") == day for h in st["history"] if bool(h.get("dry_run")) == bool(B.DRY_RUN)) and not force:
        T.die("limit: Safety Quiz already posted today", 1)
    if any(r.get("kind") == "safetyquiz" and r.get("day") == day for r in T.content_entries()) and not force:
        T.die("limit: Safety Quiz already posted today", 1)
    T.need_token()
    idx = (int(st.get("next", 1)) - 1) % len(bank); q = bank[idx]
    img = os.path.join(QDIR, "cards", f"q{q['id']:02d}.png")
    if not os.path.exists(img): T.die(f"missing card {img}")
    cap = (f"🐱 Cat Safety Quiz #{q['id']} · {q['topic'].title().replace(' Dm',' DM')}\n\n" + _recap_line(st) +
           "Tap your answer in the poll below 👇 The explanation shows after you vote.\n\n"
           "Admins never DM first, and nobody legit asks for your seed phrase.\n"
           "NFA · Educational only · Not affiliated with Costco Wholesale")
    if len(cap) > 1024: T.die("caption too long")
    r1 = B.send_photos([img], "growth_safetyquiz:card", caption=cap)          # no thread = General (main chat)
    if not r1.get("ok"): T.die("photo failed: " + B.redact(r1.get("description")), 1)
    res = r1.get("result"); pmid = (res[0] if isinstance(res, list) else res or {}).get("message_id")
    params = dict(chat_id=B.CHAT_ID, question=q["q"], options=[{"text": o} for o in q["options"]], type="quiz", is_anonymous=False,
                  correct_option_id=int(q["answer"]), explanation=q["explain"])
    if pmid: params["reply_parameters"] = {"message_id": pmid, "allow_sending_without_reply": True}
    r2 = B.act("sendPoll", "growth_safetyquiz:poll", **params)
    if not r2.get("ok"): T.die("poll failed: " + B.redact(r2.get("description")), 1)
    poll = (r2.get("result") or {}).get("poll") or {}; poll_id = poll.get("id") or f"dry-{q['id']}-{int(now)}"
    mid2 = (r2.get("result") or {}).get("message_id")
    if not B.DRY_RUN:
        st["polls"][str(poll_id)] = {"id": q["id"], "correct": int(q["answer"]), "at": time.time(), "message_id": mid2}
        st["history"].append({"id": q["id"], "day": day, "card_message_id": pmid, "poll_message_id": mid2, "poll_id": poll_id})
        st["next"] = idx + 2 if idx + 2 <= len(bank) else 1
        _jsave(QSTATE, st)
    T.log_content({"kind": "safetyquiz", "message_id": pmid, "poll_message_id": mid2, "text": f"Safety Quiz #{q['id']} {q['topic']}", "day": day})
    print("posted safety quiz", q["id"], pmid, mid2, "(dry-run)" if B.DRY_RUN else "")

# ---------------- native cat clip ----------------
def clip(a):
    _flag(a, "--auto", False); force = bool(_flag(a, "--force", False)); day, wd, now = _today(a)
    sched = _jload(CLIPSCHED, {"entries": []}); ents = sched.get("entries", [])
    todays = [e for e in ents if e.get("date") == day]
    if not todays: print(f"no clip scheduled for {day}; nothing posted"); return
    e = todays[0]
    if not e.get("approved"):
        print(f"clip for {day} ({e.get('id')}) is NOT approved yet (approved=false in cat_clips/schedule.json); nothing posted"); return
    if e.get("posted") and not force: print("already posted:", e["posted"]); return
    caps = dict(T.DEFAULT_CAPS); caps.update(B.CFG.get("content_caps") or {})
    if sum(1 for r in T.content_entries() if r.get("kind") == "video" and r.get("day") == day) >= int(caps.get("video", 1)) and not force:
        T.die("limit: video cap for today already reached", 1)
    hh, mm = (e.get("time") or "16:15").split(":")
    if not B.DRY_RUN and not force and now < datetime.datetime(*map(int, day.split("-")), int(hh), int(mm), tzinfo=PT).timestamp() - 600:
        T.die(f"too early: scheduled for {e.get('time')} PT (run within 10 minutes of it)", 1)
    cap = e["caption"].strip(); bad = BAD_CAPTION.search(cap)
    if bad: T.die(f"caption contains banned wording {bad.group(0)!r} (no X links, raid/like/repost asks, prices, handles)")
    if len(cap) > 1024: T.die("caption over 1024 chars")
    media = e["file"]; cover = e.get("graphic")
    if not os.path.exists(media): T.die(f"missing media file {media}")
    T.need_token()
    thread = B.topic_id("content")
    if e.get("type", "video") == "photo":
        r = B.send_photos([media], "content:clip", caption=cap, thread=thread)
        mid = ((r.get("result") or [{}])[0] if isinstance(r.get("result"), list) else (r.get("result") or {})).get("message_id")
    else:
        p = {"chat_id": B.CHAT_ID, "caption": cap, "supports_streaming": True}
        if thread: p["message_thread_id"] = int(thread)
        B.apply_thread("sendVideo", "content:clip", p)
        files = {"video": media}
        if cover and os.path.exists(cover): files["cover"] = cover; p["cover"] = "attach://cover"
        p["video"] = "attach://video"
        if B.DRY_RUN:
            B.log("WOULD_sendVideo", why="content:clip", params=B._short(dict(p, files=list(files.values())))); r = {"ok": True, "result": {"message_id": None}}
        else:
            r = B.api_files("sendVideo", files, http_timeout=180, **p)
            if not r.get("ok") and "cover" in files:      # older Bot API without `cover`: retry plain
                files.pop("cover"); p.pop("cover", None); r = B.api_files("sendVideo", files, http_timeout=180, **p)
            B.log("sendVideo", why="content:clip", params=B._short(dict(p, files=list(files.values()))), ok=r.get("ok"), error=None if r.get("ok") else r.get("description"))
        mid = (r.get("result") or {}).get("message_id")
    if not r.get("ok"): T.die("clip failed: " + B.redact(r.get("description")), 1)
    if not B.DRY_RUN:
        e["posted"] = {"message_id": mid, "at": time.strftime("%Y-%m-%d %H:%M:%S %Z")}; _jsave(CLIPSCHED, sched)
    T.log_content({"kind": "video", "message_id": mid, "text": cap[:300], "topic": "native clip " + str(e.get("id")), "day": day})
    print("posted clip", e.get("id"), mid, "(dry-run)" if B.DRY_RUN else "")
