"""Group Scam Guard (Dec 30 2026) for the Costco Cat ($CCAT) Telegram group.

Watches group messages and new joins and flags:
  * impersonators: names / @usernames that copy a group admin, the bot or the Costco Cat brand (lookalike letters,
    extra underscores, "support" / "admin" / "official" words)
  * scam bait the main moderation does not already catch: seed-phrase / private-key requests, "wallet support",
    "connect wallet to validate", recovery-scam offers, and obfuscated copies of the existing scam_patterns
  * scam links: the local ~493k phishing / drainer feed (safety_tools), lookalike_v2 brand lookalikes and the
    Scam Report Desk blocklist (data/scam_desk.json, read only) incl. reported @handles and wallets
  * pasted seed phrases / private keys (dm_secret_guard.looks_secret): always deleted while the guard is on

Default is ALERT-ONLY: group admins get a private DM with the message link and buttons (Delete message, Mute 24h,
Ban, Dismiss). An admin-only toggle (/guard) can auto-delete obvious scam links. The guard NEVER bans by itself.
Admins, the bot, other bots, anonymous-admin / linked-channel posts and the /guard allowlist are never flagged.
Exception (review M4, Mike's decision Dec 30 2026): pasted seed phrases / private keys are deleted for EVERYONE,
including admins and allowlisted users; the poster gets a private DM (never a public group notice).
Review fixes v2 (Dec 30 2026): local negation (H1), anonymous admins (M1), defanged details (M2), repeat / cap
summaries (M3), seed deletion for everyone (M4), private-chat check in /guard (M5), name stopwords (L2), desk key
normalization (L3), explicit removed outcomes (L4), no-recipient back-off (L5), lock scope + admin check (L6).
Every catch and every action is logged.

Config: config.json -> "group_scam_guard" {"mode": off|admins|public, ...}. Read live (no restart for mode).
Runtime toggles and the allowlist live in data/group_scam_guard.json. Seed phrases are never stored or logged.
Wiring in bot.py: pre_moderate() before moderate(); post_moderate() after it; on_join() for joins;
handle_private() for /guard in DM; on_callback() for "gsg:" buttons.
"""
import html
import json
import os
import re
import sys
import threading
import time
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
CFG_PATH = os.path.join(HERE, "config.json")
STATE_PATH = os.environ.get("GSG_STATE_PATH") or os.path.join(HERE, "data", "group_scam_guard.json")
LOG_PATH = os.environ.get("GSG_LOG_PATH") or os.path.join(HERE, "data", "group_scam_guard_log.jsonl")
DESK_PATH = os.environ.get("GSG_DESK_PATH") or os.path.join(HERE, "data", "scam_desk.json")
CB = "gsg:"

DEFAULTS = {"mode": "off", "auto_delete_obvious": False, "seed_notice_in_group": False,
            "alert_dedupe_seconds": 3600, "alert_cap_per_hour": 20, "admin_cache_seconds": 600,
            "brand_names": ["costcocat", "costco cat", "costcopussycat", "ccat", "early4lph4", "java_nft",
                            "costcopussycatccat_bot", "costco cat bot"]}

_LOCK = threading.RLock()
_cfg_cache = {"at": 0.0, "mtime": None, "val": {}}
_admins = {"at": 0.0, "list": [], "fail_until": 0.0}
ADMIN_FAIL_BACKOFF = 60.0
_desk_cache = {"mtime": None, "val": {}}


# ---------------- config / state ----------------
def cfg():
    try:
        mt = os.path.getmtime(CFG_PATH)
        if mt != _cfg_cache["mtime"]:
            with open(CFG_PATH, encoding="utf-8") as f:
                _cfg_cache["val"] = (json.load(f) or {}).get("group_scam_guard") or {}
            _cfg_cache["mtime"] = mt
    except Exception as e:  # noqa: BLE001 - keep the last good config
        sys.stderr.write("group_scam_guard: config read failed: %s\n" % type(e).__name__)
    out = dict(DEFAULTS)
    if isinstance(_cfg_cache["val"], dict):
        out.update(_cfg_cache["val"])
    return out


def mode():
    m = str(cfg().get("mode") or "off").lower()
    return m if m in ("off", "admins", "public") else "off"


def active():
    return mode() != "off"


def _empty():
    return {"v": 1, "next_id": 1, "auto_delete_obvious": None, "allow_ids": [], "allow_usernames": [],
            "alerts": {}, "recent": [], "dedupe": {}, "sent_times": [], "counts": {}}


def load_state():
    try:
        with open(STATE_PATH, encoding="utf-8") as f:
            d = json.load(f)
        if not isinstance(d, dict):
            raise ValueError("bad shape")
        base = _empty()
        for k, v in base.items():
            if not isinstance(d.get(k), type(v)) and v is not None:
                d[k] = v
        return d
    except FileNotFoundError:
        return _empty()
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("group_scam_guard: state unreadable (%s), starting fresh\n" % type(e).__name__)
        try:
            os.replace(STATE_PATH, STATE_PATH + ".corrupt-%d" % int(time.time()))
        except OSError:
            sys.stderr.write("group_scam_guard: could not move bad state aside\n")
        return _empty()


def save_state(d):
    now = time.time()
    d["dedupe"] = {k: v for k, v in d.get("dedupe", {}).items() if now - v < 86400}
    d["sent_times"] = [t for t in d.get("sent_times", []) if now - t < 3600]
    d["recent"] = d.get("recent", [])[-100:]
    if len(d.get("alerts", {})) > 300:
        keep = sorted(d["alerts"], key=lambda k: d["alerts"][k].get("at", 0))[-300:]
        d["alerts"] = {k: d["alerts"][k] for k in keep}
    os.makedirs(os.path.dirname(STATE_PATH), exist_ok=True)
    tmp = STATE_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, separators=(",", ":"), ensure_ascii=False)
    os.replace(tmp, STATE_PATH)


def auto_delete_on(d=None):
    d = d if d is not None else load_state()
    if isinstance(d.get("auto_delete_obvious"), bool):
        return d["auto_delete_obvious"]
    return bool(cfg().get("auto_delete_obvious"))


def glog(B, event, **kw):
    """Module audit log (jsonl) + the bot's actions.log. Callers never pass secret text."""
    rec = {"ts": time.strftime("%Y-%m-%d %H:%M:%S %Z"), "event": event}
    rec.update(kw)
    try:
        os.makedirs(os.path.dirname(LOG_PATH), exist_ok=True)
        with open(LOG_PATH, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    except OSError as e:
        sys.stderr.write("group_scam_guard: log write failed: %s\n" % type(e).__name__)
    try:
        B.log("GSG_" + event.upper(), **kw)
    except Exception:  # noqa: BLE001  # nosec B110 - logging must never break moderation
        sys.stderr.write("group_scam_guard: non-fatal error ignored\n")


# ---------------- normalization ----------------
_ZW = re.compile("[\u200b-\u200f\u202a-\u202e\u2060-\u2064\ufeff\u00ad\u034f\u180e\u115f\u1160\u3164]")
_CONF = str.maketrans({
    "\u0430": "a", "\u0435": "e", "\u043e": "o", "\u0440": "p", "\u0441": "c", "\u0443": "y", "\u0445": "x",
    "\u0456": "i", "\u0458": "j", "\u0455": "s", "\u0501": "d", "\u0261": "g", "\u043a": "k", "\u043c": "m",
    "\u043d": "h", "\u0442": "t", "\u0432": "b", "\u0491": "r", "\u04bb": "h", "\u0475": "v",
    "\u03bf": "o", "\u03b1": "a", "\u03bd": "v", "\u03c1": "p", "\u03c4": "t", "\u03ba": "k", "\u03b9": "i",
    "\u03b5": "e", "\u03c5": "u", "\u03c7": "x", "\u0131": "i", "\u1d0f": "o", "\u0251": "a",
})
_LEET = str.maketrans({"0": "o", "1": "i", "3": "e", "4": "a", "5": "s", "7": "t", "8": "b", "@": "a",
                       "$": "s", "|": "i", "!": "i", "l": "i"})


def norm_text(s):
    s = unicodedata.normalize("NFKC", str(s or ""))
    s = _ZW.sub("", s).translate(_CONF).casefold()
    s = "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", s).strip()


def skel(s):
    t = norm_text(s).translate(_LEET)
    t = t.replace("rn", "m").replace("vv", "w")
    return re.sub(r"[^a-z0-9]", "", t)


def despace(s):
    """'d m  m e' / 'd.m me' -> 'dm me': join runs of single letters split by spaces or dots."""
    return re.sub(r"\b(?:[a-z][ ._\-*]){1,}[a-z]\b", lambda m: re.sub(r"[ ._\-*]", "", m.group(0)), s)


ROLE_WORDS = ["support", "admins", "admin", "administrator", "official", "officiai", "moderator", "mods", "mod",
              "team", "helpdesk", "help", "desk", "service", "care", "verified", "verify", "real", "owner",
              "founder", "ceo", "dev", "the", "bot", "teams", "staff", "manager", "assist", "assistant", "agent"]
_ROLE_SK = sorted({skel(w) for w in ROLE_WORDS}, key=len, reverse=True)
_ROLE_SK_NO_BOT = [w for w in _ROLE_SK if w != "bot"]


def strip_roles(sk, roles=None):
    roles = roles or _ROLE_SK
    changed = True
    out = sk
    while changed and out:
        changed = False
        for w in roles:
            if len(out) > len(w) and out.startswith(w):
                out, changed = out[len(w):], True
            elif len(out) > len(w) and out.endswith(w):
                out, changed = out[:-len(w)], True
            elif out == w:
                out, changed = "", True
    return out


def lev(a, b, cap=3):
    if abs(len(a) - len(b)) > cap:
        return cap + 1
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


# ---------------- admins / protected names ----------------
def admin_profiles(B):
    """[{id, username, name, is_bot}] for the group's admins incl. the bot. Cached."""
    ttl = float(cfg().get("admin_cache_seconds") or 600)
    if _admins["list"] and time.time() - _admins["at"] < ttl:
        return _admins["list"]
    if time.time() < _admins.get("fail_until", 0.0):
        return _admins["list"]   # v2 L5 / v3 L5: recent failure (empty or stale cache) -> don't hammer the API
    try:
        res = B.api("getChatAdministrators", chat_id=B.CHAT_ID)
    except Exception:  # noqa: BLE001
        res = {}
    if not (isinstance(res, dict) and res.get("ok")):
        _admins["fail_until"] = time.time() + ADMIN_FAIL_BACKOFF   # keep returning the stale list meanwhile
    if isinstance(res, dict) and res.get("ok"):
        out = []
        for m in res.get("result") or []:
            u = m.get("user") or {}
            out.append({"id": u.get("id"), "username": u.get("username") or "", "is_bot": bool(u.get("is_bot")),
                        "name": " ".join(x for x in (u.get("first_name"), u.get("last_name")) if x)})
        _admins.update(at=time.time(), list=out)
    return _admins["list"]


# L2: common first / last names that must not be protected just because they are part of an admin's display name.
NAME_STOPWORDS = {skel(w) for w in (
    "graham michael mike smith johnson williams brown jones miller davis wilson anderson taylor thomas moore jackson"
    " martin lee thompson white harris clark lewis robinson walker young allen king wright scott green baker adams"
    " nelson hill campbell mitchell roberts carter phillips evans turner parker collins edwards stewart morris murphy"
    " cook rogers morgan cooper richardson reed bailey bell howard ward watson brooks kelly sanders price bennett"
    " wood barnes ross henderson coleman jenkins perry powell long patterson hughes washington butler foster bryant"
    " russell griffin hayes myers ford hamilton graham wallace woods cole west jordan owens reynolds fisher ellis"
    " harrison gibson mcdonald cruz marshall ortiz gomez murray freeman wells webb simpson stevens tucker porter"
    " hunter hicks crawford henry boyd mason kennedy warren dixon burns gordon shaw holmes rice robertson hunt"
    " black daniels palmer mills nichols grant knight ferguson rose stone hawkins dunn perkins hudson spencer"
    " gardner stephens payne pierce berry matthews arnold wagner willis ray watkins olson carroll duncan snyder"
    " hart cunningham bradley lane andrews harper fox riley armstrong carpenter weaver greene lawrence elliott"
    " sims austin peters kelley franklin lawson fields ryan schmidt carr castillo wheeler chapman oliver montgomery"
    " richards williamson johnston banks meyer bishop mccoy howell morrison hansen garza harvey burton fuller"
    " walters gilbert welch larson little may carlson holt stanley george parsons"
    " david james john robert william richard joseph charles thomas daniel matthew anthony donald steven paul andrew"
    " joshua kenneth kevin brian george edward ronald timothy jason jeffrey ryan jacob gary nicholas eric jonathan"
    " stephen larry justin scott brandon benjamin samuel gregory frank raymond patrick jack dennis jerry tyler aaron"
    " henry douglas peter adam nathan zachary walter kyle harold carl jeremy keith roger gerald ethan arthur terry"
    " christian sean lawrence austin joe noah jesse albert bryan billy bruce willie jordan dylan alan ralph gabriel"
    " roy juan wayne eugene logan randy louis russell vincent philip bobby johnny bradley mary patricia jennifer linda"
    " elizabeth susan jessica sarah karen nancy lisa margaret betty sandra ashley dorothy kimberly emily michelle"
    " carol amanda melissa deborah stephanie rebecca laura sharon cynthia kathleen amy angela shirley anna brenda"
    " pamela nicole samantha katherine christine helen deborra rachel carolyn janet maria catherine heather diane"
    " julie joyce victoria kelly christina joan evelyn judith megan cheryl andrea hannah jacqueline martha gloria"
    " teresa sara janice marie julia grace judy theresa madison beverly denise marilyn amber danielle abigail brittany"
    " natalie diana alexis tiffany kayla alex chris sam charlie jamie robin taylor jordan casey riley avery morgan"
    " quinn drew blake cameron devon hayden parker reese skyler dakota peyton").split()}


# L2: staff-only display names are flagged only when they contain a strong staff word.
STRONG_STAFF = {skel(w) for w in ("support", "admin", "admins", "administrator", "official", "officiai", "moderator",
                                 "mods", "mod", "helpdesk", "staff")}


def ADMIN_NAME_PARTS(B):
    out = set()
    for a in admin_profiles(B):
        nm = re.sub(r"@\w+", " ", a.get("name") or "")
        for part in re.findall(r"[^\W_]+", norm_text(nm)):
            p = skel(part)
            if len(p) >= 5:
                out.add(p)
    return out


def protected(B):
    """Skeleton sets: handles (strong) and display names (>= 6 chars, or short names only with a role word)."""
    handles, names, short = {}, {}, {}
    for a in admin_profiles(B):
        if a.get("username"):
            k = skel(a["username"])
            handles[k] = "@" + a["username"]
            if a.get("is_bot"):
                handles.setdefault(strip_roles(k), "@" + a["username"])
        nm = re.sub(r"@\w+", " ", a.get("name") or "")
        nm = re.sub(r"\(.*?\)|\bon x\b|\bpreviously\b", " ", nm, flags=re.I)
        full = skel(nm)
        if full:
            (names if len(full) >= 6 else short)[full] = a.get("name") or full
            core = strip_roles(full)
            if core and core != full:
                (names if len(core) >= 6 else short)[core] = a.get("name") or core
        for part in re.findall(r"[^\W_]+", norm_text(nm)):
            p = skel(part)
            if len(p) >= 6 and p not in _ROLE_SK and p not in NAME_STOPWORDS:
                names.setdefault(p, a.get("name") or p)
    for b in cfg().get("brand_names") or []:
        k = skel(b)
        if k:
            handles.setdefault(k, b)
            (names if len(k) >= 6 else short).setdefault(k, b)
    return handles, names, short


def _hit(kind, level, detail, obvious=False):
    return {"kind": kind, "level": level, "detail": detail, "obvious": obvious}


def check_identity(B, username, display):
    """Impersonation check on one @username + display name. Returns a hit or None."""
    handles, names, short = protected(B)
    uname = str(username or "")
    if uname:
        s = skel(uname)
        core = strip_roles(s, _ROLE_SK_NO_BOT) or s
        core2 = strip_roles(s)
        for cand in {s, core, core2}:
            if not cand:
                continue
            for k, label in handles.items():
                if cand == k or (len(k) >= 8 and lev(cand, k, 1) <= 1):
                    if uname.lower() == str(label).lstrip("@").lower():
                        continue
                    return _hit("impersonator", "high", "@%s looks like %s" % (uname, label))
    disp = str(display or "")
    if disp:
        for m in re.findall(r"@(\w{4,})", norm_text(disp)):
            if skel(m) in handles and m.lower() != uname.lower():
                return _hit("impersonator", "high", "name claims the handle @%s" % m)
        s = skel(disp)
        core = strip_roles(s)
        had_role = bool(s) and core != s
        if had_role and not core:
            toks = {skel(w) for w in re.findall(r"[^\W_]+", norm_text(disp))}
            if toks & STRONG_STAFF:
                return _hit("impersonator", "medium", "name is only staff words (%s)" % disp[:40])
            return None   # L2: "The Dev", "Real", "Help" etc. are ordinary names, not impersonation
        for k, label in names.items():
            if core == k or (len(k) >= 8 and lev(core, k, 1) <= 1):
                return _hit("impersonator", "high" if had_role else "medium",
                            "name '%s' copies %s" % (disp[:40], label[:40]))
        if had_role:
            for k, label in list(short.items()) + list(handles.items()):
                if core == k:
                    return _hit("impersonator", "high", "name '%s' = %s + staff word" % (disp[:40], label[:40]))
            toks = {skel(w) for w in re.findall(r"[^\W_]+", norm_text(disp))}
            if toks & STRONG_STAFF and core in ADMIN_NAME_PARTS(B):
                return _hit("impersonator", "high", "name '%s' = admin name part + staff word" % disp[:40])
    return None


# ---------------- scam bait ----------------
NEG = re.compile(r"\b(never|don'?t|dont|do not|nobody|no one|noone|not|won'?t|will not|shouldn'?t|cannot|can'?t|"
                 r"isn'?t|aren'?t|careful|beware|scam\w*|fake|phish\w*|report(ed)?|warning|watch out|ignore|"
                 r"avoid|rule|rules|reminder|psa|legit\??|is (this|that|it))\b")
# v4 H1: the gap between the verb and "your" cannot cross a clause break (comma, semicolon, colon), so a match
# always starts at the verb of the clause that holds the secret noun.
_GAP = r"[^.?!,;:\n]"
# v5 H1: the possessive is optional, so "send me the recovery phrase" / "send seed phrase to verify" are caught.
_POSS = r"(?:\b(your|ur|yr|ya|you'?re|the|my|that|this)\b" + _GAP + r"{0,15})?"
_REQ_VERBS = r"send|share|give|enter|type|paste|provide|drop|submit|import|input|tell|show|need|want|require|post|dm|pm|inbox|message|see"
BAIT_HIGH = [
    ("secret_request", re.compile(
        r"\b(" + _REQ_VERBS + r")\w*\b" + _GAP + r"{0,30}" + _POSS
        + r"\b(seed|recovery|secret|backup|mnemonic|12|24|twelve)[ -]?(phrase|words?|key|keys)\b")),
    ("secret_request", re.compile(
        r"\b(send|share|give|enter|type|paste|provide|drop|submit|import|input|need|dm|pm|see)\w*\b" + _GAP + r"{0,30}"
        + r"(?:\b(your|ur|yr|the)\b" + _GAP + r"{0,10})?" + r"\bprivate ?keys?\b")),
    # v5 M2: "share it with me" / "DM it to @x" when the same message names a seed / key
    ("secret_request", re.compile(
        r"\b(share|send|give|dm|pm|forward|pass)\s+(it|them)\s+(to|with)\s+(me|us|@\w+|(?:the |our )?(?:support|admins?|team|mods?))\b"
        r"(?=[\s\S]*\b(seed|recovery|secret|backup|mnemonic|private ?key|12 words|24 words)\b)"
        r"|(?<=seed phrase)[\s\S]{0,200}?\b(share|send|give|dm|pm)\s+(it|them)\s+(to|with)\s+(me|us|@\w+)\b")),
]
BAIT_MED = [
    ("wallet_support", re.compile(r"\bwallet (support|recovery|help ?desk|service|validation|rectification)\b")),
    ("connect_validate", re.compile(r"\bconnect (your |ur )?(wallet|account)s? (to|and|for) "
                                    r"(validate|verify|sync|fix|restore|claim|unlock|receive|activate|whitelist|migrate|rectify)\w*")),
    ("validate_wallet", re.compile(r"\b(validate|verify|whitelist|activate|unlock) (your |ur )?(wallet|account|tokens?)\b")),
    ("recovery_offer", re.compile(r"\b(i|we) (can|will|could) help (you )?(to )?(recover|restore|retrieve|get back|unfreeze)\b")),
    ("recovery_offer", re.compile(r"\b(recover|restore|retrieve) (your |ur )?(lost |stolen |stuck |hacked )?(funds|wallet|crypto|coins|tokens)\b[^.?!\n]{0,40}\b(dm|pm|contact|message|inbox|text)\b")),
    ("contact_staff", re.compile(r"\b(contact|message|dm|pm|text|reach( out to)?|write to|inbox) (the |our |an? )?"
                                 r"(admins?|support|mods?|moderators?|help ?desk|team|agent)\b[^.?!\n]{0,25}"
                                 r"(@\w+|https?://|t\.me/|\bdm\b|\bprivate)")),
    ("staff_will_dm", re.compile(r"\b(admins?|support|mods?|team|agent)s? (will|can) (dm|pm|message|contact|reach) you\b")),
    ("claim_airdrop", re.compile(r"\b(claim|get|receive) (your |free )?(\$?ccat |costco ?cat )?airdrop\b")),
    # v5 L2: "claim the airdrop" only with a push right after it (now / here / at / below / link), not "anyone claim the airdrop yet?"
    ("claim_airdrop", re.compile(r"\b(claim|get|receive) the (\$?ccat |costco ?cat )?airdrop\b(?=\s+(now|here|at|below|today|before)\b|\s*!|\s*$)")),
]


def _scam_re(B):
    try:
        return list(B.SCAM_RE)
    except Exception:  # noqa: BLE001
        return []


# H1 (review v2): negation only counts when it sits right before the bait phrase (same clause, last 4 tokens), e.g.
# "never send your seed phrase". Words like "not a scam", "beware", "legit", "is it" anywhere else no longer cancel.
LOCAL_NEG = re.compile(r"\b(never|don'?t|dont|do not|doesn'?t|does not|nobody|no one|noone|not|won'?t|will not|"
                       r"shouldn'?t|should not|cannot|can'?t|mustn'?t|wouldn'?t|would not|avoid|refuse|stop)\b")
NEG_WINDOW_TOKENS = 4
_CLAUSE_SPLIT = re.compile(r"[.?!,;:\n()\[\]]|\s[-–—]+\s")
# Broad warning words: they never cancel a hit. Next to a MEDIUM bait phrase in the same clause they mark a warning
# ("watch out for fake airdrop links"), so that medium hit is skipped. HIGH bait (seed / key requests) ignores them.
# v4 M1: reassurance words (legit, not, no scam, not fake, bare never) are NOT warnings and never cancel a catch.
WARN_CTX = re.compile(r"\b(beware|be careful|careful|watch out|phishing|phish|report(ed|ing)?|"
                      r"warning|warnings|warn|warned|psa|ignore|avoid|rules?|reminder|is (this|that|it)|"
                      r"scam (alert|warning)|scammers? (are|will|alert))\b")
# "never" / "don't" cancel a medium hit only when they directly negate that bait phrase's own verb.
MEDIUM_NEG = re.compile(r"\b(never|don'?t|dont|do not|no one|nobody|noone)(?: (?:ever|just|please))?"
                        r"(?: (?:from|of)\b.*)?(?: (?:click|open|visit|trust|use|follow|tap)(?: on| any| those| these)?)?\s*$")
# Medium bait only: first-person reports of a scam the member received. Never applied to HIGH seed/key requests.
REPORT_CTX = re.compile(r"\b(i|we) (just |also )?(got|received|had) (a|an|some)? ?(dm|dms|message|messages|pm|text)s?\b|"
                        r"\b(blocked|reported) (and (blocked|reported) )?(him|her|them|it)\b|\bblocked and reported\b|"
                        r"\breported (and blocked|it|him|them)\b")
CTA_CTX = re.compile(r"\b(dm|pm|inbox|text) (me|us)\b|\b(dm|pm) me\b|\bcontact (me|us)\b|\bmessage (me|us)\b|"
                     r"\breach (out to )?(me|us)\b|\bmessage [a-z0-9_]{4,}\b|\b(whats ?app|telegram)( me| us)?\b|"
                     r"@\w{4,}|https?://|t\.me/|\b[a-z0-9-]+\.[a-z]{2,24}\b")   # v4 M1: any TLD


def _clause_before(text, start):
    return _CLAUSE_SPLIT.split(text[:start])[-1]


def _clause_around(text, start, end):
    before = _clause_before(text, start)
    after = _CLAUSE_SPLIT.split(text[end:])[0]
    return before + " " + text[start:end] + " " + after


# v3 H1: a negation only counts when it directly governs the bait verb. Only filler words may sit between the
# negation and the verb, and openers such as "don't hesitate / worry / panic / forget" never count as negation.
NEG_FILLERS = {"just", "ever", "please", "pls", "plz", "to", "you", "u", "even", "really", "simply", "actually",
               "never", "again", "also", "kindly", "should", "would", "could", "will", "can", "must"}
NEG_IDIOM_NEXT = {"hesitate", "worry", "worries", "panic", "forget", "forgot", "fear", "be", "miss", "wait", "lose",
                  "sweat", "stress", "doubt", "delay", "hold", "let", "mind", "think", "trust", "believe", "listen",
                  "fall", "get", "feel", "afraid", "scared", "shy", "click", "share", "send"}
_NEG_TOKEN = re.compile(r"^(never|don'?t|dont|do|doesn'?t|does|nobody|no|won'?t|will|shouldn'?t|should|cannot|can'?t|"
                        r"mustn'?t|wouldn'?t|would|not|avoid|refuse|stop)$")


def _neg_at(toks, i):
    """Length of a negation phrase starting at toks[i], or 0."""
    w = toks[i]
    nxt = toks[i + 1] if i + 1 < len(toks) else ""
    if w in ("do", "does", "will", "should", "would", "can", "could", "must"):
        return 2 if nxt == "not" else 0
    if w == "no":
        return 2 if nxt in ("one", "body") else 0
    if w == "not":
        return 0   # bare "not" before a verb is handled by the phrase forms; "not a scam" is not a negation of the verb
    return 1 if _NEG_TOKEN.match(w) else 0


def _locally_negated(text, start):
    toks = re.findall(r"[a-z0-9']+", _clause_before(text, start))[-NEG_WINDOW_TOKENS:]
    for i in range(len(toks)):
        n = _neg_at(toks, i)
        if not n:
            continue
        after = toks[i + n:]
        if after and after[0] in NEG_IDIOM_NEXT and not (after[0] in NEG_FILLERS and len(after) == 1):
            # "don't hesitate to send", "don't worry just send": the negation belongs to the opener, not the bait verb
            if not all(t in NEG_FILLERS for t in after):
                continue
        if all(t in NEG_FILLERS for t in after):
            return True
    return False


def _directly_negated(text, start):
    """v4: True only if the verb at `start` is itself directly negated ("never share", "don't ever send")."""
    return bool(DIRECT_NEG.search(_clause_before(text, start)))


DIRECT_NEG = re.compile(r"\b(never|don'?t|dont|do not|doesn'?t|does not|nobody|no one|noone|won'?t|will not|shouldn'?t|"
                        r"should not|cannot|can'?t|mustn'?t|wouldn'?t|would not)(?: (?:ever|just|please|you|u|should|would|could|will|can|must))?\s*$")
# v4 M2: an exception or a contact after a negated warning turns it into a request.
# "but" / "only" count only when they point at a person or contact ("but the admin team", "only our support"),
# not in "but if you lost it" or "only store it offline".
_PERSON = (r"(?:@\w+|(?:the |our |my |an? )?(?:official |verified )?"
           r"(?:me|us|admins?|support|mods?|moderators?|team|agents?|staff|help ?desk|bots?|validators?|"
           r"verification|devs?|owner|ccat\w*))")
_DET = r"(?:(?:the|our|my|an?|your)\s+)?(?:official |verified )?"
# v5 M1/M2: an exception word only counts when a person / contact follows it within a few words.
EXCEPTION_CTX = re.compile(
    r"\b(?:except|besides|apart from|other than|save for|unless|but|only|just with|instead)\b\s+(?:with\s+|to\s+|for\s+)?"
    r"(?:(?:if|when)\s+)?(?:it'?s\s+|it is\s+)?(?:an?\s+)?" + _DET + _PERSON + r"\b"
    r"|\bjust with\s+" + _DET + _PERSON + r"\b")
# "unless an admin asks" is fine; "unless you want", "other than yourself", "only scammers" are not persons.
_NOT_PERSON = re.compile(r"\b(?:except|besides|apart from|other than|save for|unless|but|only)\s+(?:if\s+)?(?:you|yourself|nobody|no one|scammers?)\b")
# a redirect in the tail: send/dm/share/contact + me/us/@handle/link, or verify/enter at a non-official domain
REDIRECT_CTX = re.compile(
    r"\b(?:dm|pm|send|share|give|message|contact|text|inbox|forward)\b[^.?!\n]{0,25}(?:\b(?:me|us|it to me)\b|@\w{3,}|https?://|t\.me/|\b[a-z0-9-]+\.[a-z]{2,24}\b)"
    r"|\b(?:verify|validate|enter|paste|sync|claim|connect|submit|import)\b[^.?!\n]{0,20}\b(?:at|on|via|through|in)\s+(?:the\s+)?(?:https?://)?([a-z0-9-]+\.[a-z]{2,24})\b"
    r"|\b(?:dm|pm)\s+(?:it|them)\b")


_POSS_WORD = re.compile(r"\b(your|ur|yr|ya|you'?re)\b")
_QUESTION_BEFORE = re.compile(r"\b(did|do|does|where|how|what|why|when|which|can|could|should|would|is|are)\b(\s+\w+){0,3}\s*$")
_OWN_NEED = re.compile(r"\b(i|we)\s+(need|want|needed|lost|forgot)\s*$")
_REQUEST_CUE = re.compile(r"\b(me|us)\b|\bto (verify|validate|sync|restore|recover|claim|unlock|fix|confirm)\b|"
                          r"\b(here|below|in the bot|in dm|privately)\b|\bto (support|admin|admins|team|us)\b|"
                          r"@\w+|https?://|t\.me/|\b[a-z0-9-]+\.[a-z]{2,24}\b")


def _has_possessive(fragment):
    return bool(_POSS_WORD.search(fragment))


# v6 H2: polite / filler openers still count as "the start of the message" ("Kindly provide ...", "pls send ...",
# "ok now enter ...", "to restore wallet, type ...").
_FILLER_LEAD = {"pls", "please", "plz", "plez", "pl", "kindly", "hey", "hi", "hello", "ok", "okay", "k", "now", "just",
                "bro", "sir", "fam", "so", "then", "also", "and", "guys", "friend", "dear", "quickly", "simply", "next",
                "first", "step", "1", "2", "3", "go", "ahead", "yo", "pls,", "u", "you", "can", "lol"}
_PURPOSE_LEAD = re.compile(r"^\s*(?:to|for)\s+(?:restore|recover|sync|verify|validate|fix|unlock|claim|import|activate)\w*"
                           r"(?:\s+(?:your|ur|the|my|a))?(?:\s+(?:wallet|account|funds|tokens?|coins|airdrop))?\s*[,:\-]*\s*")
# v6 H2: "can/could/would/will you|u|ya <verb>" is a request, unless a question word sits in front ("how can you ...")
_YOU_MODAL = re.compile(r"\b(can|could|would|will|cud|wud|cn)\s+(you|u|ya|yall|y'all)\s+(?:please\s+|pls\s+|plz\s+|kindly\s+|just\s+|quickly\s+)?$")
_WH_MODAL = re.compile(r"\b(how|where|why|what|when|which|whether)\s+(can|could|would|will|cud|wud|cn)\s+(you|u|ya)\b[^.?!,;:\n]*$")
_MODAL_VERBS = ("send", "share", "dm", "pm", "give", "provide", "drop", "submit", "paste", "type", "enter", "tell", "post", "inbox", "message")
_STRONG_VERBS = ("enter", "type", "paste", "provide", "drop", "submit", "import", "input")
_SECRET_WORD = re.compile(r"\b(seed|recovery|secret|backup|mnemonic|private)\b")


def _starts_message(before_full):
    """True when only filler words (and an optional "to restore wallet," lead) come before the verb."""
    s0 = _PURPOSE_LEAD.sub("", before_full, count=1)
    if re.search(r"[.?!\n]", s0):
        s0 = re.split(r"[.?!\n]", s0)[-1]   # a new sentence starts the request: "gm. pls send seed phrase"
    toks = re.findall(r"[a-z0-9']+", s0)
    return len(toks) <= 4 and all(t in _FILLER_LEAD for t in toks)


def _plain_request(text, start, end):
    before = text[max(0, start - 40):start]
    mtext = text[start:end]
    verb = (re.match(r"[a-z]+", mtext) or re.match(r"", "")).group(0)
    clause = _CLAUSE_SPLIT.split(text[start:])[0]
    cue = bool(_REQUEST_CUE.search(clause) or _REQUEST_CUE.search(text[end:end + 60]))
    # v6 H2(b): "can you send me ...", "could you share the seed phrase so I can check"
    if _YOU_MODAL.search(before) and not _WH_MODAL.search(before):
        return cue or verb.startswith(_MODAL_VERBS)
    if _QUESTION_BEFORE.search(before) or _OWN_NEED.search(before):
        return False
    if re.match(r"(need|want)", text[start:]) and re.search(r"\b(i|we)\s*$", before):
        return False   # "I need the recovery phrase to restore my own wallet"
    if cue:
        return True
    # v6 H2(c): provide / drop / submit + "the seed phrase" / "the 12 words" is a request even without a cue
    if verb.startswith(("provide", "drop", "submit")) and re.search(r"\bthe\b", mtext):
        return True
    # v6 M1: a bare "12 words" (no seed / recovery word, no "the") needs a cue or a strong verb: "Send 12 words max lol"
    if not _SECRET_WORD.search(mtext) and not re.search(r"\bthe\b", mtext):
        if not verb.startswith(_STRONG_VERBS):
            return False
        if re.match(r"\s*(max|maximum|or less|or fewer|or more|at most|at least|minimum|min|limit|long|per|each)\b", text[end:]):
            return False   # "type 12 words or less" is a length, not a seed
    # bare imperative at the start of the message (filler words allowed): "send seed phrase", "kindly provide ..."
    return _starts_message(text[:start])


_APP_SUBJ = re.compile(r"\b(phantom|solflare|backpack|metamask|trust ?wallet|ledger|trezor|exodus|coinbase|the app|app|"
                       r"the wallet|wallet|settings|it|that|this)\s*(?:also\s+|only\s+|just\s+|will\s+|can\s+|should\s+)?$")
_STAFF_SUBJ = re.compile(r"\b(support|admins?|team|mods?|moderators?|bot|validators?|staff|agents?|devs?|owner)s?\s*"
                         r"(?:will\s+|would\s+|also\s+|just\s+|only\s+|really\s+)?$")


def _verb_context_skip(text, start, end):
    """v6 M1: need/want/require and see/show that describe a how-to, not a request."""
    mtext = text[start:end]
    verb = (re.match(r"[a-z]+", mtext) or re.match(r"", "")).group(0)
    before = _clause_before(text, start)
    after = text[end:end + 30]
    if verb.startswith(("need", "want", "require")):
        # "you'll need your seed phrase to restore your wallet", "You need the 12 words to restore your wallet"
        if re.search(r"\b(you|u|ya|you'?ll|youll|you'?d|youd)\s+(?:will\s+|would\s+|also\s+|still\s+|only\s+|just\s+|"
                     r"really\s+|definitely\s+|always\s+|do\s+|dont\s+|don't\s+)?$", before):
            return not re.search(r"^\s*(?:to\s+)?(?:send|share|give|dm|provide)\b|\bfrom (?:you|u)\b", after)
        if re.search(r"\bfrom (you|u)\b", after) or _STAFF_SUBJ.search(before):
            return False
        return False
    if verb.startswith(("see", "show")):
        if _APP_SUBJ.search(before) or re.search(r"\b(lets?|allows?|helps?|letting)\s+(you|u)\s*(?:to\s+)?$", before):
            return True   # "Phantom lets you see your recovery phrase", "Phantom shows me the seed phrase in settings"
        if verb.startswith("see"):
            return not re.search(r"\b(let (me|us)|lemme|wanna|gotta|(need|needs|want|wants|have|has|asking|asked|ask|asks|must|got)\s+to)\s*$", before)
        if not re.match(r"\w+\s+(me|us)\b", mtext) and not _has_possessive(mtext):
            return True   # "show the seed phrase" without me/us/your is a description
    return False


# v6 L2: "restore your wallet: open Phantom, tap import, enter your 12 words" is a how-to, not bait
_WALLET_APP = re.compile(r"\b(phantom|solflare|backpack|metamask|trust ?wallet|ledger|exodus|wallet app)\b")


def _wallet_howto(text, start, end):
    verb = (re.match(r"[a-z]+", text[start:end]) or re.match(r"", "")).group(0)
    if not verb.startswith(("enter", "import", "type", "input", "paste")) or not _has_possessive(text[start:end]):
        return False
    sent_start = max(text.rfind(c, 0, start) for c in ".?!\n")
    sent_end_c = [i for i in (text.find(c, end) for c in "?!\n") if i >= 0] + [len(text)]
    sent = text[sent_start + 1:min(sent_end_c)]
    if not _WALLET_APP.search(sent) or not re.search(r"\b(import\w*|restor\w*|recover\w*)\b", sent):
        return False
    return not re.search(r"@\w|https?://|t\.me/|\b[a-z0-9-]+\.(?!\s)[a-z]{2,24}\b|\b(me|us)\b|\bto (verify|validate|sync|claim|unlock)\b|"
                         r"\b(support|admins?|mods?|team|bot|form|link|site)\b", sent)


_AIRDROP_QUESTION = re.compile(r"\b(did|has|have|anyone|anybody|who|wen|how|where|when|do|does|can|could|should|is|are)\b(\s+\w+){0,2}\s*$")


_ASKED_TO = re.compile(r"\b(asks?|asked|asking)\s+(you|u|them|him|her|users|members|people|anyone|us)\s+to\s+"
                       r"(?:\w+\s+){0,2}$|\b(asks?|asked|asking)\s+to\s+(?:\w+\s+){0,1}$")


_ASK_NEG = re.compile(r"\b(never|won'?t|wont|will not|doesn'?t|does not|don'?t|dont|do not|would not|wouldn'?t|"
                      r"nobody|no one|noone|not|nor)\b")
_ASK_SCAMMER = re.compile(r"\b(scammers?|scam\w*|fakes?|fake\w*|impostors?|imposters?|impersonat\w*|phish\w*|hackers?|"
                          r"anyone|anybody|someone|somebody|strangers?|they|if|people|random)\b")
_ASK_STAFF = re.compile(r"\b(we|i|i'?m|im|i am|support|admins?|team|mods?|moderators?|bots?|staff|devs?|owner|our|official|"
                        r"validators?|verification|agents?|helpdesk|help desk)\b")
_ASK_WARN = re.compile(r"\bscam\w*|\bdon'?t do it\b|\bnever\b|\breport\w*\b|\bblock\w*\b|\bfake\w*\b|\bbeware\b|\bwatch out\b")


def _asked_to(text, start, mtext=""):
    """v6 H1: "ask you to <verb>" is skipped only when it describes what scammers do (negated ask, scammer or
    hypothetical asker, or a warning word in the message). "Support / we / the bot will ask you to ..." is a request."""
    seg = text[max(0, start - 80):start]
    m = _ASKED_TO.search(seg)
    if not m:
        return False
    if re.search(r"\b(me|us)\b", mtext):
        return False   # "I'm asking you to send me ...", "we ask you to dm us ..."
    sent = re.split(r"[.?!\n]", seg[:m.start()])[-1]
    if _ASK_NEG.search(sent):
        return True    # "No one from the team will ever ask you to ...", "support will never ask you to ..."
    if _ASK_SCAMMER.search(sent):
        return True    # "Scammers / fake admins / if anyone asks you to ..."
    if _ASK_STAFF.search(sent):
        return False   # "Support will ask you to enter your seed phrase to verify"
    return bool(_ASK_WARN.search(text))


_HELP_AFTER = re.compile(r"^\s*(?:can|will|may|could|are here to|is here to|are able to|do|does)\s+(?:also\s+|still\s+|only\s+|always\s+)?help\b"
                         r"|^\s*(?:can'?t|cannot|will never|won'?t|wont|never|would never|don'?t|do not|doesn'?t|does not)\b")
_SECRET_OBJ = re.compile(r"\b(it|them|seed|phrase|words?|keys?|mnemonic|me|us)\b")
_DOMAIN_IN = re.compile(r"\b([a-z0-9-]+\.[a-z]{2,24})\b")


def _exception_or_redirect(tail):
    """v6: returns "high", "medium" (a bare @handle contact with no secret / it) or None."""
    t = _NOT_PERSON.sub(" ", tail)
    for m in EXCEPTION_CTX.finditer(t):
        if _HELP_AFTER.search(t[m.end():]):
            continue   # "but admins can help if you got hacked", "but the mods can help you report the scammer"
        return "high"
    level = None
    for m in REDIRECT_CTX.finditer(t):
        seg = m.group(0)
        dom = m.group(1)
        if not dom:
            dm_ = _DOMAIN_IN.search(seg)
            dom = dm_.group(1) if dm_ and not re.search(r"@\w*$", seg[:dm_.start()]) else None
        if dom and _official_domain(dom) and not re.search(r"@\w{3,}|\b(me|us)\b", seg):
            continue   # "Share this post with friends: costcocat.com"
        # "report scammers to @CCATadmins" is not a redirect
        before = t[max(0, m.start() - 30):m.start()]
        if re.search(r"\b(report|block|mute|flag)\w*\b", before):
            continue
        if DIRECT_NEG.search(before):
            continue   # "and never send funds to me or anyone"
        verb = (re.match(r"[a-z]+", seg) or re.match(r"", "")).group(0)
        if verb in ("send", "share", "give", "forward") and not _SECRET_OBJ.search(seg):
            continue   # the object is not the secret: "share this post", "send funds"
        if m.group(1) or re.search(r"https?://|t\.me/", seg) or _SECRET_OBJ.search(seg) or (dom and not _official_domain(dom)):
            return "high"
        # v6 M2: "If unsure, message @CCAT_mods" (a help pointer, no secret / it) is medium; a plain
        # "never share your seed phrase, contact @ccat_helpdesk" stays high, as in v4.
        if re.search(r"\bif (?:you'?re |ur |u r )?(?:unsure|in doubt|not sure|confused|you have (?:any )?questions?|you need help|questions?)\W*$", before):
            level = level or "medium"
            continue
        return "high"
    return level


def _official_domain(dom):
    try:
        import bot as _b
        allow = [a.lower() for a in _b.CFG.get("allowlist", [])]
    except Exception:  # noqa: BLE001
        allow = []
    dom = dom.lower()
    return dom in ("costcocat.com", "www.costcocat.com") or any(dom == a or dom.endswith("." + a) for a in allow if "/" not in a)


def _sentence_after(text, end):
    """v5 M2: the rest of the sentence plus the next ~80 characters, splitting only on ". " / "! " / "? " / newline
    so the dots inside a domain (ccat-verify.org) survive."""
    rest = text[end:]
    parts = re.split(r"(?:[.?!](?=\s|$))|\n", rest)
    out = parts[0]
    if len(parts) > 1:
        out += " " + " ".join(parts[1:])[:80]
    return out[:240]


def check_bait(B, text):
    raw = str(text or "")
    t = norm_text(raw)
    if not t:
        return None
    td = despace(t)
    pending_med = None   # v6 M2: a negated warning followed by a bare @handle contact is medium, not high
    for kind, rx in BAIT_HIGH:
        pos = 0
        while True:
            m = rx.search(td, pos)
            if not m:
                break
            pos = m.start() + 1   # v4 H1: always rescan from the next character, even after a negated match
            tail = _sentence_after(td, m.end())
            redirected = _exception_or_redirect(tail)
            if not _directly_negated(td, m.start()):
                # v5 H1: a match without "your" only counts as a request when it reads like one
                if not _has_possessive(m.group(0)) and not _plain_request(td, m.start(), m.end()):
                    continue
                # v6 M1: "you'll need your seed phrase to restore", "Phantom lets you see your recovery phrase"
                if not redirected and _verb_context_skip(td, m.start(), m.end()):
                    continue
                # v6 L2: Phantom / Solflare import how-to with no link, handle or contact
                if not redirected and _wallet_howto(td, m.start(), m.end()):
                    continue
                # v5 M1: third-person warnings ("scammers will ask you to send your seed phrase, don't do it")
                if _asked_to(td, m.start(), m.group(0)) and not redirected:
                    continue
                return _hit("scam_bait", "high", "%s: '%s'" % (kind, m.group(0)[:60]))
            # v4 M2 / v5: "never share your seed phrase with anyone except our support @x" is a request
            if redirected == "high":
                return _hit("scam_bait", "high", "%s (negated, but with an exception or contact): '%s'"
                            % (kind, m.group(0)[:60]))
            if redirected == "medium" and pending_med is None:
                pending_med = _hit("scam_bait", "medium", "%s (negated, then a contact @handle): '%s'"
                                   % (kind, m.group(0)[:60]))
    # obfuscated copy of an existing (ban-on-sight) scam phrase that the raw-text moderation missed
    for rx in _scam_re(B):
        if rx.search(raw):
            continue
        pos = 0
        while True:
            m = rx.search(td, pos)
            if not m:
                break
            pos = m.start() + 1
            if not _directly_negated(td, m.start()):
                return _hit("scam_bait", "high", "obfuscated scam phrase (%s)" % rx.pattern[:40])
    if pending_med:
        return pending_med
    for kind, rx in BAIT_MED:
        for m in rx.finditer(td):
            before = _clause_before(td, m.start())
            # v5 L2: a member asking "did anyone claim the airdrop" is not bait
            if kind == "claim_airdrop" and _AIRDROP_QUESTION.search(before) and not CTA_CTX.search(td) \
                    and not re.search(r"\b(now|here)\b", td[m.end():]):
                continue
            if MEDIUM_NEG.search(before) and not CTA_CTX.search(td):
                continue   # "PSA: never connect your wallet to validate anything"
            # v3 M2: only a warning / report BEFORE the bait in the same clause can mark it as a warning, and never
            # when the message also has a call to action (dm me, contact, an @handle or a link).
            if not CTA_CTX.search(td):
                if WARN_CTX.search(before):
                    continue   # "watch out for fake wallet support accounts"
                if REPORT_CTX.search(before) or REPORT_CTX.search(_clause_around(td, m.start(), m.end())):
                    continue   # member reporting a scam they received ("I got a DM from 'wallet support' ... reported")
            return _hit("scam_bait", "medium", "%s: '%s'" % (kind, m.group(0)[:60]))
    return None


# ---------------- links / blocklists ----------------
def _desk_keys(k, v=None):
    """L3: normalize a Scam Report Desk blocklist key: drop '@', scheme, www., paths; lowercase handles/domains/0x.
    Base58 (Solana) keys keep their case AND get a lowercase form, so either spelling matches."""
    s = str(k or "").strip()
    if isinstance(v, dict) and v.get("key"):
        s = str(v.get("key")).strip() or s
    s = s.lstrip("@")
    s = re.sub(r"(?i)^[a-z][a-z0-9+.-]*://", "", s)
    m = re.match(r"(?i)^(?:t\.me|telegram\.me)/(?:s/)?@?([A-Za-z0-9_]{4,32})/?$", s)
    if m:
        s = m.group(1)
    if "/" in s and not s.startswith("0x"):
        s = s.split("/", 1)[0]
    s = s.lower().removeprefix("www.") if not re.fullmatch(r"[1-9A-HJ-NP-Za-km-z]{32,44}", s) else s
    out = {s}
    if re.fullmatch(r"[1-9A-HJ-NP-Za-km-z]{32,44}", s):
        out.add(s.lower())
    return {x for x in out if x}


def desk_blocklist():
    """Scam Report Desk approved blocklist (read only; the file may not exist yet)."""
    try:
        mt = os.path.getmtime(DESK_PATH)
    except OSError:
        return {}
    if mt != _desk_cache["mtime"]:
        try:
            with open(DESK_PATH, encoding="utf-8") as f:
                d = json.load(f)
            bl = d.get("blocklist") if isinstance(d, dict) else None
            norm = {}
            if isinstance(bl, dict):
                for k, v in bl.items():
                    for nk in _desk_keys(k, v):
                        norm.setdefault(nk, v)
            _desk_cache["val"] = norm
        except Exception as e:  # noqa: BLE001
            sys.stderr.write("group_scam_guard: desk read failed: %s\n" % type(e).__name__)
            _desk_cache["val"] = {}
        _desk_cache["mtime"] = mt
    return _desk_cache["val"]


_URL_FALLBACK = re.compile(r"(?i)\b(?:https?://)?(?:[a-z0-9-]+\.)+[a-z]{2,24}(?:/[^\s]*)?")


def _urls(B, msg):
    try:
        return list(B.extract_urls(msg))
    except Exception:  # noqa: BLE001
        return _URL_FALLBACK.findall(msg.get("text") or msg.get("caption") or "")


def _host_path(B, u):
    try:
        host, path, _ = B.norm_url(u)
        return (host or "").lower(), path or ""
    except Exception:  # noqa: BLE001
        m = re.match(r"(?i)^(?:[a-z]+://)?([^/\s:?#]+)([^\s]*)", u.strip())
        return ((m.group(1) if m else "").lower().removeprefix("www."), m.group(2) if m else "")


def _base(host):
    parts = host.split(".")
    if len(parts) >= 3 and len(parts[-1]) == 2 and parts[-2] in ("co", "com", "org", "net", "gov", "ac"):
        return ".".join(parts[-3:])
    return ".".join(parts[-2:])


def check_links(B, msg):
    text = msg.get("text") or msg.get("caption") or ""
    desk = desk_blocklist()
    for u in _urls(B, msg):
        try:
            if B.url_allowed(u):
                continue
        except Exception:  # noqa: BLE001  # nosec B110 - unknown = keep checking
            sys.stderr.write("group_scam_guard: non-fatal error ignored\n")
        host, path = _host_path(B, u)
        if not host:
            continue
        base = _base(host)
        shown = (host + path)[:80]
        if host in desk or base in desk:
            return _hit("scam_link", "high", "on the Scam Report Desk blocklist: %s" % shown, obvious=True)
        if host in ("t.me", "telegram.me"):
            h = path.strip("/").split("/")[0].lower()
            if h and h in desk:
                return _hit("scam_link", "high", "reported scam handle t.me/%s" % h, obvious=True)
            if h:
                hit = check_identity(B, h, "")
                if hit:
                    return _hit("scam_link", "high", "link to a lookalike account: " + hit["detail"], obvious=True)
            continue
        try:
            import safety_tools
            if safety_tools.check_local_phish(host, base):
                return _hit("scam_link", "high", "known phishing / drainer domain: %s" % shown, obvious=True)
        except Exception as e:  # noqa: BLE001
            sys.stderr.write("group_scam_guard: phish feed failed: %s\n" % type(e).__name__)
        try:
            import lookalike_v2
            r = lookalike_v2.lookalike_v2(host)
            if r.get("level") == "high":
                return _hit("scam_link", "high", "lookalike of %s: %s" % (r.get("brand") or "a known site", shown),
                            obvious=True)
        except Exception as e:  # noqa: BLE001
            sys.stderr.write("group_scam_guard: lookalike failed: %s\n" % type(e).__name__)
    t = norm_text(text)
    for h in re.findall(r"(?<![\w/])@(\w{4,32})", t):
        if h.lower() in desk:
            return _hit("scam_link", "high", "reported scam handle @%s" % h)
        hit = check_identity(B, h, "")
        if hit:
            return _hit("scam_bait", "high", "points members to a lookalike account: " + hit["detail"])
    for a in re.findall(r"\b(0x[0-9a-fA-F]{40}|[1-9A-HJ-NP-Za-km-z]{32,44})\b", text):
        if a.lower() in desk or a in desk:
            return _hit("scam_link", "high", "reported scam wallet %s...%s" % (a[:4], a[-4:]))
    return None


# ---------------- message / join entry points ----------------
def _sender(msg, B=None):
    frm = msg.get("from") or {}
    sc = msg.get("sender_chat")
    if sc:
        return {"id": sc.get("id"), "username": sc.get("username") or "", "name": sc.get("title") or "",
                "is_bot": False, "is_chat": True, "own_chat": B is not None and sc.get("id") == getattr(B, "CHAT_ID", None),
                "auto_forward": bool(msg.get("is_automatic_forward"))}
    return {"id": frm.get("id"), "username": frm.get("username") or "", "is_bot": bool(frm.get("is_bot")),
            "name": " ".join(x for x in (frm.get("first_name"), frm.get("last_name")) if x), "is_chat": False}


def exempt(B, who, d=None):
    if who.get("is_bot") or who.get("id") is None:
        return True
    if who.get("own_chat") or who.get("auto_forward"):
        return True   # M1: anonymous admin posting as the group, or linked-channel auto-forward
    d = d if d is not None else load_state()
    if who["id"] in d.get("allow_ids", []) or (who.get("username") or "").lower() in d.get("allow_usernames", []):
        return True
    try:
        if who["id"] in B.admin_ids():
            return True
    except Exception:  # noqa: BLE001  # nosec B110
        sys.stderr.write("group_scam_guard: non-fatal error ignored\n")
    return any(a.get("id") == who["id"] for a in admin_profiles(B))


def is_command(text):
    return str(text or "").lstrip().startswith("/")


def detect(B, msg):
    """All non-seed checks for one group message. Pure apart from cached reads. Returns hit or None."""
    who = _sender(msg, B)
    text = msg.get("text") or msg.get("caption") or ""
    hits = []
    idh = check_identity(B, who["username"], who["name"])
    if idh:
        hits.append(idh)
    # Full code audit H1 (Jan 1 2027): a "/" prefix no longer skips the link check. Bait text in a command is still
    # skipped (members paste scam examples into tools on purpose; bot.py's own scam-phrase check still runs on it).
    # A message bot.py already queued for removal is skipped.
    if not msg.get("_ccat_cmd_cleanup"):
        checks = (check_links(B, msg),) if is_command(text) else (check_links(B, msg), check_bait(B, text))
        for h in checks:
            if h:
                hits.append(h)
    if not hits:
        return None
    hits.sort(key=lambda h: (h["level"] != "high", not h["obvious"]))
    top = dict(hits[0])
    if len(hits) > 1:
        top["detail"] += " | also: " + "; ".join(h["detail"] for h in hits[1:])[:200]
    return top


def _is_own_bot(B, who):
    try:
        me = str(B.CFG.get("bot_username", "")).lower()
        return bool(who.get("is_bot")) and bool(me) and (who.get("username") or "").lower() == me
    except Exception:  # noqa: BLE001
        return False


def _alert_admins_seed_delete_failed(B, mid):
    """Fix check v3: privately tell admins a seed-phrase paste in the group could not be deleted."""
    try:
        ids = B.admin_ids() if hasattr(B, "admin_ids") else []
        for aid in list(ids)[:10]:
            B.act("sendMessage", "gsg_seed_delete_failed_admin", chat_id=int(aid),
                  text="⚠️ Group Scam Guard could not delete a message (message %s) in the group that looked like a "
                       "seed phrase or private key. Please delete it now." % mid)
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("group_scam_guard admin alert failed: %s\n" % type(e).__name__)


def pre_moderate(B, msg, priv):
    """Seed phrase / private key in the group: delete it now (always, while the guard is on). True = handled.
    M4: applies to EVERYONE, including admins, allowlisted users, anonymous admins and linked-channel posts
    (only the bot's own messages are skipped). The poster is told by private DM; nothing is posted in the group."""
    if not active():
        return False
    if (msg.get("chat") or {}).get("id") != getattr(B, "CHAT_ID", None):
        return False   # v3 L4: only ever delete inside the Costco Cat group
    who = _sender(msg, B)
    if _is_own_bot(B, who):
        return False
    try:
        import dm_secret_guard
        if not dm_secret_guard.looks_secret(msg, B):   # B: lets validated /explaintx tx inputs through
            return False
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("group_scam_guard: secret check failed: %s\n" % type(e).__name__)
        return False
    mid = msg.get("message_id")
    res = B.act("deleteMessage", "gsg_seed_phrase", chat_id=B.CHAT_ID, message_id=int(mid)) if mid else {}
    ok = isinstance(res, dict) and res.get("ok")
    if not ok and mid:
        # Fix check v3: retry the deletion once before telling anyone it was deleted.
        res = B.act("deleteMessage", "gsg_seed_phrase_retry", chat_id=B.CHAT_ID, message_id=int(mid))
        ok = isinstance(res, dict) and res.get("ok")
    if not ok:
        _alert_admins_seed_delete_failed(B, mid)
    try:
        with B.mod_state() as ms:
            if mid:
                ms["handled"].append(int(mid))
    except Exception:  # noqa: BLE001  # nosec B110
        sys.stderr.write("group_scam_guard: non-fatal error ignored\n")
    # private notice to the poster (works only if they have started the bot); never a public group notice
    poster = (msg.get("from") or {}).get("id")
    dm_ok = False
    if poster and not who.get("is_chat") and not (msg.get("from") or {}).get("is_bot"):
        r2 = B.act("sendMessage", "gsg_seed_notice_dm", chat_id=int(poster), parse_mode="HTML",
                   text=("🛑 I deleted your message in the Costco Cat group because it looked like a seed phrase "
                         "or private key. Never share it with anyone, not even admins. If it was real, move your funds "
                         "to a new wallet now.") if ok else
                        ("🛑 Your message in the Costco Cat group looked like a seed phrase or private key, but I "
                         "could not delete it. Please delete it yourself now. Never share it with anyone, not even "
                         "admins. If it was real, move your funds to a new wallet now."),
                   link_preview_options={"is_disabled": True})
        dm_ok = isinstance(r2, dict) and bool(r2.get("ok"))
        if not dm_ok:
            glog(B, "seed_notice_dm_failed", user_id=poster)
    hit = _hit("seed_phrase", "high", "pasted a seed phrase / private key (text hidden)", obvious=True)
    record(B, hit, who, msg, action="auto_deleted" if ok else "delete_failed", removed=bool(ok))   # fresh review MEDIUM: a failed delete stays "not removed" (link + Delete button kept)
    glog(B, "seed_deleted", user_id=who.get("id"), message_id=mid, deleted=bool(ok), poster_dm=dm_ok,
         by_admin=bool(priv))
    return True


# L4: every value bot.moderate() can return. None = left up. "scan" = auto contract scan, message stays.
KEPT_OUTCOMES = {None, "scan", "command"}
REMOVED_OUTCOMES = {"banned", "warned", "noticed", "removed", "redirected", "referral_link_removed"}


def _outcome_removed(outcome):
    if outcome in KEPT_OUTCOMES or str(outcome).startswith(("class:", "queued:")):
        return False
    return True   # known removals and any unknown non-empty outcome: treat as removed (no message link / no re-delete)


def post_moderate(B, msg, priv, outcome):
    """After the main moderation. outcome None = message still up; 'banned' = nothing to do."""
    if not active() or priv or outcome == "banned":
        return None
    who = _sender(msg, B)
    d = load_state()
    if exempt(B, who, d):
        return None
    hit = detect(B, msg)
    if not hit:
        return None
    removed = _outcome_removed(outcome)
    if removed and hit["kind"] == "scam_bait" and hit["level"] != "high":
        return None   # moderation already dealt with it; only escalate strong signals
    action = "alert_only"
    if (not removed and is_command(msg.get("text") or msg.get("caption") or "") and hit["obvious"] and hit["kind"] == "scam_link"
            and auto_delete_on(d) and msg.get("message_id") and hasattr(B, "schedule_delete")):
        # full code audit H1: a tool command with a reported scam link - let the tool answer, then delete it
        B.schedule_delete(int(msg["message_id"]), 10)
        action, removed = "auto_delete_after_answer", True
    if not removed and hit["obvious"] and hit["kind"] == "scam_link" and auto_delete_on(d) and msg.get("message_id"):
        res = B.act("deleteMessage", "gsg_auto_delete_link", chat_id=B.CHAT_ID, message_id=int(msg["message_id"]))
        if isinstance(res, dict) and res.get("ok"):
            action, removed = "auto_deleted", True
    record(B, hit, who, msg, action=action, removed=removed)
    return action


def on_join(B, user):
    if not active():
        return None
    who = {"id": user.get("id"), "username": user.get("username") or "", "is_bot": bool(user.get("is_bot")),
           "name": " ".join(x for x in (user.get("first_name"), user.get("last_name")) if x), "is_chat": False}
    if exempt(B, who):
        return None
    hit = check_identity(B, who["username"], who["name"])
    if not hit:
        return None
    hit = dict(hit, detail="joined: " + hit["detail"])
    record(B, hit, who, None, action="alert_only", removed=False)
    return "alert_only"


# ---------------- alerts ----------------
LABEL = {"impersonator": "Impersonator", "scam_bait": "Scam bait", "scam_link": "Scam link", "seed_phrase": "Seed phrase pasted"}
ICON = {"high": "\U0001F534", "medium": "\U0001F7E1"}


def msg_link(B, mid):
    cid = str(B.CHAT_ID)
    if not mid or not cid.startswith("-100"):
        return None
    return "https://t.me/c/%s/%d" % (cid[4:], int(mid))


def _defang(s):
    s = re.sub(r"(?i)https?://", "hxxp://", str(s)).replace("[.]", ".")
    s = s.replace(".", "[.]")   # idempotent: safe to defang an already defanged stored detail
    # M2: bare Telegram handles / t.me paths are auto-linked too; break them so nobody taps a scammer account
    s = s.replace("@\u200b", "@")
    return re.sub(r"@(?=\w)", "@\u200b", s)


def _safe_detail(s):
    """Defang a stored detail for display (also covers details saved before this fix)."""
    return _defang(str(s or ""))


def _snippet(hit, msg):
    if hit["kind"] == "seed_phrase" or not msg:
        return ""
    t = str(msg.get("text") or msg.get("caption") or "")
    try:
        import dm_secret_guard
        if dm_secret_guard.looks_secret({"text": t}):
            return "[hidden]"
    except Exception:  # noqa: BLE001  # nosec B110
        sys.stderr.write("group_scam_guard: non-fatal error ignored\n")
    return _defang(t[:200])


def _alert_text(B, a):
    who = html.escape(_defang(a.get("name") or "?"))   # v3 L1: a display name like claim-ccat.xyz must not be tappable
    if a.get("username"):
        who += " (@%s)" % html.escape(a["username"])
    who += " id %s" % a.get("uid")
    lines = ["\U0001F6E1\uFE0F <b>Group Scam Guard</b> %s %s" % (ICON.get(a["level"], ""), LABEL.get(a["kind"], a["kind"])),
             "<b>Who:</b> " + who, "<b>Why:</b> " + html.escape(_safe_detail(a.get("detail")))]
    if a.get("snippet"):
        lines.append("<b>Message:</b> <i>%s</i>" % html.escape(a["snippet"]))
    extra = [m for m in (a.get("extra_mids") or []) if m]
    if extra:
        links = []
        for m in extra[:10]:
            lk = msg_link(B, m)
            links.append('<a href="%s">%s</a>' % (html.escape(lk), m) if lk else str(m))
        lines.append("<b>More from this sender:</b> +%d more message%s (%s)%s" % (
            len(extra), "" if len(extra) == 1 else "s", ", ".join(links), "" if len(extra) <= 10 else " ..."))
    if a.get("link"):
        lines.append('<a href="%s">Open the message</a>' % html.escape(a["link"]))
    elif a.get("mid") is None:
        lines.append("(new member join, no message)")
    lines.append("<b>Status:</b> " + html.escape(a.get("status_text") or "waiting for an admin"))
    return "\n".join(lines)


def _pending_mids(a):
    """Message ids of this alert still believed to be up (the first one + repeats from the same sender)."""
    out = []
    if a.get("mid") and not a.get("removed"):
        out.append(int(a["mid"]))
    gone = set(a.get("extra_removed") or [])
    for m in a.get("extra_mids") or []:
        if m and int(m) not in gone and int(m) not in out:
            out.append(int(m))
    return out


def _buttons(a):
    if a.get("closed"):
        return {"inline_keyboard": []}
    aid = a["id"]
    row1, row2 = [], []
    pend = _pending_mids(a)
    if pend:
        row1.append({"text": "\U0001F5D1 Delete message" if len(pend) == 1 else "\U0001F5D1 Delete %d messages" % len(pend),
                     "callback_data": "%sdel:%s" % (CB, aid)})
    if not a.get("muted"):
        row1.append({"text": "\U0001F507 Mute 24h", "callback_data": "%smute:%s" % (CB, aid)})
    row2.append({"text": "\u26D4 Ban", "callback_data": "%sban:%s" % (CB, aid)})
    row2.append({"text": "\u2705 Dismiss", "callback_data": "%sdis:%s" % (CB, aid)})
    return {"inline_keyboard": [r for r in (row1, row2) if r]}


_LEVEL_RANK = {"medium": 1, "high": 2}


def _detail_type(detail):
    return str(detail or "").split(":", 1)[0].split(" (", 1)[0].strip()


def _mid_known(d, uid, mid, hit=None):
    """v4 L1: an edit is skipped only if the message is on an alert that is still OPEN and the new hit is not
    stronger than that alert. Edits of dismissed / closed alerts, or edits that escalate, are scanned again."""
    for a in d.get("alerts", {}).values():
        if a.get("uid") == uid and (a.get("mid") == mid or mid in (a.get("extra_mids") or [])):
            if a.get("closed"):
                continue
            if hit is not None and _LEVEL_RANK.get(hit.get("level"), 1) > _LEVEL_RANK.get(a.get("level"), 1):
                continue
            # v5 L1: same level but a different kind of scam (e.g. seed request -> drainer link) is scanned again
            if hit is not None and hit.get("kind") != a.get("kind"):
                continue
            if hit is not None and _detail_type(hit.get("detail")) != _detail_type(a.get("detail")) \
                    and a.get("kind") == "scam_bait" and _detail_type(hit.get("detail")) == "secret_request":
                continue
            return True
    return False


def _find_open_alert(d, uid, kind, now, window):
    best = None
    for a in d["alerts"].values():
        if a.get("uid") == uid and a.get("kind") == kind and not a.get("closed") \
                and now - a.get("at", 0) < window:
            if best is None or a.get("at", 0) >= best.get("at", 0):
                best = a
    return best


def record(B, hit, who, msg, action, removed):
    """Log the catch, then DM the admins.
    M3: a repeat from the same sender+kind within the dedupe window is added to that sender's open alert
    ("+N more messages", all message ids kept so Delete removes them all) instead of being dropped.
    The first catch from a sender in the window always alerts, even when the hourly cap is reached.
    Anything still suppressed by the cap is counted and summarized in one DM."""
    now = time.time()
    mid = (msg or {}).get("message_id")
    c = cfg()
    window = float(c.get("alert_dedupe_seconds") or 3600)
    uid = who.get("id")
    a = upd = None
    notice = None
    with _LOCK:
        d = load_state()
        is_edit = bool(mid and (msg or {}).get("edit_date"))
        is_edit_known = bool(is_edit and _mid_known(d, uid, int(mid), hit))
        if not is_edit_known:
            d["counts"][hit["kind"]] = d["counts"].get(hit["kind"], 0) + 1
        if not is_edit_known:
            catch = {"at": int(now), "kind": hit["kind"], "level": hit["level"], "uid": uid,
                     "who": who.get("username") or who.get("name"), "detail": _defang(hit["detail"][:200]), "mid": mid,
                     "action": action}
            d["recent"].append(catch)
        edit_skip = is_edit_known   # v3 L6 / v4 L1
        key = "%s:%s" % (uid, hit["kind"])
        dup = now - d["dedupe"].get(key, 0) < window
        if edit_skip:
            how = "edit_skipped"
        d["sent_times"] = [t for t in d["sent_times"] if now - t < 3600]
        capped = len(d["sent_times"]) >= int(c.get("alert_cap_per_hour") or 20)
        seen = d.setdefault("sender_seen", {})
        d["sender_seen"] = {k: v for k, v in seen.items() if now - v < window}
        first_from_sender = str(uid) not in d["sender_seen"]
        how = "edit_skipped" if edit_skip else None
        if edit_skip:
            pass
        elif dup:
            prev = _find_open_alert(d, uid, hit["kind"], now, window)
            if prev is not None and not is_edit:
                if mid and not removed:
                    prev.setdefault("extra_mids", [])
                    if int(mid) != prev.get("mid") and int(mid) not in prev["extra_mids"]:
                        prev["extra_mids"].append(int(mid))
                prev["more"] = int(prev.get("more") or 0) + 1
                upd, how = dict(prev), "repeat_added"
            elif is_edit or not capped or first_from_sender:
                how = "new"   # v4 L1: a re-scanned edit (dismissed earlier, or escalated) always gets its own alert
            else:
                how = "suppressed"
        elif not capped or first_from_sender:
            how = "new"
        else:
            how = "suppressed"
        # v3 L2: hard ceiling on alerts per hour, even for new senders (a raid from many accounts)
        if how == "new" and len(d["sent_times"]) >= int(c.get("alert_hard_ceiling_per_hour") or 60):
            how = "suppressed"
        if how == "new":
            aid = str(d["next_id"])
            d["next_id"] += 1
            d["dedupe"][key] = now
            d["sent_times"].append(now)
            d["sender_seen"][str(uid)] = now
            a = {"id": aid, "at": int(now), "kind": hit["kind"], "level": hit["level"], "detail": _defang(hit["detail"][:300]),
                 "uid": uid, "username": who.get("username"), "name": (who.get("name") or "")[:60],
                 "is_chat": bool(who.get("is_chat")), "mid": mid, "link": msg_link(B, mid) if mid and not removed else None,
                 "removed": bool(removed), "snippet": _snippet(hit, msg), "muted": False, "closed": False, "dms": [],
                 "extra_mids": [], "more": 0,
                 "status_text": {"auto_deleted": "auto-deleted by the guard", "delete_failed": "auto-delete FAILED"}.get(
                     action, "already removed by moderation" if removed else "waiting for an admin")}
            d["alerts"][aid] = a
        if how == "edit_skipped":
            save_state(d)
            glog(B, "edit_skipped", user_id=uid, message_id=mid, kind=hit["kind"])
            return None
        if how == "suppressed":
            cs = d.setdefault("cap_suppressed", {"count": 0, "since": int(now), "senders": []})
            cs["count"] = int(cs.get("count") or 0) + 1
            if uid not in cs["senders"]:
                cs["senders"] = (cs["senders"] + [uid])[-50:]
        # one summary DM when the cap is reached or suppressed catches are waiting (at most one per 10 min)
        pend = d.get("cap_suppressed") or {}
        if how == "suppressed" or (capped and not d.get("cap_notice_sent")):
            # suppressed catches always get summarized (at most one summary per 10 min; the count carries over)
            if how == "suppressed" and now - float(d.get("cap_supp_notice_at") or 0) >= 600:
                d["cap_supp_notice_at"] = now
                send_supp = True
            else:
                send_supp = False
            if send_supp or (capped and not d.get("cap_notice_sent") and now - float(d.get("cap_notice_at") or 0) >= 600):
                d["cap_notice_at"] = now
                d["cap_notice_sent"] = True
                notice = {"count": int(pend.get("count") or 0), "senders": len(pend.get("senders") or [])}
                if notice["count"]:
                    d["cap_supp_notice_at"] = now
                    d["cap_suppressed"] = {"count": 0, "since": int(now), "senders": []}
        if not capped and len(d["sent_times"]) < int(c.get("alert_cap_per_hour") or 20):
            d["cap_notice_sent"] = False
        save_state(d)
    glog(B, "catch", kind=hit["kind"], level=hit["level"], user_id=uid, who=who.get("username") or who.get("name"),
         message_id=mid, detail=_defang(hit["detail"][:200]), action=action,
         alert={"repeat_added": "repeat_added:%s" % (upd or {}).get("id"), "suppressed": "rate_limited"}.get(how, (a or {}).get("id")))
    if a:
        _send_alert(B, a)
    if upd:
        _refresh_dms(B, upd)
    if notice:
        _send_cap_notice(B, notice)
    _schedule_cap_flush(B)
    return a or upd


_flush_timer = {"t": None}
CAP_FLUSH_SECONDS = 600


def _schedule_cap_flush(B):
    """v3 L2: if suppressed catches are waiting, send their summary after 10 min even if no new catch arrives."""
    if getattr(B, "DRY_RUN", False):
        return
    try:
        with _LOCK:
            pend = int((load_state().get("cap_suppressed") or {}).get("count") or 0)
            t = _flush_timer["t"]
            if pend and (t is None or not t.is_alive()):
                t = threading.Timer(CAP_FLUSH_SECONDS, _flush_cap_summary, args=(B,))
                t.daemon = True
                _flush_timer["t"] = t
                t.start()
    except Exception:  # noqa: BLE001  # nosec B110
        sys.stderr.write("group_scam_guard: could not schedule cap summary\n")


def _flush_cap_summary(B):
    notice = None
    with _LOCK:
        _flush_timer["t"] = None
        d = load_state()
        pend = d.get("cap_suppressed") or {}
        if int(pend.get("count") or 0):
            notice = {"count": int(pend.get("count") or 0), "senders": len(pend.get("senders") or [])}
            d["cap_suppressed"] = {"count": 0, "since": int(time.time()), "senders": []}
            d["cap_supp_notice_at"] = time.time()
            save_state(d)
    if notice:
        _send_cap_notice(B, notice)


def _send_cap_notice(B, notice):
    txt = ("\U0001F6E1\uFE0F <b>Group Scam Guard</b>: the hourly alert cap was reached. %d more catch%s from %d sender%s "
           "%s not sent as separate alerts. Open /guard recent to see every catch." % (
               notice["count"], "" if notice["count"] == 1 else "es", notice["senders"],
               "" if notice["senders"] == 1 else "s", "was" if notice["count"] == 1 else "were"))
    if not notice["count"]:
        txt = ("\U0001F6E1\uFE0F <b>Group Scam Guard</b>: the hourly alert cap was reached. New senders still alert; "
               "repeats are added to their open alert. See /guard recent for every catch.")
    sent = 0
    for adm in admin_profiles(B):
        if adm.get("is_bot") or not adm.get("id"):
            continue
        res = B.act("sendMessage", "gsg_cap_notice", chat_id=int(adm["id"]), text=txt, parse_mode="HTML",
                    link_preview_options={"is_disabled": True})
        sent += 1 if isinstance(res, dict) and res.get("ok") else 0
    glog(B, "cap_notice", suppressed=notice["count"], delivered=sent)


def _send_alert(B, a):
    sent = []
    recips = [adm for adm in admin_profiles(B) if not adm.get("is_bot") and adm.get("id")]
    if not recips:
        glog(B, "no_alert_recipients", alert=a.get("id"), kind=a.get("kind"))   # L5
    for adm in recips:
        if adm.get("is_bot") or not adm.get("id"):
            continue
        res = B.act("sendMessage", "gsg_alert", chat_id=int(adm["id"]), text=_alert_text(B, a), parse_mode="HTML",
                    reply_markup=_buttons(a), link_preview_options={"is_disabled": True})
        if isinstance(res, dict) and res.get("ok"):
            m = (res.get("result") or {}).get("message_id")
            if m:
                sent.append([int(adm["id"]), int(m)])
        else:
            glog(B, "alert_dm_failed", admin_id=adm["id"], error=str((res or {}).get("description") or "")[:120])
    with _LOCK:
        d = load_state()
        if a["id"] in d["alerts"]:
            d["alerts"][a["id"]]["dms"] = sent
            save_state(d)
    return sent


def _refresh_dms(B, a):
    for chat_id, m in a.get("dms") or []:
        B.act("editMessageText", "gsg_alert_update", chat_id=chat_id, message_id=m, text=_alert_text(B, a),
              parse_mode="HTML", reply_markup=_buttons(a), link_preview_options={"is_disabled": True})


def _is_admin(B, uid):
    if uid is None:
        return False
    try:
        if uid in B.admin_ids():
            return True
    except Exception:  # noqa: BLE001  # nosec B110
        sys.stderr.write("group_scam_guard: non-fatal error ignored\n")
    return any(x.get("id") == uid and not x.get("is_bot") for x in admin_profiles(B))


def _answer(B, cb, text):
    B.act("answerCallbackQuery", "gsg_tap", callback_query_id=cb.get("id"), text=text[:190])


def handles_callback(data):
    return str(data or "").startswith(CB)


def on_callback(B, cb):
    """Admin taps on an alert. L6: state is read/written under _LOCK, but every Telegram call runs outside it."""
    data = str(cb.get("data") or "")
    frm = cb.get("from") or {}
    uid = frm.get("id")
    if not _is_admin(B, uid):
        _answer(B, cb, "Admins only.")
        glog(B, "tap_refused", user_id=uid, data=data[:40])
        return
    parts = data[len(CB):].split(":")
    if parts[0] == "cfg":
        return _cfg_callback(B, cb, parts[1] if len(parts) > 1 else "")
    if len(parts) != 2:
        _answer(B, cb, "Unknown button.")
        return
    act_name, aid = parts
    by = frm.get("username") or frm.get("first_name") or str(uid)
    when = time.strftime("%-I:%M %p %Z")
    with _LOCK:
        d0 = load_state()
        a = d0["alerts"].get(aid)
        busy = bool(a) and a.get("busy_at") and time.time() - float(a["busy_at"]) < 120
        if a and not a.get("closed") and not busy and act_name in ("del", "mute", "ban", "dis"):
            a["busy_at"] = time.time()   # v3 L3: claim the alert before any Telegram call
            d0["alerts"][aid] = a
            save_state(d0)
    if not a:
        _answer(B, cb, "That alert expired.")
        return
    if a.get("closed"):
        _answer(B, cb, "Already handled: " + (a.get("status_text") or ""))
        return
    if busy:
        _answer(B, cb, "Another admin is handling this alert right now.")
        return
    target_admin = _is_admin(B, a.get("uid"))   # L6: admin_ids() + admin profiles
    a = dict(a)
    ok, toast = False, ""
    dismissed = False
    if act_name == "del":
        pend = _pending_mids(a)
        if pend:
            done, failed = [], []
            for m in pend:
                r = B.act("deleteMessage", "gsg_admin_delete", chat_id=B.CHAT_ID, message_id=int(m))
                (done if isinstance(r, dict) and r.get("ok") else failed).append(int(m))
            ok = bool(done)
            if a.get("mid") and int(a["mid"]) in done:
                a["removed"] = True
                a["link"] = None
            a["extra_removed"] = sorted(set(a.get("extra_removed") or []) | {m for m in done if m != a.get("mid")})
            if len(pend) == 1:
                toast = "Deleted." if ok else "Could not delete (already gone?)."
            else:
                toast = "Deleted %d of %d messages." % (len(done), len(pend))
            if ok:
                a["status_text"] = ("deleted %d message%s by %s at %s" % (len(done), "" if len(done) == 1 else "s", by, when)
                                    if len(pend) > 1 else "deleted by %s at %s" % (by, when))
        else:
            toast = "No message to delete."
    elif act_name == "mute":
        if target_admin:
            toast = "That user is an admin. Not muted."
        elif a.get("is_chat"):
            toast = "Can't mute a channel. Use Ban."
        else:
            perms = {k: False for k in ("can_send_messages", "can_send_audios", "can_send_documents", "can_send_photos",
                                        "can_send_videos", "can_send_video_notes", "can_send_voice_notes", "can_send_polls",
                                        "can_send_other_messages", "can_add_web_page_previews")}
            r = B.act("restrictChatMember", "gsg_admin_mute24h", chat_id=B.CHAT_ID, user_id=int(a["uid"]),
                      permissions=perms, use_independent_chat_permissions=True, until_date=int(time.time()) + 86400)
            ok = isinstance(r, dict) and r.get("ok")
            a["muted"] = bool(ok)
            toast = "Muted for 24 hours." if ok else "Mute failed."
            if ok:
                a["status_text"] = "muted 24h by %s at %s" % (by, when)
    elif act_name == "ban":
        if target_admin:
            toast = "That user is an admin. Not banned."
        else:
            pend = _pending_mids(a)
            first = pend[0] if pend else None
            r = B.ban_user(int(a["uid"]), first, "gsg_admin_ban:" + a["kind"],
                           is_chat=bool(a.get("is_chat")), who=a.get("username") or a.get("name"), snippet=None,
                           source="group_scam_guard:admin:%s" % uid)
            ok = isinstance(r, dict) and r.get("ok")
            if ok:
                for m in pend[1:]:   # M3: also remove the repeat messages
                    B.act("deleteMessage", "gsg_admin_ban_repeat", chat_id=B.CHAT_ID, message_id=int(m))
            toast = "Banned." if ok else "Ban failed."
            if ok:
                a.update(closed=True, removed=True, link=None, status_text="banned by %s at %s" % (by, when))
                a["extra_removed"] = list(a.get("extra_mids") or [])
    elif act_name == "dis":
        ok = dismissed = True
        a.update(closed=True, status_text="dismissed by %s at %s" % (by, when))
        toast = "Dismissed."
    else:
        toast = "Unknown button."
    with _LOCK:
        d = load_state()
        cur = d["alerts"].get(aid) or {}
        # keep repeats that arrived while the Telegram calls were running
        for m in cur.get("extra_mids") or []:
            if m not in (a.get("extra_mids") or []):
                a.setdefault("extra_mids", []).append(m)
        a["more"] = max(int(cur.get("more") or 0), int(a.get("more") or 0))
        a["dms"] = cur.get("dms", a.get("dms", []))
        if dismissed:
            d["counts"]["dismissed"] = d["counts"].get("dismissed", 0) + 1
        a.pop("busy_at", None)
        late = []
        if act_name == "ban" and a.get("closed"):
            # v3 L3: repeats that arrived while the Ban ran are deleted too
            gone = set(a.get("extra_removed") or [])
            late = [int(m) for m in (a.get("extra_mids") or []) if m and int(m) not in gone]
        d["alerts"][aid] = a
        save_state(d)
    for m in late:
        B.act("deleteMessage", "gsg_admin_ban_repeat", chat_id=B.CHAT_ID, message_id=int(m))
    if late:
        with _LOCK:
            d = load_state()
            if aid in d["alerts"]:
                d["alerts"][aid]["extra_removed"] = sorted(set(d["alerts"][aid].get("extra_removed") or []) | set(late))
                save_state(d)
    glog(B, "admin_action", action=act_name, alert=aid, by=uid, target=a.get("uid"), ok=bool(ok), kind=a.get("kind"))
    _answer(B, cb, toast)
    _refresh_dms(B, a)


# ---------------- /guard (private, admins only) ----------------
GUARD_RE = re.compile(r"(?i)^/guard(?:@(\w+))?(?:\s+(.*))?$", re.S)


def _bot_rights(B):
    try:
        me = B.api("getMe")
        uid = ((me or {}).get("result") or {}).get("id")
        r = (B.api("getChatMember", chat_id=B.CHAT_ID, user_id=uid) or {}).get("result") or {}
        return {"status": r.get("status"), "delete": bool(r.get("can_delete_messages")),
                "restrict": bool(r.get("can_restrict_members"))}
    except Exception:  # noqa: BLE001
        return {"status": "unknown", "delete": False, "restrict": False}


def status_text(B):
    d = load_state()
    now = time.time()
    day = [c for c in d["recent"] if now - c.get("at", 0) < 86400]
    rights = _bot_rights(B)
    yn = {True: "yes", False: "NO"}
    lines = ["\U0001F6E1\uFE0F <b>Group Scam Guard</b>",
             "Mode: <b>%s</b> (alerts go to admins by DM; the guard never bans by itself%s)" % (
                 mode(), "; 'public' works the same as 'admins'" if mode() == "public" else ""),
             "Seed phrases: always deleted while on, for everyone including admins (poster told by DM, no group notice)",
             "Auto-delete obvious scam links: <b>%s</b>" % ("ON" if auto_delete_on(d) else "off"),
             "Bot rights: %s, delete %s, mute/ban %s" % (rights["status"], yn[rights["delete"]], yn[rights["restrict"]]),
             "Catches in the last 24h: %d | all-time dismissed: %d" % (len(day), d["counts"].get("dismissed", 0)),
             "Allowlist: %d users" % (len(d["allow_ids"]) + len(d["allow_usernames"])), ""]
    if d["recent"]:
        lines.append("<b>Recent catches</b>")
        for c in d["recent"][-8:][::-1]:
            lines.append("• %s %s %s: %s (%s)" % (time.strftime("%b %-d %-I:%M %p", time.localtime(c["at"])),
                                                ICON.get(c["level"], ""), html.escape(str(c.get("who") or c.get("uid"))),
                                                html.escape(_safe_detail(c["detail"])[:120]), c["action"]))
    else:
        lines.append("No catches yet.")
    lines += ["", "Commands: /guard autodelete on|off, /guard allow &lt;user id or @username&gt;, "
              "/guard unallow &lt;...&gt;, /guard allowlist, /guard recent"]
    return "\n".join(lines)


def _menu(d):
    return {"inline_keyboard": [[{"text": "Auto-delete links: %s" % ("ON, tap to turn off" if auto_delete_on(d) else "off, tap to turn on"),
                                  "callback_data": CB + "cfg:auto"}],
                                [{"text": "Recent catches", "callback_data": CB + "cfg:recent"},
                                 {"text": "Allowlist", "callback_data": CB + "cfg:allow"}]]}


def _set_auto(B, on, uid):
    with _LOCK:
        d = load_state()
        d["auto_delete_obvious"] = bool(on)
        save_state(d)
    glog(B, "toggle", setting="auto_delete_obvious", value=bool(on), by=uid)
    return d


def _allowlist_text(d):
    items = [str(x) for x in d["allow_ids"]] + ["@" + x for x in d["allow_usernames"]]
    return "Allowlist (never flagged): " + (", ".join(items) if items else "empty") + "\nAdmins and the bot are always allowed."


def _recent_text(d):
    if not d["recent"]:
        return "No catches yet."
    out = ["<b>Last 15 catches</b>"]
    for c in d["recent"][-15:][::-1]:
        out.append("• %s %s %s id %s: %s, %s" % (time.strftime("%b %-d %-I:%M %p", time.localtime(c["at"])), c["kind"],
                                               html.escape(str(c.get("who") or "")), c.get("uid"), html.escape(_safe_detail(c["detail"])[:130]), c["action"]))
    return "\n".join(out)


def _dm(B, chat_id, text, markup=None):
    p = {"chat_id": int(chat_id), "text": str(text)[:4000], "parse_mode": "HTML", "link_preview_options": {"is_disabled": True}}
    if markup:
        p["reply_markup"] = markup
    return B.act("sendMessage", "gsg_status", **p)


def _cfg_callback(B, cb, what):
    uid = (cb.get("from") or {}).get("id")
    chat_id = ((cb.get("message") or {}).get("chat") or {}).get("id") or uid
    d = load_state()
    if what == "auto":
        d = _set_auto(B, not auto_delete_on(d), uid)
        _answer(B, cb, "Auto-delete obvious scam links: " + ("ON" if auto_delete_on(d) else "off"))
        m = (cb.get("message") or {}).get("message_id")
        if m:
            B.act("editMessageText", "gsg_status", chat_id=chat_id, message_id=int(m), text=status_text(B), parse_mode="HTML",
                  reply_markup=_menu(d), link_preview_options={"is_disabled": True})
        return
    _answer(B, cb, "OK")
    _dm(B, chat_id, _recent_text(d) if what == "recent" else html.escape(_allowlist_text(d)))


def _target(arg):
    a = str(arg or "").strip().split()[0] if str(arg or "").strip() else ""
    if re.fullmatch(r"-?\d{4,20}", a):
        return "id", int(a)
    if re.fullmatch(r"@?[A-Za-z0-9_]{4,32}", a):
        return "name", a.lstrip("@").lower()
    return None, None


def handle_private(B, msg):
    """/guard in a private chat. True if handled."""
    text = str(msg.get("text") or "").strip()
    m = GUARD_RE.match(text)
    if not m:
        return False
    if (msg.get("chat") or {}).get("type") != "private":
        return False   # M5: never answer /guard in a group, even if a call site changes
    if m.group(1) and m.group(1).lower() != str(B.CFG.get("bot_username", "")).lower():
        return False
    chat_id = (msg.get("chat") or {}).get("id")
    uid = (msg.get("from") or {}).get("id")
    if not _is_admin(B, uid):
        _dm(B, chat_id, "/guard is for Costco Cat group admins.")
        glog(B, "command_refused", user_id=uid)
        return True
    args = (m.group(2) or "").strip().split(None, 1)
    sub = args[0].lower() if args else ""
    rest = args[1] if len(args) > 1 else ""
    d = load_state()
    if sub in ("autodelete", "auto"):
        v = rest.strip().lower()
        if v not in ("on", "off"):
            _dm(B, chat_id, "Use /guard autodelete on or /guard autodelete off")
            return True
        d = _set_auto(B, v == "on", uid)
        _dm(B, chat_id, "Auto-delete obvious scam links is now %s. Seed phrases are always deleted. The guard never bans."
            % ("ON" if v == "on" else "off"))
        return True
    if sub in ("allow", "unallow"):
        kind, val = _target(rest)
        if not kind:
            _dm(B, chat_id, "Use /guard %s 123456789 or /guard %s @username" % (sub, sub))
            return True
        with _LOCK:
            d = load_state()
            lst = d["allow_ids"] if kind == "id" else d["allow_usernames"]
            if sub == "allow" and val not in lst:
                lst.append(val)
            if sub == "unallow" and val in lst:
                lst.remove(val)
            save_state(d)
        glog(B, "allowlist", op=sub, target=val, by=uid)
        _dm(B, chat_id, html.escape("Done. " + _allowlist_text(d)))
        return True
    if sub == "allowlist":
        _dm(B, chat_id, html.escape(_allowlist_text(d)))
        return True
    if sub == "recent":
        _dm(B, chat_id, _recent_text(d))
        return True
    _dm(B, chat_id, status_text(B), _menu(d))
    return True
