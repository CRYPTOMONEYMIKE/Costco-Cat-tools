#!/usr/bin/env python3
"""Approved Telegram extras (Mike, Dec 16 2026: "Do all suggestions to achieve goals").

  tg.py extras status
  tg.py extras weekend-recap [--live] [--date YYYY-MM-DD]   Sat/Sun ~11 AM PT, Crypto Class topic, once per weekend
  tg.py extras day2 [--live] [--date YYYY-MM-DD]            day after a join, 8 AM-9 PM PT, Announcements, once per member
  tg.py extras quieter [--live]                             one-time heads-up, Announcements
  tg.py extras kit-share [--live]                           one-time Welcome Kit share for non-holders, Announcements + 2 graphics
  tg.py extras due [--live]                                 post only the scheduled ones whose window is open now

DRY-RUN BY DEFAULT. Nothing is sent unless --live is passed (and DRY_RUN is not forced on).
Standing rule (Dec 13): General is for conversation; automated posts go in their own topics.
Only the weekday Safety Quiz stays in General. These extras never post to General.
The two one-time notes (quieter, kit-share) are never sent by `due`; they need an explicit command.
"""
import datetime, json, os, sys, time
from zoneinfo import ZoneInfo

HERE = os.path.dirname(os.path.abspath(__file__))
PT = ZoneInfo("America/Dawson_Creek")  # box clock, UTC-7, matches current BC PT
STATE = os.path.join(HERE, "extras_state.json")
CFG_PATH = os.path.join(HERE, "extras_config.json")
BANK = os.path.join(HERE, "safety_quiz", "bank.json")
QSTATE = os.path.join(HERE, "safety_quiz", "state.json")
BOT_OUT = os.path.join(HERE, "bot.out")
KIT_IMGS = [
    os.path.join(HERE, "growth_rollout_2026-12-12", "extras", "welcome_kit_safe_buy_card.png"),
    os.path.join(HERE, "growth_rollout_2026-12-12", "extras", "cat_club_pfp.png"),
]

DEFAULT_CFG = {
    "enabled": {
        "weekend_recap": True,
        "day2": True,
        "quieter": True,
        "kit_share": True,
    },
    "topics": {
        "weekend_recap": "crypto_class",
        "day2": "announcements",
        "quieter": "announcements",
        "kit_share": "announcements",
    },
}

QUIETER = """📦 A quieter warehouse

We're posting a bit less so the good stuff is easier to find: the morning recap, the 10 AM Cat Safety Quiz on weekdays, Crypto Class at 11 AM, and a cat clip in the afternoon.

Less noise, more room to chat. What would you like to see more of here?

NFA · Not affiliated with Costco Wholesale"""

KIT = """🐈 Know someone new to crypto?

The Costco Cat Welcome Kit is free to share, and you don't need to hold anything to send it:
1. The Buy Safely card: 5 quick checks before buying any coin.
2. The Costco Cat Club profile picture.

A line you can send with it: "Costco Cat is a friendly meme community with free crypto safety tools and daily lessons. Come say hi."

Brought a friend? Say so here and we'll give you a shoutout 👋

Admins never DM first. Never share your seed phrase.
NFA. Not affiliated with Costco Wholesale."""

DAY2 = """Hey {names}, glad you found the warehouse 🐈

Quick one: are you new to crypto, or have you been around a while? Either way, the pinned 📌 Start Here post has the 4 easy first steps, and the weekday Cat Safety Quiz is one tap.

Lurking is fine too."""


def jload(p, d):
    try:
        return json.load(open(p))
    except Exception:
        return d


def jsave(p, obj):
    tmp = p + ".tmp"
    json.dump(obj, open(tmp, "w"), ensure_ascii=False, indent=1)
    os.replace(tmp, p)


def cfg():
    c = json.loads(json.dumps(DEFAULT_CFG))
    got = jload(CFG_PATH, {})
    for k in ("enabled", "topics"):
        c[k].update(got.get(k) or {})
    return c


def state():
    return jload(STATE, {"weekend_recap": {}, "day2": {}, "quieter": None, "kit_share": None})


def now_pt(date_override=None):
    if date_override:
        d = datetime.datetime.strptime(date_override, "%Y-%m-%d")
        return d.replace(hour=11, minute=0, tzinfo=PT)
    return datetime.datetime.now(PT)


def topic(role):
    import bot
    tid = bot.topic_id(role)
    if not tid:
        raise SystemExit(f"topic role {role!r} is not known; refusing to post to General")
    return int(tid)


def answer_line(q):
    first = q["explain"].split(". ")[0].rstrip(".")
    return f"{q['topic'].title().replace(' Dm', ' DM')}: {first}."


def week_answers(day):
    """Quiz answers posted Mon-Fri of the week containing `day`."""
    bank = {q["id"]: q for q in jload(BANK, [])}
    hist = jload(QSTATE, {}).get("history") or []
    monday = day - datetime.timedelta(days=day.weekday())
    friday = monday + datetime.timedelta(days=4)
    lines, seen = [], set()
    for h in hist:
        if h.get("dry_run"):
            continue
        try:
            d = datetime.date.fromisoformat(h["day"])
        except Exception:
            continue
        if monday <= d <= friday and h.get("id") in bank and h["id"] not in seen:
            seen.add(h["id"])
            lines.append(answer_line(bank[h["id"]]))
    return lines


def weekend_text(day):
    lines = week_answers(day)
    body = "\n".join(f"• {x}" for x in lines) if lines else "• (no weekday quizzes recorded this week)"
    return (
        "🐱 This week's Cat Safety Quiz answers\n\n"
        + body
        + "\n\nWhich one was new to you? And what's one crypto safety question you'd like the next quiz to cover? Reply below 👇\n\n"
        "Admins never DM first, and nobody legit asks for your seed phrase.\n"
        "NFA · Educational only · Not affiliated with Costco Wholesale"
    ), lines


def joins():
    """user_id -> first join datetime PT, from bot.out new_member lines."""
    out = {}
    if not os.path.exists(BOT_OUT):
        return out
    for line in open(BOT_OUT, errors="replace"):
        if '"new_member"' not in line:
            continue
        try:
            rec = json.loads(line)
        except Exception:
            continue
        if rec.get("dry_run"):
            continue
        ids = rec.get("user_ids") or ([rec["user_id"]] if rec.get("user_id") else [])
        ts = rec.get("ts", "")[:19]
        try:
            when = datetime.datetime.strptime(ts, "%Y-%m-%d %H:%M:%S").replace(tzinfo=PT)
        except Exception:
            continue
        for uid in ids:
            uid = str(int(uid))
            if uid not in out or when < out[uid]:
                out[uid] = when
    return out


def display_name(uid, live):
    if not live:
        return None
    import bot
    r = bot.api("getChatMember", chat_id=bot.CHAT_ID, user_id=int(uid))
    u = ((r or {}).get("result") or {}).get("user") or {}
    name = (u.get("first_name") or "").strip()
    if not name or bot.SAFE_NAME.search(name):
        return None
    return name


def preview(kind, text, thread, extra=None):
    print(json.dumps({"dry_run": True, "kind": kind, "thread_id": thread, "text": text, **(extra or {})}, ensure_ascii=False, indent=1))


def send_text(text, why, thread):
    import bot
    return bot.send(text, why, thread=thread)


def cmd_weekend(live, day_s, force_window=False):
    c = cfg()
    if not c["enabled"].get("weekend_recap"):
        print("weekend_recap disabled"); return 0
    now = now_pt(day_s)
    if now.weekday() < 5:
        print("weekend_recap: weekends only; nothing to post"); return 0
    if not day_s and not force_window and not (10 <= now.hour < 13):
        print(f"weekend_recap: outside the ~11 AM PT window (now {now:%H:%M} PT)"); return 0
    sat = (now.date() - datetime.timedelta(days=now.weekday() - 5)).isoformat()
    st = state()
    if sat in (st.get("weekend_recap") or {}):
        print(f"weekend_recap: already posted for weekend of {sat}"); return 0
    text, lines = weekend_text(now.date())
    thread = topic(c["topics"]["weekend_recap"])
    if not lines:
        print("weekend_recap: no weekday quiz answers this week; not posting"); return 0
    if not live:
        preview("weekend_recap", text, thread, {"weekend_of": sat, "answers": len(lines)})
        return 0
    res = send_text(text, "extras_weekend_recap", thread)
    mid = (res.get("result") or {}).get("message_id")
    print("weekend_recap:", res.get("ok"), mid, res.get("description") or "")
    if res.get("ok") and mid:
        st.setdefault("weekend_recap", {})[sat] = {"message_id": mid, "thread_id": thread, "at": now.isoformat()}
        jsave(STATE, st)
        return 0
    return 1


def cmd_day2(live, day_s):
    c = cfg()
    if not c["enabled"].get("day2"):
        print("day2 disabled"); return 0
    now = now_pt(day_s)
    if not day_s and not (8 <= now.hour < 21):
        print(f"day2: outside 8 AM-9 PM PT (now {now:%H:%M} PT)"); return 0
    yesterday = (now.date() - datetime.timedelta(days=1)).isoformat()
    st = state()
    done = st.setdefault("day2", {})
    due = []
    for uid, when in joins().items():
        if when.date().isoformat() == yesterday and uid not in done:
            due.append(uid)
    if not due:
        print(f"day2: no new members from {yesterday} waiting for a nudge"); return 0
    names = []
    for uid in due:
        n = display_name(uid, live)
        names.append(n or "there")
    # one group nudge listing everyone due, still once per member
    shown = ", ".join(dict.fromkeys(names))
    text = DAY2.replace("{names}", shown)
    thread = topic(c["topics"]["day2"])
    if not live:
        preview("day2", text, thread, {"joined": yesterday, "user_ids": due})
        return 0
    res = send_text(text, "extras_day2", thread)
    mid = (res.get("result") or {}).get("message_id")
    print("day2:", res.get("ok"), mid, res.get("description") or "")
    if res.get("ok") and mid:
        for uid in due:
            done[uid] = {"message_id": mid, "thread_id": thread, "at": now.isoformat(), "joined": yesterday}
        jsave(STATE, st)
        return 0
    return 1


def cmd_once(kind, text, live, images=None):
    c = cfg()
    if not c["enabled"].get(kind):
        print(f"{kind} disabled"); return 0
    st = state()
    if st.get(kind):
        print(f"{kind}: already posted {st[kind]}"); return 0
    thread = topic(c["topics"][kind])
    if not live:
        preview(kind, text, thread, {"images": images or []})
        return 0
    import bot
    if images:
        missing = [p for p in images if not os.path.exists(p)]
        if missing:
            print("missing images", missing); return 1
        res = bot.send_photos(images, "extras_" + kind, caption=text, thread=thread)
        r = res.get("result")
        mid = (r[0] if isinstance(r, list) else r or {}).get("message_id")
    else:
        res = send_text(text, "extras_" + kind, thread)
        mid = (res.get("result") or {}).get("message_id")
    print(kind + ":", res.get("ok"), mid, res.get("description") or "")
    if res.get("ok") and mid:
        st[kind] = {"message_id": mid, "thread_id": thread, "at": datetime.datetime.now(PT).isoformat()}
        jsave(STATE, st)
        return 0
    return 1


def cmd_status():
    c = cfg()
    st = state()
    now = datetime.datetime.now(PT)
    print(json.dumps({
        "now_pt": now.strftime("%Y-%m-%d %H:%M PT"),
        "enabled": c["enabled"],
        "topics": c["topics"],
        "state": st,
        "weekend_answers_this_week": week_answers(now.date()),
        "joins_yesterday": [uid for uid, w in joins().items() if w.date() == (now.date() - datetime.timedelta(days=1))],
    }, ensure_ascii=False, indent=1))
    return 0


def main(argv):
    live = "--live" in argv
    argv = [a for a in argv if a != "--live"]
    day_s = None
    if "--date" in argv:
        i = argv.index("--date")
        day_s = argv[i + 1]
        del argv[i:i + 2]
        if live:
            raise SystemExit("--date is dry-run only")
    if not live:
        os.environ["DRY_RUN"] = "1"
    sys.path.insert(0, HERE)
    cmd = argv[0] if argv else "status"
    if cmd == "status":
        return cmd_status()
    if cmd == "weekend-recap":
        return cmd_weekend(live, day_s)
    if cmd == "day2":
        return cmd_day2(live, day_s)
    if cmd == "quieter":
        return cmd_once("quieter", QUIETER, live)
    if cmd == "kit-share":
        return cmd_once("kit_share", KIT, live, KIT_IMGS)
    if cmd == "due":
        rc = cmd_weekend(live, day_s)
        rc = cmd_day2(live, day_s) or rc
        print("due: one-time notes (quieter, kit-share) are not auto-posted")
        return rc
    raise SystemExit(__doc__)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
