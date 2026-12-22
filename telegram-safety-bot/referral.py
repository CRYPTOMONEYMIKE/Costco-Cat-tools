#!/usr/bin/env python3
"""'Bring a Cat' referral program: per-member Telegram invite links, joins credited to whose link was used.

bot.py calls: handles(cmd), on_command(B, msg, cmd, rest), on_join(B, cm), is_own_link(text), notice(B, msg).
Nothing here touches a wallet or the chain. On-chain checks live in predict_bot/verify_referrals.py (read-only).
Config: referral_config.json (mode off|on, hot-reloaded).  Data: referrals.json
   {"links": {uid: {url,name,created,username}}, "joins": {joiner_uid: {referrer, ts, link_name, returning, ...}}, "rejected": [...]}
Mode off = every command ignored and no joins recorded. A join is recorded only while mode is on and at/after launched_at.
Never posts anything on its own. The only replies are to a member's own /mylink or /myreferrals.
"""
import json, os, re, time, fcntl, threading

HERE = os.path.dirname(os.path.abspath(__file__))
CFG_PATH = os.path.join(HERE, "referral_config.json")
DATA_PATH = os.path.join(HERE, "referrals.json")
ACTIONS = os.path.join(HERE, "actions.log")
COMMANDS = {"mylink", "myreferrals"}
_lock = threading.Lock()
_cool = {}

def handles(cmd): return cmd in COMMANDS

def cfg():
    try:
        with open(CFG_PATH) as f: return json.load(f)
    except Exception: return {"mode": "off"}

def mode_on(): return cfg().get("mode") == "on"

class _Data:
    def __enter__(self):
        self.fd = open(DATA_PATH + ".lock", "w"); fcntl.flock(self.fd, fcntl.LOCK_EX)
        try:
            with open(DATA_PATH) as f: self.d = json.load(f)
        except Exception: self.d = {}
        for k, v in (("links", {}), ("joins", {}), ("rejected", [])): self.d.setdefault(k, v)
        return self.d
    def __exit__(self, et, ev, tb):
        if et is None:
            tmp = DATA_PATH + ".tmp"
            with open(tmp, "w") as f: json.dump(self.d, f, indent=1)
            os.replace(tmp, DATA_PATH)
        fcntl.flock(self.fd, fcntl.LOCK_UN); self.fd.close()
def data(): return _Data()

def load():
    try:
        with open(DATA_PATH) as f: return json.load(f)
    except Exception: return {"links": {}, "joins": {}, "rejected": []}

def _cooldown(key, secs):
    now = time.time()
    if now - _cool.get(key, 0) < secs: return True
    _cool[key] = now; return False

def prior_join_user_ids(before_ts):
    """User ids the bot logged as joining the group before before_ts (to spot returning members)."""
    import datetime
    seen = set()
    if not os.path.exists(ACTIONS): return seen
    with open(ACTIONS, errors="replace") as fh: lines = fh.readlines()
    for l in lines:
        if '"new_member"' not in l: continue
        try: r = json.loads(l)
        except Exception: continue
        try:
            ts = datetime.datetime.strptime(r["ts"][:19], "%Y-%m-%d %H:%M:%S").timestamp()   # box clock = user's zone
        except Exception: continue
        if ts < before_ts:
            for i in (r.get("user_ids") or ([r["user_id"]] if r.get("user_id") else [])): seen.add(int(i))
    return seen

def is_own_link(text):
    """True if text contains one of our members' referral links (so we remove it politely instead of banning for 'invite link')."""
    if not text or not mode_on(): return False
    urls = {v.get("url", "").split("//", 1)[-1] for v in load()["links"].values() if v.get("url")}
    t = text.replace("https://", "").replace("http://", "")
    return any(u and u in t for u in urls)

def notice(B, msg):
    """Delete a pasted referral link and say why. No strike."""
    mid = msg.get("message_id"); frm = msg.get("from") or {}
    B.act("deleteMessage", "referral:link_pasted", chat_id=B.CHAT_ID, message_id=mid)
    if not _cooldown(f"paste:{frm.get('id')}", 600):
        res = B.send("🐱 Invite links are for sharing outside the group, so I removed that one. Your link is still yours: type /mylink anytime.",
                     "referral:link_pasted_notice")
        B.schedule_delete((res.get("result") or {}).get("message_id"), 60)
    return "referral_link_removed"

def _create_link(B, uid, username):
    name = f"ref-{uid}"[:32]
    res = B.act("createChatInviteLink", "referral:create_link", chat_id=B.CHAT_ID, name=name)
    r = res.get("result") or {}
    url = r.get("invite_link")
    if not res.get("ok") or not url: return None
    return {"url": url, "name": name, "created": int(time.time()), "username": username}

def on_command(B, msg, cmd, rest):
    """True = handled. False = behave as if the command doesn't exist (mode off)."""
    if not mode_on(): return False
    frm = msg.get("from") or {}; uid = frm.get("id"); mid = msg["message_id"]
    if not uid or frm.get("is_bot") or msg.get("sender_chat"): return True
    c = cfg()
    with _lock:
        if cmd == "mylink":
            if _cooldown(f"mylink:{uid}", 60): return True
            with data() as d:
                link = d["links"].get(str(uid))
                if not link:
                    link = _create_link(B, uid, frm.get("username"))
                    if link: d["links"][str(uid)] = link
            if not link:
                B.send("Couldn't make your link just now. Please try again in a minute.", "command:/mylink:error", reply_to=mid)
                return True
            res = B.send("🐈 Your personal Bring a Cat link (only works for you):\n" + link["url"] +
                         "\n\nShare it outside the group, never inside it. Rules are in the pinned post. This message deletes itself soon, so copy the link now.",
                         "command:/mylink", reply_to=mid)
            B.schedule_delete((res.get("result") or {}).get("message_id"), int(c.get("link_delete_after_seconds", 180)))
            return True
        if cmd == "myreferrals":
            if _cooldown(f"myref:{uid}", 60): return True
            d = load()
            mine = [j for j in d["joins"].values() if str(j.get("referrer")) == str(uid) and not j.get("rejected")]
            B.send(f"🐈 People who joined through your link: {len(mine)}. A referral counts after the new member has held for {c.get('hold_days', 14)} days "
                   "and passes the checks in the pinned post. Nothing is automatic, and an admin confirms every reward.",
                   "command:/myreferrals", reply_to=mid)
            return True
    return False

def on_join(B, cm):
    """Record a join made through a member's referral link. Never raises into the bot loop."""
    c = cfg()
    if c.get("mode") != "on": return None
    il = cm.get("invite_link") or {}
    name = il.get("name") or ""
    u = (cm.get("new_chat_member") or {}).get("user") or {}
    joiner = u.get("id")
    if not joiner or u.get("is_bot"): return None
    m = re.fullmatch(r"ref-(\d+)", name)
    if not m: return None
    referrer = int(m.group(1))
    now = int(cm.get("date") or time.time())
    launched = c.get("launched_at") or 0
    with data() as d:
        link = d["links"].get(str(referrer))
        if not link or (il.get("invite_link") and not link["url"].startswith(il["invite_link"].rstrip(".…"))):
            d["rejected"].append({"joiner": joiner, "ts": now, "why": "unknown_link", "name": name}); return "unknown_link"
        if str(joiner) in d["joins"]:
            return "already_recorded"
        why = None
        if joiner == referrer: why = "self_referral"
        elif now < launched: why = "before_launch"
        returning = joiner in prior_join_user_ids(now - 5)
        rec = {"referrer": referrer, "ts": now, "link_name": name, "returning": returning,
               "username": u.get("username"), "first_name": (u.get("first_name") or "")[:32]}
        if why or returning:
            rec["rejected"] = why or "returning_member"
        d["joins"][str(joiner)] = rec
    B.log("referral_join", referrer=referrer, joiner=joiner, rejected=rec.get("rejected"))
    return rec.get("rejected") or "recorded"
