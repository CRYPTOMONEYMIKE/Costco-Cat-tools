#!/usr/bin/env python3
"""/caption Cat Caption Contest for the Costco Cat ($CCAT) group bot (Dec 30 2026).

A weekly, members-only, points-free caption contest that runs itself, so it no longer needs hand-posted entries:
- Each week (Monday to Sunday, Pacific time) has one funny Costco Cat scene to caption ("prompt"). A built-in list of
  scenes rotates by week; an admin can set a custom one with /captionprompt <text> (admins, private chat).
- Members send ONE caption a week in a private chat with the bot (tap Enter, then type it). It can be changed until
  it gets its first vote. Captions are checked before anyone sees them: 3-120 characters, no links, no @mentions, no
  wallet/contract addresses, no phone numbers, no promo/scam wording, no swearing. A seed phrase or private key is
  deleted and never echoed (dm_secret_guard + bip39_ratio + guided_tools._secret).
- With require_approval on (default), new captions wait in an admin review queue (/captionreview: Approve / Reject)
  and only approved captions can be voted on or shown in the group.
- Voting is in the private chat with buttons: one vote per member per week (can be moved until the week ends), never
  for your own caption, shown in a different shuffled order for each voter so position doesn't decide it.
- Standings: top captions with vote counts plus last week's winner. Authors appear only as a random cat nickname
  per entry, never a name. In the group, /caption only replies with a button to the private chat (per-user
  cooldown) and /captionboard posts the standings, rate-limited per user AND for the whole group.
- Privacy: data/caption_contest.json (chmod 600) keeps Telegram user ids only (no names), last 6 weeks only. Admins see
  the winner's user id in their private chat so a prize can be arranged; it is never posted in the group.
v2 (Dec 30 2026, Kepler #2 review fixes): Approve/Reject/Remove buttons carry a hash of the caption text, so an admin
can never approve text they did not see; admins can remove approved captions and clear last week's winner; the filter
folds look-alike characters and matches whole words; in public mode only members of the main group can enter or vote.
Hooks into guided_tools.py (KEY, COMMANDS, MENU_BUTTON, mode(), run(), RUN_ON_OPEN) plus CALLBACK_PREFIX/on_callback.
Typed captions arrive through guided_tools' DM prompt (dm_waiting), so /cancel works like every other tool. Offline.
"""
import hashlib
import json
import os
import random
import re
import secrets
import sys
import tempfile
import threading
import time
import unicodedata
from datetime import datetime, timedelta

try:
    import fcntl
except ImportError:  # pragma: no cover - non-POSIX
    fcntl = None
try:
    from zoneinfo import ZoneInfo
    TZ = ZoneInfo("America/Vancouver")
except Exception:  # noqa: BLE001
    TZ = None

HERE = os.path.dirname(os.path.abspath(__file__))
KEY = "captions"
COMMANDS = ("caption", "captions", "catcaptions", "captionboard", "captionprompt", "captionreview")
ADMIN_COMMANDS = ("captionprompt", "captionreview")
CALLBACK_PREFIX = "cap:"
CFG_PATH = os.path.join(HERE, "config.json")
STATE_PATH = os.path.join(HERE, "data", "caption_contest.json")
DEFAULTS = {"mode": "off", "require_approval": True, "user_cooldown_seconds": 20, "board_user_cooldown_seconds": 120,
            "board_group_cooldown_seconds": 900, "entry_cooldown_seconds": 30, "group_cooldown_seconds": 60,
            "member_cache_seconds": 300}
COOLDOWN_LIMITS = (0.0, 86400.0)
MOD_EXEMPT = False
RUN_ON_OPEN = True
BOT_USERNAME = "CostcopussycatCCAT_bot"
ICON = "\U0001F3A8"
NAME = "Cat Caption Contest"
MENU_BUTTON = {"text": ICON + " Cat Caption Contest", "callback_data": KEY + ":open"}
FOOTER = "Just for fun. No entry fee, no money or crypto prizes. Not affiliated with Costco Wholesale."
MIN_LEN, MAX_LEN = 3, 120
PROMPT_MAX = 200
WEEKS_KEPT = 6
MAX_ENTRIES_PER_WEEK = 500
PAGE = 5
BOARD_TOP = 5
WAIT_SECONDS = 600
TAP_GAP_SECONDS = 0.6
NICK_ADJ = ("Sleepy", "Brave", "Fluffy", "Sneaky", "Lucky", "Zoomy", "Chonky", "Clever", "Cozy", "Speedy", "Grumpy",
            "Happy", "Bold", "Calm", "Sassy", "Witty", "Jolly", "Swift", "Snuggly", "Mighty")
NICK_NOUN = ("Samples", "Rotisserie", "Hot Dog", "Bulk", "Cart", "Receipt", "Membership", "Checkout", "Pallet",
             "Muffin", "Churro", "Pizza", "Aisle", "Freezer", "Coupon", "Gas Bar")
PROMPTS = (
    "Costco Cat finds the very last rotisserie chicken... and someone else grabs it too.",
    "Costco Cat at the checkout when the cashier says the membership expired yesterday.",
    "Costco Cat discovers the free samples aisle for the first time.",
    "Costco Cat tries to fit a 48-pack of paper towels into a tiny car.",
    "Costco Cat checking the $CCAT chart at 3 AM in the furniture section.",
    "Costco Cat when the hot dog combo is still $1.50.",
    "Costco Cat guarding the cart while the humans look at TVs.",
    "Costco Cat when someone in the group asks \"wen moon?\" for the tenth time today.",
    "Costco Cat seeing a fake \"support\" DM pop up.",
    "Costco Cat riding the flatbed cart through the warehouse.",
    "Costco Cat after buying a 5-year supply of cat food in one trip.",
    "Costco Cat at the exit when they check the receipt.",
)
_URL_RE = re.compile(r"(?i)(https?://|www\.|t\.me/|telegram\.me|\b[a-z0-9-]+\.(com|io|xyz|net|org|app|fun|gg|ai|"
                     r"finance|live|link|site|online|top|info|biz|ly|cc)\b)")
# short TLDs that are also ordinary words: only a link when written in lower case ("visit x.so", not "chicken.So sad")
_URL_SHORT_RE = re.compile(r"(?i:\b[a-z0-9-]+)\.(me|co|so|to)\b")
_DOTWORD_RE = re.compile(r"(?i)\s*(?:\[\s*dot\s*\]|\(\s*dot\s*\)|\bdot\b|\bd0t\b)\s*")
_MENTION_RE = re.compile(r"@\w{3,}")
_B58_RE = re.compile(r"[1-9A-HJ-NP-Za-km-z]{32,44}")
_HEX_RE = re.compile(r"(?i)(?<![0-9a-z])(?:0x)?[0-9a-f]{40,64}(?![0-9a-z])")
_CHUNK_RE = re.compile(r"(?<![0-9A-Za-z])(?:[0-9A-Za-z]{2,8}[ .\-]){3,}[0-9A-Za-z]{2,8}(?![0-9A-Za-z])")
_DECIMAL_RE = re.compile(r"(?<![\d.])\d*\.\d+(?!\.?\d)")
_PHONE_RE = re.compile(r"(?:\d[\s().-]*){7,}")
_PROMO_RE = re.compile(r"(?i)\b(dm me|inbox me|message me|giveaway|presale|pre-sale|whitelist|airdrop|claim (now|here|your)|"
                       r"join my|my channel|my group|promo code|discount code|guaranteed|100x|1000x|send (sol|eth|btc|usdt)|"
                       r"seed phrase|recovery phrase|private key|wallet connect)\b")
_SWEAR_RE = re.compile(r"(?i)(f+[uv*]+c+k|\bf+c+k|\bsh[i1!]t|\bc+u+n+t|\bn[i1]gg(?!l)\w*|\bf[a@]gg?(ot)?s?\b|\bretard(ed|s)?\b|"
                       r"p[o0]rn|\bnudes?\b|n[a@]zi|\brap(e|ed|ist)\b|wh[o0]re|b[i1]tch|\bd[i1]ck(s|head|heads)?\b|"
                       r"pussy(?!\s*cat)|\bc[o0]cks?\b|\bkys\b|\bass(hole|holes|hat|hats)?\b|\bslut(s|ty)?\b|"
                       r"\bbastard(s)?\b|\btwat(s)?\b|\bwank\w*|\bdumbass\b|\bjackass\b)")
_CB_RE = re.compile(r"^cap:(home|how|enter|board|delete|deleteyes|review|approved:(\d{1,3})|clearwin|clearwinyes|"
                    r"vote:(\d{1,3})|pick:([0-9a-f]{8})|"
                    r"ok:([0-9a-f]{8}):([0-9a-f]{8})|no:([0-9a-f]{8}):([0-9a-f]{8})|rm:([0-9a-f]{8}):([0-9a-f]{8}))$")
# look-alike letters from other scripts (Cyrillic, Greek, etc.) folded to Latin before the checks (M2)
_CONFUSABLES = str.maketrans({
    "\u0430": "a", "\u0410": "A", "\u03b1": "a", "\u0251": "a",
    "\u0435": "e", "\u0415": "E", "\u03b5": "e",
    "\u043e": "o", "\u041e": "O", "\u03bf": "o", "\u039f": "O", "\u0585": "o",
    "\u0440": "p", "\u0420": "P", "\u03c1": "p",
    "\u0441": "c", "\u0421": "C",
    "\u0443": "y", "\u0423": "Y", "\u03b3": "y",
    "\u0445": "x", "\u0425": "X", "\u03c7": "x",
    "\u0456": "i", "\u0406": "I", "\u03b9": "i", "\u0131": "i",
    "\u0458": "j", "\u0408": "J",
    "\u0455": "s", "\u0405": "S",
    "\u04bb": "h", "\u043d": "H", "\u041d": "H", "\u03b7": "n",
    "\u043a": "k", "\u041a": "K", "\u03ba": "k",
    "\u043c": "m", "\u041c": "M", "\u03bc": "m",
    "\u0442": "t", "\u0422": "T", "\u03c4": "t",
    "\u0432": "b", "\u0412": "B", "\u03b2": "b",
    "\u0501": "d", "\u051b": "q", "\u0261": "g", "\u0269": "i",
    "\u0475": "v", "\u03bd": "v", "\u051d": "w",
    "\u0433": "r", "\u0454": "e",
    "\u3002": ".", "\uff0e": ".", "\uff61": ".", "\u2024": ".", "\u2027": ".", "\u00b7": ".", "\u2219": ".",
    "\u2044": "/", "\u2215": "/", "\uff0f": "/",
})
_lock = threading.RLock()
_user_locks = {}
_last_tap = {}
_cool = {}
_board_last = {"t": None}
_group_btn_last = {"t": None}
_member_cache = {}     # uid -> (is_member, expires_monotonic)   M4
_enter_week = {}       # uid -> week key when Enter was tapped   L3
_enter_chat = {}       # uid -> DM chat id, for notices


def cfg():
    c = dict(DEFAULTS)
    try:
        with open(CFG_PATH, encoding="utf-8") as f:
            top = json.load(f)
        section = top.get("caption_contest") if isinstance(top, dict) else None
        if isinstance(section, dict):
            c.update(section)
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("caption contest config read failed: %s\n" % type(e).__name__)
    return c


def mode():
    m = str(cfg().get("mode", "off")).lower()
    return m if m in ("off", "admins", "public") else "off"


def is_on():
    return mode() == "public"


def handles(cmd):
    return cmd in COMMANDS and mode() in ("admins", "public")


def _is_admin(B, frm):
    try:
        return bool(B.is_privileged({"from": frm or {}}))
    except Exception:  # noqa: BLE001
        return False


def allowed(B, frm):
    m = mode()
    if m == "public":
        return True
    return m == "admins" and _is_admin(B, frm)


MEMBER_STATUSES = ("creator", "administrator", "member")
NOT_MEMBER_TEXT = ("The Cat Caption Contest is for members of the Costco Cat group. Join the group first, then type "
                   "/caption here again.")
CHECK_FAILED_TEXT = "I couldn't check your group membership just now. Please try /caption again in a minute."


def _group_id(B):
    gid = getattr(B, "CHAT_ID", None)
    if gid is None:
        try:
            gid = int(json.load(open(CFG_PATH, encoding="utf-8")).get("chat_id"))
        except Exception:  # noqa: BLE001
            gid = None
    return gid


def _get_chat_member(B, gid, uid):
    fn = getattr(B, "api", None)
    if not callable(fn):
        try:
            import bot
            fn = bot.api
        except Exception:  # noqa: BLE001
            return None
    return fn("getChatMember", http_timeout=8, chat_id=gid, user_id=uid)


def is_group_member(B, uid):
    """M4: True / False, or None when Telegram couldn't be asked. Cached for member_cache_seconds (default 5 min)."""
    now = time.monotonic()
    with _lock:
        hit = _member_cache.get(uid)
        if hit and hit[1] > now:
            return hit[0]
    gid = _group_id(B)
    if gid is None:
        return None
    try:
        res = _get_chat_member(B, gid, uid)
    except Exception:  # noqa: BLE001
        res = None
    if not isinstance(res, dict) or not res.get("ok") or not isinstance(res.get("result"), dict):
        return None
    r = res["result"]
    st = r.get("status")
    ok = st in MEMBER_STATUSES or (st == "restricted" and r.get("is_member") is True)
    try:
        secs = float(cfg().get("member_cache_seconds", 300))
    except (TypeError, ValueError):
        secs = 300.0
    secs = max(0.0, min(secs, 3600.0))
    with _lock:
        if len(_member_cache) > 5000:
            _member_cache.clear()
        _member_cache[uid] = (ok, now + secs)
    return ok


def member_gate(B, frm):
    """M4: in public mode, non-admins must be in the main group to enter, vote or open the contest in DM.
    Returns None if allowed, else the message to show."""
    if mode() != "public" or _is_admin(B, frm):
        return None
    uid = (frm or {}).get("id")
    res = is_group_member(B, uid)
    if res is True:
        return None
    return NOT_MEMBER_TEXT if res is False else CHECK_FAILED_TEXT


def require_approval():
    return cfg().get("require_approval", True) is not False


def prompt_text():
    return ICON + " " + NAME + ": send your caption as your next message (3-120 characters, no links)."


def redact_for_log(text):
    s = str(text or "").strip()
    m = re.match(r"(?i)^/(caption|captions|catcaptions|captionboard|captionprompt|captionreview)(?:@\w+)?(?![A-Za-z0-9_])(.*)$", s, re.S)
    if m and m.group(2).strip():
        return "/" + m.group(1).lower() + " [input not logged]"
    return None


def mod_input_ok(rest):
    return False


def deep_link():
    return "https://t.me/%s?start=%s" % (BOT_USERNAME, KEY)


# ---------- time ----------
def _now():
    return time.time()


def today(ts=None):
    ts = _now() if ts is None else ts
    if TZ is not None:
        return datetime.fromtimestamp(ts, TZ).date()
    return (datetime.utcfromtimestamp(ts) - timedelta(hours=_pacific_offset_hours(ts))).date()


def _nth_sunday(year, month, nth):
    d = datetime(year, month, 1)
    first = 1 + (6 - d.weekday()) % 7
    return first + 7 * (nth - 1)


def _pacific_offset_hours(ts):
    """L8: hours behind UTC for Pacific time, with US/Canada DST (2nd Sunday of March to 1st Sunday of November),
    used only when zoneinfo is missing."""
    utc = datetime.utcfromtimestamp(ts)
    y = utc.year
    start = datetime(y, 3, _nth_sunday(y, 3, 2), 10)    # 02:00 PST = 10:00 UTC
    end = datetime(y, 11, _nth_sunday(y, 11, 1), 9)     # 02:00 PDT = 09:00 UTC
    return 7 if start <= utc < end else 8


def week_key(d=None):
    y, w, _ = (d or today()).isocalendar()
    return "%d-W%02d" % (y, w)


def last_week_key(d=None):
    return week_key((d or today()) - timedelta(days=7))


def default_prompt(wk):
    """L4: rotate through the scenes by ISO week number, so the same scene never runs two weeks in a row."""
    m = re.match(r"^(\d{4})-W(\d{2})$", str(wk or ""))
    if not m:
        n = int(hashlib.sha256(str(wk).encode()).hexdigest(), 16)
        return PROMPTS[n % len(PROMPTS)]
    year, week = int(m.group(1)), int(m.group(2))
    n = sum(datetime(y, 12, 28).isocalendar()[1] for y in range(2026, year)) + week if year >= 2026 else week
    return PROMPTS[n % len(PROMPTS)]


# ---------- caption checks ----------
def clean_text(text):
    s = unicodedata.normalize("NFKC", str(text or ""))
    s = s.translate(_CONFUSABLES)
    s = unicodedata.normalize("NFKC", s)
    s = re.sub(r"\s+", " ", s)
    s = "".join(ch for ch in s if unicodedata.category(ch)[0] != "C")
    return re.sub(r" +", " ", s).strip()


def _looks_address(s):
    """A 32-44 char Base58 run that contains a digit (M3: a long run of letters like "Nooooo..." is not an address)."""
    return any(any(c.isdigit() for c in tok) for tok in _B58_RE.findall(s))


def _looks_split_address(s):
    """M2: an address or hex string split into short groups with spaces, dots or dashes."""
    for run in _CHUNK_RE.findall(s):
        joined = re.sub(r"[ .\-]", "", run)
        if _looks_address(joined) or (len(joined) >= 32 and re.fullmatch(r"(?i)[0-9a-f]+", joined)
                                      and any(c.isdigit() for c in joined)):
            return True
        if 32 <= len(joined) <= 44 and re.fullmatch(r"[1-9A-HJ-NP-Za-km-z]+", joined) and \
                any(c.isupper() for c in joined) and any(c.islower() for c in joined) and " " not in run.strip():
            return True
    return False


def _mixed_scripts(s):
    """True if one word mixes Latin letters with letters from another script (a look-alike trick)."""
    for word in re.findall(r"\w+", s):
        scripts = set()
        for ch in word:
            if ch.isalpha():
                name = unicodedata.name(ch, "")
                scripts.add(name.split(" ")[0] if name else "?")
        if len(scripts) > 1:
            return True
    return False


def text_hash(text):
    """Short hash of a caption's text, bound into the admin review buttons (H1)."""
    return hashlib.sha256(str(text or "").encode("utf-8")).hexdigest()[:8]


def check_caption(text, limit=MAX_LEN, lo=MIN_LEN):
    """Returns (clean caption, None) or (None, reason shown to the member)."""
    raw = str(text or "")
    if len(raw) > 2000:
        return None, "That's way too long. Keep it under %d characters." % limit
    s = clean_text(raw)
    if len(s) < lo:
        return None, "That's too short. Give it at least %d characters." % lo
    if len(s) > limit:
        return None, "That's %d characters. Keep it to %d or less." % (len(s), limit)
    if _mixed_scripts(unicodedata.normalize("NFKC", raw)):
        return None, "Please use normal letters only (no look-alike characters from other alphabets)."
    dotted = _DOTWORD_RE.sub(".", s)
    if _URL_RE.search(s) or _URL_RE.search(dotted) or _URL_SHORT_RE.search(s) or _URL_SHORT_RE.search(dotted):
        return None, "No links or website names in captions, please."
    if _MENTION_RE.search(s):
        return None, "No @mentions in captions, please."
    if _looks_address(s) or _HEX_RE.search(s) or _looks_split_address(s):
        return None, "No wallet or contract addresses in captions, please."
    if _PHONE_RE.search(_DECIMAL_RE.sub(" ", s)):
        return None, "No phone numbers or long number strings in captions, please."
    if _PROMO_RE.search(s):
        return None, "Captions can't include promo, giveaway or wallet wording. Keep it funny!"
    if _SWEAR_RE.search(s):
        return None, "Let's keep it family friendly. Try another caption."
    return s, None


# ---------- storage ----------
def _empty():
    return {"version": 2, "weeks": {}, "prompts": {}, "notices": {}}


def _notices(d):
    n = d.get("notices")
    if not isinstance(n, dict):
        n = d["notices"] = {}
    return n


def add_notice(d, uid, text):
    """Queue a short DM for a member (delivered the next time they use the contest, or right away by the caller)."""
    n = _notices(d)
    lst = n.get(str(uid))
    if not isinstance(lst, list):
        lst = n[str(uid)] = []
    if text not in lst:
        lst.append(text)
    del lst[:-5]


def pop_notices(d, uid):
    lst = _notices(d).pop(str(uid), None)
    return [x for x in lst if isinstance(x, str)] if isinstance(lst, list) else []


def expire_old_pending(d, wk=None):
    """L2: captions still pending when their week ended can't be voted on any more. Mark them rejected (expired) and
    queue a DM for the author. Returns [(uid, text)] of the notices added."""
    wk = wk or week_key()
    out = []
    for k in sorted(d.get("weeks", {})):
        if k >= wk or not isinstance(d["weeks"][k], dict):
            continue
        w = _week(d, k)
        for e in w["entries"].values():
            if e["status"] == "pending":
                e["status"] = "rejected"
                e["expired"] = True
                note = "Your caption for week %s (\u201C%s\u201D) was still waiting for review when the week ended, so it " \
                       "didn't enter the contest. You can enter again this week!" % (k, e["text"])
                add_notice(d, e["uid"], note)
                out.append((e["uid"], note))
    return out


def _load():
    try:
        with open(STATE_PATH, encoding="utf-8") as f:
            d = json.load(f)
        if isinstance(d, dict) and isinstance(d.get("weeks"), dict):
            d.setdefault("prompts", {})
            d.setdefault("notices", {})
            if not isinstance(d["prompts"], dict):
                d["prompts"] = {}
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
        sys.stderr.write("caption contest: state file unreadable (%s), moved aside\n" % type(e).__name__)
        return _empty()


def _save(d):
    folder = os.path.dirname(STATE_PATH)
    os.makedirs(folder, exist_ok=True)
    keep = sorted(d["weeks"])[-WEEKS_KEPT:]
    d["weeks"] = {k: d["weeks"][k] for k in keep}
    d["prompts"] = {k: v for k, v in d["prompts"].items() if k in keep or k >= (keep[-1] if keep else "")}
    fd, tmp = tempfile.mkstemp(prefix=".caption_contest_", dir=folder)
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


def _week(d, wk):
    w = d["weeks"].get(wk)
    if not isinstance(w, dict):
        w = d["weeks"][wk] = {"entries": {}, "votes": {}}
    if not isinstance(w.get("entries"), dict):
        w["entries"] = {}
    if not isinstance(w.get("votes"), dict):
        w["votes"] = {}
    for eid in [e for e, v in w["entries"].items() if not (isinstance(v, dict) and re.match(r"^[0-9a-f]{8}$", str(e))
                                                            and isinstance(v.get("uid"), int) and isinstance(v.get("text"), str)
                                                            and v.get("status") in ("pending", "approved", "rejected"))]:
        w["entries"].pop(eid, None)
    w["votes"] = {k: v for k, v in w["votes"].items() if isinstance(v, str) and v in w["entries"]}
    return w


def transact(fn):
    """Run fn(state) under the thread + file lock and save. Returns what fn returns."""
    with _lock, _FileLock():
        d = _load()
        expire_old_pending(d)
        res = fn(d)
        _save(d)
        return res


def snapshot():
    with _lock, _FileLock():
        d = _load()
        if expire_old_pending(d):
            _save(d)
        return d


def prompt_for(d, wk):
    p = d.get("prompts", {}).get(wk)
    return p if isinstance(p, str) and p else default_prompt(wk)


def nickname(n):
    n = int(n or 0)
    a = NICK_ADJ[n % len(NICK_ADJ)]
    b = NICK_NOUN[(n // len(NICK_ADJ)) % len(NICK_NOUN)]
    return "%s %s Cat #%02d" % (a, b, (n // (len(NICK_ADJ) * len(NICK_NOUN))) % 100)


def own_entry(w, uid):
    for eid, e in w["entries"].items():
        if e["uid"] == uid:
            return eid, e
    return None, None


def tally(w):
    counts = {eid: 0 for eid, e in w["entries"].items() if e["status"] == "approved"}
    for _voter, eid in w["votes"].items():
        if eid in counts:
            counts[eid] += 1
    return counts


def standings(w):
    counts = tally(w)
    rows = [(eid, w["entries"][eid], n) for eid, n in counts.items()]
    rows.sort(key=lambda r: (-r[2], r[1].get("ts", 0), r[0]))
    return rows


# ---------- actions (pure, on a loaded state) ----------
def submit(d, wk, uid, text):
    """Returns (status, message). status: ok | bad | locked | full."""
    cap, why = check_caption(text)
    if cap is None:
        return "bad", why
    w = _week(d, wk)
    eid, e = own_entry(w, uid)
    approve = not require_approval()
    if e is not None:
        if tally(w).get(eid, 0) > 0:
            return "locked", "Your caption already has votes, so it's locked in for this week."
        if e["text"] == cap and e["status"] in ("pending", "approved"):
            return "ok", "That's already your caption, so nothing changed."
        # H1: any change to the text bumps the revision, so review buttons drawn for the old text stop working.
        e.update(text=cap, status="approved" if approve else "pending", ts=int(_now()), rev=int(e.get("rev", 1) or 1) + 1)
        e.pop("expired", None)
        e.pop("removed", None)
        return "ok", "Caption updated!"
    if len(w["entries"]) >= MAX_ENTRIES_PER_WEEK:
        return "full", "This week's contest is full. Try again next week!"
    eid = secrets.token_hex(4)
    while eid in w["entries"]:
        eid = secrets.token_hex(4)
    w["entries"][eid] = {"uid": uid, "text": cap, "status": "approved" if approve else "pending", "ts": int(_now()),
                         "nick": _fresh_nick(w), "rev": 1}
    return "ok", "Caption entered!"


def _fresh_nick(w):
    """L5: pick a nickname number whose shown nickname isn't already used this week."""
    used = {nickname(e.get("nick")) for e in w["entries"].values()}
    n = secrets.randbelow(10 ** 9)
    for _ in range(200):
        if nickname(n) not in used:
            return n
        n = secrets.randbelow(10 ** 9)
    return n


def delete_entry(d, wk, uid):
    w = _week(d, wk)
    eid, _e = own_entry(w, uid)
    if eid is None:
        return False
    w["entries"].pop(eid, None)
    lost = [k for k, v in w["votes"].items() if v == eid]
    w["votes"] = {k: v for k, v in w["votes"].items() if v != eid}
    for k in lost:   # L7
        try:
            add_notice(d, int(k), "The caption you voted for was deleted, so your vote is gone. You can vote again.")
        except ValueError:
            pass
    return True


def cast_vote(d, wk, uid, eid):
    """Returns ok | moved | same | own | gone."""
    w = _week(d, wk)
    e = w["entries"].get(eid)
    if e is None or e["status"] != "approved":
        return "gone"
    if e["uid"] == uid:
        return "own"
    prev = w["votes"].get(str(uid))
    if prev == eid:
        return "same"
    w["votes"][str(uid)] = eid
    return "moved" if prev else "ok"


def voter_order(wk, uid, eids, salt):
    order = sorted(eids)
    random.Random("%s:%s:%s" % (wk, uid, salt)).shuffle(order)  # noqa: S311  # nosec B311 - display order only
    return order


# ---------- screens ----------
def _btn(text, data):
    return {"text": text, "callback_data": CALLBACK_PREFIX + data}


def home_screen(d, uid, admin=False):
    wk = week_key()
    w = _week(d, wk)
    eid, e = own_entry(w, uid)
    lines = [ICON + " " + NAME, "", "This week's scene (ends Sunday night, Pacific):", "\u201C" + prompt_for(d, wk) + "\u201D", ""]
    if e is None:
        lines.append("You haven't entered yet. Send one funny caption, up to %d characters." % MAX_LEN)
    else:
        status = {"pending": "\u23F3 waiting for an admin to approve it", "approved": "\u2705 approved and open for votes",
                  "rejected": "\u274C not approved. You can send a new one."}[e["status"]]
        if e["status"] == "rejected" and e.get("removed"):
            status = "\U0001F5D1\uFE0F removed by an admin. You can send a new one."
        elif e["status"] == "rejected" and e.get("expired"):
            status = "\u23F3 wasn't reviewed before the week ended."
        lines += ["Your caption: \u201C" + e["text"] + "\u201D", "Status: " + status]
        if e["status"] == "approved":
            lines.append("Votes so far: %d" % tally(w).get(eid, 0))
    voted = w["votes"].get(str(uid))
    lines.append("Your vote: " + ("cast (you can move it until Sunday)" if voted else "not cast yet"))
    lines += ["", "Approved captions this week: %d" % len(tally(w)), "", FOOTER]
    enter = "\u270D\uFE0F Change my caption" if e is not None else "\u270D\uFE0F Enter a caption"
    kb = [[_btn(enter, "enter"), _btn("\U0001F5F3\uFE0F Vote", "vote:0")],
          [_btn("\U0001F3C6 Standings", "board"), _btn("\u2753 How it works", "how")]]
    if e is not None:
        kb.append([_btn("\U0001F5D1\uFE0F Delete my caption", "delete")])
    if admin:
        pend = sum(1 for x in w["entries"].values() if x["status"] == "pending")
        kb.append([_btn("\U0001F6E1\uFE0F Review queue (%d)" % pend, "review")])
    return "\n".join(lines), {"inline_keyboard": kb}


def how_screen():
    lines = ["\u2753 How the Cat Caption Contest works", "",
             "\u2022 Every week there's one funny Costco Cat scene. Write the best caption for it.",
             "\u2022 One caption per person per week, up to %d characters. You can change it until it gets its first vote." % MAX_LEN,
             "\u2022 No links, @mentions, addresses, phone numbers, promos or swearing. Captions are checked first.",
             "\u2022 Vote for your favourite with the buttons. One vote each, never for your own. You can move it until Sunday.",
             "\u2022 The caption with the most votes wins the week. A tie goes to the one entered first.",
             "\u2022 Everyone shows up as a random cat nickname, never a real name.", "",
             "Weeks run Monday to Sunday, Pacific time. Nobody here will ever ask for your seed phrase.", "", FOOTER]
    return "\n".join(lines), {"inline_keyboard": [[_btn("\u2B05\uFE0F Back", "home")]]}


def vote_screen(d, uid, page):
    wk = week_key()
    w = _week(d, wk)
    eids = [eid for eid, e in w["entries"].items() if e["status"] == "approved" and e["uid"] != uid]
    order = voter_order(wk, uid, eids, "v1")
    pages = max(1, (len(order) + PAGE - 1) // PAGE)
    page = max(0, min(page, pages - 1))
    chunk = order[page * PAGE:(page + 1) * PAGE]
    mine = w["votes"].get(str(uid))
    lines = ["\U0001F5F3\uFE0F Vote: \u201C" + prompt_for(d, wk) + "\u201D", ""]
    if not order:
        lines.append("No captions to vote on yet. Check back soon, or enter your own!")
    for i, eid in enumerate(chunk):
        tag = " \u2705 your vote" if eid == mine else ""
        lines.append("%d. \u201C%s\u201D%s" % (page * PAGE + i + 1, w["entries"][eid]["text"], tag))
    if pages > 1:
        lines += ["", "Page %d of %d" % (page + 1, pages)]
    kb = []
    if chunk:
        kb.append([_btn("#%d" % (page * PAGE + i + 1), "pick:" + eid) for i, eid in enumerate(chunk)])
    nav = []
    if page > 0:
        nav.append(_btn("\u2B05\uFE0F Prev", "vote:%d" % (page - 1)))
    if page < pages - 1:
        nav.append(_btn("Next \u27A1\uFE0F", "vote:%d" % (page + 1)))
    if nav:
        kb.append(nav)
    kb.append([_btn("\U0001F3E0 Back", "home")])
    return "\n".join(lines), {"inline_keyboard": kb}


def board_text(d, group=False, admin=False):
    wk, lw = week_key(), last_week_key()
    w, l = _week(d, wk), _week(d, lw)
    medals = ["\U0001F947", "\U0001F948", "\U0001F949"]
    lines = ["\U0001F3C6 Cat Caption Contest", "", "This week: \u201C" + prompt_for(d, wk) + "\u201D"]
    rows = standings(w)
    if not rows:
        lines.append("No approved captions yet. Be the first!")
    for i, (_eid, e, n) in enumerate(rows[:BOARD_TOP]):
        tag = medals[i] if i < 3 else "%d." % (i + 1)
        lines.append("%s \u201C%s\u201D (%s) \u00B7 %d vote%s" % (tag, e["text"], nickname(e.get("nick")), n, "" if n == 1 else "s"))
    last = [] if l.get("winner_cleared") else [r for r in standings(l) if r[2] > 0]
    lines += ["", "Last week's winner:"]
    if last:
        e = last[0][1]
        lines.append("\U0001F451 \u201C%s\u201D (%s) with %d vote%s" % (e["text"], nickname(e.get("nick")), last[0][2], "" if last[0][2] == 1 else "s"))
        if admin and not group:
            lines.append("(Admins only: winner's Telegram user id %d)" % e["uid"])
    else:
        lines.append("No winner last week.")
    lines += ["", "Authors show as random cat nicknames. Enter or vote in a private chat with me.", FOOTER]
    return "\n".join(lines)


def review_caption(d, wk, eid, h, new, admin_uid, admin_count=None):
    """Admin Approve/Reject of a PENDING caption. The button carries a hash of the text the admin saw (H1).
    Returns ok | stale | gone | own."""
    w = _week(d, wk)
    e = w["entries"].get(eid)
    if e is None or e["status"] != "pending":
        return "gone"
    if text_hash(e["text"]) != h:
        return "stale"
    if new == "approved" and e["uid"] == admin_uid and (admin_count or 0) > 1:
        return "own"   # L6
    e["status"] = new
    if new == "rejected":
        add_notice(d, e["uid"], "Your caption \u201C%s\u201D wasn't approved this week. You can send a different one." % e["text"])
    return "ok"


def remove_caption(d, wk, eid, h):
    """M1: admin removes an APPROVED caption (e.g. something bad slipped through). Its votes are cleared.
    Returns (result, author_uid, [voter uids])."""
    w = _week(d, wk)
    e = w["entries"].get(eid)
    if e is None or e["status"] != "approved":
        return "gone", None, []
    if text_hash(e["text"]) != h:
        return "stale", None, []
    e["status"] = "rejected"
    e["removed"] = True
    voters = [k for k, v in w["votes"].items() if v == eid]
    w["votes"] = {k: v for k, v in w["votes"].items() if v != eid}
    add_notice(d, e["uid"], "An admin removed your caption \u201C%s\u201D from this week's contest." % e["text"])
    for k in voters:
        try:
            add_notice(d, int(k), "The caption you voted for was removed by an admin, so your vote is gone. You can vote again.")
        except ValueError:
            pass
    return "ok", e["uid"], voters


def clear_last_winner(d):
    """M1: stop showing last week's winner (e.g. it was removed or shouldn't have won)."""
    l = _week(d, last_week_key())
    l["winner_cleared"] = True
    return True


def approved_screen(d, page=0):
    """M1: admin list of this week's approved captions, each with a Remove button bound to its text hash."""
    w = _week(d, week_key())
    rows = standings(w)
    pages = max(1, (len(rows) + PAGE - 1) // PAGE)
    page = max(0, min(page, pages - 1))
    chunk = rows[page * PAGE:(page + 1) * PAGE]
    lines = ["\U0001F6E1\uFE0F Approved captions this week: %d" % len(rows), ""]
    if not rows:
        lines.append("None yet.")
    for i, (_eid, e, n) in enumerate(chunk):
        lines.append("%d. \u201C%s\u201D (%s) \u00B7 %d vote%s" % (page * PAGE + i + 1, e["text"], nickname(e.get("nick")), n,
                                                                 "" if n == 1 else "s"))
    if pages > 1:
        lines += ["", "Page %d of %d" % (page + 1, pages)]
    lines += ["", "Remove takes a caption off the vote list and the board, and clears its votes."]
    kb = [[_btn("\U0001F5D1\uFE0F Remove #%d" % (page * PAGE + i + 1), "rm:%s:%s" % (eid, text_hash(e["text"])))]
          for i, (eid, e, _n) in enumerate(chunk)]
    nav = []
    if page > 0:
        nav.append(_btn("\u2B05\uFE0F Prev", "approved:%d" % (page - 1)))
    if page < pages - 1:
        nav.append(_btn("Next \u27A1\uFE0F", "approved:%d" % (page + 1)))
    if nav:
        kb.append(nav)
    kb.append([_btn("\U0001F6E1\uFE0F Review queue", "review"), _btn("\U0001F3E0 Back", "home")])
    return "\n".join(lines), {"inline_keyboard": kb}


def review_screen(d):
    w = _week(d, week_key())
    pend = sorted(((eid, e) for eid, e in w["entries"].items() if e["status"] == "pending"), key=lambda r: r[1].get("ts", 0))
    approved_n = sum(1 for e in w["entries"].values() if e["status"] == "approved")
    extra = [[_btn("\U0001F4CB Approved captions (%d)" % approved_n, "approved:0")]]
    if not _week(d, last_week_key()).get("winner_cleared"):
        extra.append([_btn("\U0001F451 Clear last week's winner", "clearwin")])
    if not pend:
        return "\U0001F6E1\uFE0F Review queue: nothing waiting.", {"inline_keyboard": extra + [[_btn("\U0001F3E0 Back", "home")]]}
    eid, e = pend[0]
    h = text_hash(e["text"])
    lines = ["\U0001F6E1\uFE0F Review queue: %d waiting" % len(pend), "", "\u201C" + e["text"] + "\u201D", "",
             "Approve to make it votable and showable in the group.",
             "If the member changes it before you tap, the button won't approve the new text."]
    kb = [[_btn("\u2705 Approve", "ok:%s:%s" % (eid, h)), _btn("\u274C Reject", "no:%s:%s" % (eid, h))]] + extra + \
         [[_btn("\U0001F3E0 Back", "home")]]
    return "\n".join(lines), {"inline_keyboard": kb}


# ---------- Telegram plumbing ----------
def _answer_cb(B, cb, text=None):
    try:
        p = {"callback_query_id": cb.get("id")}
        if text:
            p["text"] = text
        B.act("answerCallbackQuery", "caption_tap", **p)
    except Exception:  # noqa: BLE001
        sys.stderr.write("caption contest: could not answer tap\n")


_EDIT_GONE = ("message to edit not found", "message can't be edited", "message can\u2019t be edited",
              "message_id_invalid", "message to be edited not found", "message identifier is not specified")


def _show(B, cb, text, markup, why):
    """Edit the screen in place; only send a new message if the old one is gone (never stack duplicates on a 429)."""
    msg = cb.get("message") or {}
    chat_id = (msg.get("chat") or {}).get("id")
    mid = msg.get("message_id")
    if chat_id is not None and mid is not None:
        try:
            res = B.act("editMessageText", why, chat_id=chat_id, message_id=int(mid), text=text, reply_markup=markup,
                        link_preview_options={"is_disabled": True})
        except Exception as e:  # noqa: BLE001
            sys.stderr.write("caption contest: edit failed (%s), no new message sent\n" % type(e).__name__)
            return None
        if not isinstance(res, dict) or not res:
            B.log("caption_edit_failed", error="empty response")
            return res
        desc = str(res.get("description") or "").lower()
        if res.get("ok") or "not modified" in desc:
            return res
        if not any(g in desc for g in _EDIT_GONE):
            B.log("caption_edit_failed", error=desc[:80])
            return res
    uid = (cb.get("from") or {}).get("id")
    return B.send(text, why, chat_id=chat_id if chat_id is not None else uid, reply_markup=markup)


def _cooldown(cfg_key, default):
    try:
        v = float(cfg().get(cfg_key, default))
    except (TypeError, ValueError):
        v = float(default)
    return max(COOLDOWN_LIMITS[0], min(v, COOLDOWN_LIMITS[1]))


def _hit(k, secs):
    if secs <= 0 or k is None:
        return False
    now = time.monotonic()
    with _lock:
        last = _cool.get(k)
        if last is not None and now - last < secs:
            return True
        if len(_cool) > 5000:
            for old in [x for x, t in _cool.items() if now - t >= secs]:
                _cool.pop(old, None)
        _cool[k] = now
    return False


def board_cooldown_hit(uid):
    if uid is not None and _hit(("board", uid), _cooldown("board_user_cooldown_seconds", 120)):
        return True
    secs = _cooldown("board_group_cooldown_seconds", 900)
    if secs <= 0:
        return False
    now = time.monotonic()
    with _lock:
        if _board_last["t"] is not None and now - _board_last["t"] < secs:
            return True
        _board_last["t"] = now
    return False


def _user_lock(uid):
    with _lock:
        lk = _user_locks.get(uid)
        if lk is None:
            if len(_user_locks) > 5000:
                _user_locks.clear()
            lk = _user_locks[uid] = threading.Lock()
        return lk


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
        if dm_secret_guard._strict_secret(s) or dm_secret_guard._bip39_fallback(s):
            return True
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("caption contest secret check failed: %s\n" % type(e).__name__)
    try:
        import guided_tools
        return bool(guided_tools._secret(s))
    except Exception:  # noqa: BLE001
        return len(s.split()) >= 12 or len(s) >= 64


_pasted_secret = _secret


def run_secret_refusal(B, msg, private):
    try:
        import guided_base as GB
        GB.delete(B, msg, private, "caption_secret_paste")
        GB.send(B, msg, "\U0001F6D1 STOP. That looks like a seed phrase or private key. I deleted it if I could. Never "
                "share it with anyone, not even a bot. A caption is just a funny line, never a wallet phrase.",
                private, "caption_secret_warning")
    except Exception as e:  # noqa: BLE001
        B.log("caption_error", error=type(e).__name__)
    B.log("caption_secret_refused", private=private)
    return True


def _cmd_of(msg):
    m = re.match(r"^\s*/([A-Za-z_]+)", str(msg.get("text") or msg.get("caption") or ""))
    return m.group(1).lower() if m else ""


def _wait_for_caption(B, uid):
    """Ask guided_tools' DM prompt to send the member's next message to this tool (shared with every tool, /cancel works)."""
    try:
        import dm_waiting
        import guided_tools
        _had, ok = guided_tools.end_prompts(B, uid)
        if not ok:
            return False
        dm_waiting.set_waiting(uid, KEY, WAIT_SECONDS)
        with _lock:
            if len(_enter_week) > 5000:
                _enter_week.clear()
            _enter_week.setdefault(uid, week_key())   # L3: keep the week of the FIRST Enter tap (re-prompts keep it)
        return True
    except Exception as e:  # noqa: BLE001
        B.log("caption_error", error=type(e).__name__)
        return False


def _admin_count(B):
    """L6: number of admins, from the bot's cached admin list. None if unknown."""
    fn = getattr(B, "admin_ids", None)
    if not callable(fn):
        return None
    try:
        ids = fn()
        return len(ids) if ids else None
    except Exception:  # noqa: BLE001
        return None


def _deliver_notices(B, limit=20):
    """Send queued notices (rejection, removal, expired, lost vote) by DM. Anything that can't be delivered stays
    queued and is shown the next time that member opens /caption."""
    d = snapshot()
    todo = [k for k, v in (d.get("notices") or {}).items() if isinstance(v, list) and v][:limit]
    for k in todo:
        try:
            uid = int(k)
        except ValueError:
            continue
        notes = transact(lambda dd, u=uid: pop_notices(dd, u))
        for i, n in enumerate(notes):
            try:
                res = B.send("\u2139\uFE0F " + n, "private:caption:notice", chat_id=uid)
            except Exception:  # noqa: BLE001
                res = None
            if not isinstance(res, dict) or not res.get("ok"):
                transact(lambda dd, u=uid, rest=notes[i:]: [add_notice(dd, u, x) for x in rest])
                break


# ---------- entry points ----------
def run(B, msg, rest, private):
    """/caption & co, /start captions, the menu button, or (DM) the typed caption after tapping Enter."""
    frm = msg.get("from") or {}
    if not allowed(B, frm):
        return False
    text = str(msg.get("text") or msg.get("caption") or "")
    cmd = _cmd_of(msg)
    if rest and _secret(rest):
        return run_secret_refusal(B, msg, private)
    if text and not cmd and _secret(text):
        return run_secret_refusal(B, msg, private)
    uid = frm.get("id")
    import guided_base as GB
    if private and uid:
        why_not = member_gate(B, frm)
        if why_not:
            B.send(why_not, "private:caption:notmember", chat_id=(msg.get("chat") or {}).get("id") or uid)
            B.log("caption_not_member")
            return True
    if not private:
        markup = {"inline_keyboard": [[{"text": ICON + " Enter or vote", "url": deep_link()}]]}
        if cmd == "captionboard":
            if board_cooldown_hit(uid):
                B.log("caption_board_cooldown")
                return True
            try:
                GB.send(B, msg, board_text(snapshot(), group=True), False, "command:/captionboard:group", markup=markup)
            except Exception as e:  # noqa: BLE001
                B.log("caption_error", error=type(e).__name__)
            return True
        if _hit(("btn", uid), _cooldown("user_cooldown_seconds", 20)):
            B.log("caption_group_cooldown")
            return True
        gsecs = _cooldown("group_cooldown_seconds", 60)   # L1: whole-group limit, so a raid can't make N bot posts
        if gsecs > 0:
            now = time.monotonic()
            with _lock:
                if _group_btn_last["t"] is not None and now - _group_btn_last["t"] < gsecs:
                    B.log("caption_group_cooldown_all")
                    return True
                _group_btn_last["t"] = now
        GB.send(B, msg, ICON + " This week's Cat Caption Contest is open! Tap below to enter or vote in a private chat with me.",
                False, "command:/caption:group", markup=markup)
        return True
    if not uid:
        return False
    chat_id = (msg.get("chat") or {}).get("id") or uid
    admin = _is_admin(B, frm)
    home_kb = {"inline_keyboard": [[_btn("\U0001F3E0 Contest home", "home")]]}
    if cmd in ADMIN_COMMANDS and not admin:
        B.send("That one is for admins. Tap /caption to enter or vote.", "private:/caption:notadmin", chat_id=chat_id)
        return True
    if cmd == "captionprompt":
        if not rest:
            d = snapshot()
            B.send("This week's scene: \u201C%s\u201D\n\nSet a new one: /captionprompt <text>\nBack to the default: /captionprompt reset"
                   % prompt_for(d, week_key()), "private:/captionprompt", chat_id=chat_id, reply_markup=home_kb)
            return True
        if rest.strip().lower() == "reset":
            transact(lambda d: d["prompts"].pop(week_key(), None))
            B.send("\u2705 Back to the default scene for this week.", "private:/captionprompt:reset", chat_id=chat_id, reply_markup=home_kb)
            return True
        p, why = check_caption(rest, limit=PROMPT_MAX, lo=5)
        if p is None:
            B.send("\u26A0\uFE0F " + why, "private:/captionprompt:bad", chat_id=chat_id)
            return True
        transact(lambda d: d["prompts"].__setitem__(week_key(), p))
        B.log("caption_prompt_set")
        B.send("\u2705 This week's scene is now: \u201C%s\u201D" % p, "private:/captionprompt:set", chat_id=chat_id, reply_markup=home_kb)
        return True
    if cmd == "captionreview":
        arg = (rest or "").strip().lower()
        with _user_lock(uid):
            if arg.startswith("approved"):
                t, kb = approved_screen(snapshot(), 0)
            else:
                t, kb = review_screen(snapshot())
        B.send(t, "private:/captionreview", chat_id=chat_id, reply_markup=kb)
        return True
    if cmd == "captionboard":
        B.send(board_text(snapshot(), admin=admin), "private:/captionboard", chat_id=chat_id, reply_markup=home_kb)
        return True
    if not cmd and text.strip():
        # the typed caption, delivered by guided_tools after the member tapped Enter
        if _hit(("entry", uid), _cooldown("entry_cooldown_seconds", 30)):
            B.send("\u23F3 Slow down a little, then tap Enter again.", "private:caption:cooldown", chat_id=chat_id, reply_markup=home_kb)
            return True
        with _lock:
            tapped_week = _enter_week.pop(uid, None)
        if tapped_week is not None and tapped_week != week_key():
            B.send("\U0001F4C5 A new contest week started (Monday to Sunday, Pacific) and there's a new scene. Tap Enter "
                   "again to see it, then send your caption.", "private:caption:weekchanged", chat_id=chat_id,
                   reply_markup=home_kb)
            return True
        with _user_lock(uid):
            status, note = transact(lambda d: submit(d, week_key(), uid, text))
        if status == "bad":
            _cool.pop(("entry", uid), None)
            _wait_for_caption(B, uid)
            B.send("\u26A0\uFE0F " + note + "\n\nSend another try as your next message, or /cancel.", "private:caption:bad", chat_id=chat_id)
            return True
        extra = ""
        if status == "ok":
            extra = " An admin will check it soon." if require_approval() else " It's open for votes now."
            B.log("caption_entered")
        B.send(("\u2705 " if status == "ok" else "\u2139\uFE0F ") + note + extra, "private:caption:entered", chat_id=chat_id, reply_markup=home_kb)
        return True
    with _user_lock(uid):
        notes = transact(lambda d: pop_notices(d, uid))
        t, kb = home_screen(snapshot(), uid, admin)
    for n in notes:
        B.send("\u2139\uFE0F " + n, "private:caption:notice", chat_id=chat_id)
    B.send(t, "private:/caption", chat_id=chat_id, reply_markup=kb)
    B.log("caption_open")
    return True


def on_callback(B, cb):
    data = str(cb.get("data") or "")
    frm = cb.get("from") or {}
    uid = frm.get("id")
    m = _CB_RE.match(data)
    if not m or not uid:
        _answer_cb(B, cb, "That button has expired. Type /caption.")
        return True
    if not allowed(B, frm):
        _answer_cb(B, cb, "The caption contest is switched off right now.")
        return True
    msg = cb.get("message") or {}
    if (msg.get("chat") or {}).get("type") == "private":
        why_not = member_gate(B, frm)
        if why_not:
            _answer_cb(B, cb, why_not[:190])
            return True
    if (msg.get("chat") or {}).get("type") != "private":
        try:
            B.act("answerCallbackQuery", "caption_open_private", callback_query_id=cb.get("id"), url=deep_link())
        except Exception:  # noqa: BLE001
            sys.stderr.write("caption contest: could not answer tap\n")
        return True
    if _too_fast(uid, data):
        _answer_cb(B, cb)
        return True
    with _user_lock(uid):
        try:
            return _handle(B, cb, m, uid, frm)
        except Exception as e:  # noqa: BLE001
            B.log("caption_error", error=type(e).__name__)
            _answer_cb(B, cb, "Something went wrong. Please try /caption again.")
            return True


def _handle(B, cb, m, uid, frm):
    what = m.group(1)
    admin = _is_admin(B, frm)
    wk = week_key()
    if what == "home":
        _answer_cb(B, cb)
        t, kb = home_screen(snapshot(), uid, admin)
        _show(B, cb, t, kb, "caption:home")
        return True
    if what == "how":
        _answer_cb(B, cb)
        t, kb = how_screen()
        _show(B, cb, t, kb, "caption:how")
        return True
    if what == "board":
        _answer_cb(B, cb)
        _show(B, cb, board_text(snapshot(), admin=admin), {"inline_keyboard": [[_btn("\U0001F3E0 Back", "home")]]}, "caption:board")
        return True
    if what == "enter":
        d = snapshot()
        w = _week(d, wk)
        eid, _e = own_entry(w, uid)
        if eid is not None and tally(w).get(eid, 0) > 0:
            _answer_cb(B, cb, "Your caption has votes, so it's locked in this week.")
            return True
        with _lock:
            _enter_week.pop(uid, None)   # L3: a fresh Enter tap records the current week
        if not _wait_for_caption(B, uid):
            _answer_cb(B, cb, "Something went wrong. Please try again in a minute.")
            return True
        _answer_cb(B, cb)
        _show(B, cb, "\u270D\uFE0F This week's scene:\n\u201C%s\u201D\n\nSend your caption as your next message (%d-%d characters, "
              "no links or @mentions). /cancel to stop." % (prompt_for(d, wk), MIN_LEN, MAX_LEN),
              {"inline_keyboard": [[_btn("\U0001F3E0 Back", "home")]]}, "caption:enter")
        return True
    if what == "delete":
        _answer_cb(B, cb)
        _show(B, cb, "\U0001F5D1\uFE0F Delete your caption for this week? Its votes go away too.",
              {"inline_keyboard": [[_btn("Yes, delete it", "deleteyes"), _btn("No, keep it", "home")]]}, "caption:delete")
        return True
    if what == "deleteyes":
        had = transact(lambda d: delete_entry(d, wk, uid))
        _answer_cb(B, cb, "Deleted" if had else "Nothing to delete")
        t, kb = home_screen(snapshot(), uid, admin)
        _show(B, cb, t, kb, "caption:deleted")
        return True
    if what.startswith("vote:"):
        _answer_cb(B, cb)
        t, kb = vote_screen(snapshot(), uid, int(m.group(3)))
        _show(B, cb, t, kb, "caption:vote")
        return True
    if what.startswith("pick:"):
        res = transact(lambda d: cast_vote(d, wk, uid, m.group(4)))
        _answer_cb(B, cb, {"ok": "\u2705 Vote counted!", "moved": "\u2705 Vote moved!", "same": "That's already your vote.",
                           "own": "You can't vote for your own caption.", "gone": "That caption isn't in the contest anymore."}[res])
        if res in ("ok", "moved"):
            B.log("caption_vote")
        t, kb = vote_screen(snapshot(), uid, 0)
        _show(B, cb, t, kb, "caption:voted")
        return True
    if what.startswith(("ok:", "no:")):
        if not admin:
            _answer_cb(B, cb, "Only admins can review captions.")
            return True
        approve = what.startswith("ok:")
        eid, h = (m.group(5), m.group(6)) if approve else (m.group(7), m.group(8))
        new = "approved" if approve else "rejected"
        count = _admin_count(B) if approve else None
        res = transact(lambda d: review_caption(d, wk, eid, h, new, uid, count))
        _answer_cb(B, cb, {"ok": "Approved" if approve else "Rejected",
                           "stale": "Caption changed since you opened this. Showing the new text.",
                           "gone": "Already reviewed",
                           "own": "Another admin needs to approve your own caption."}[res])
        if res == "ok":
            B.log("caption_review", result=new)
            if new == "rejected":
                _deliver_notices(B)
        t, kb = review_screen(snapshot())
        _show(B, cb, t, kb, "caption:review")
        return True
    if what.startswith("rm:"):
        if not admin:
            _answer_cb(B, cb, "Only admins can remove captions.")
            return True
        eid, h = m.group(9), m.group(10)
        res, _author, _voters = transact(lambda d: remove_caption(d, wk, eid, h))
        _answer_cb(B, cb, {"ok": "Removed", "stale": "Caption changed. Reloading.", "gone": "That caption isn't approved anymore."}[res])
        if res == "ok":
            B.log("caption_removed")
            _deliver_notices(B)
        t, kb = approved_screen(snapshot(), 0)
        _show(B, cb, t, kb, "caption:approved")
        return True
    if what.startswith("approved:"):
        if not admin:
            _answer_cb(B, cb, "Only admins can see this.")
            return True
        _answer_cb(B, cb)
        t, kb = approved_screen(snapshot(), int(m.group(2)))
        _show(B, cb, t, kb, "caption:approved")
        return True
    if what == "clearwin":
        if not admin:
            _answer_cb(B, cb, "Only admins can do this.")
            return True
        _answer_cb(B, cb)
        _show(B, cb, "\U0001F451 Stop showing last week's winner on the standings?",
              {"inline_keyboard": [[_btn("Yes, clear it", "clearwinyes"), _btn("No, keep it", "review")]]}, "caption:clearwin")
        return True
    if what == "clearwinyes":
        if not admin:
            _answer_cb(B, cb, "Only admins can do this.")
            return True
        transact(clear_last_winner)
        B.log("caption_winner_cleared")
        _answer_cb(B, cb, "Last week's winner cleared")
        t, kb = review_screen(snapshot())
        _show(B, cb, t, kb, "caption:review")
        return True
    if what == "review":
        if not admin:
            _answer_cb(B, cb, "Only admins can review captions.")
            return True
        _answer_cb(B, cb)
        t, kb = review_screen(snapshot())
        _show(B, cb, t, kb, "caption:review")
        return True
    _answer_cb(B, cb)
    return True
