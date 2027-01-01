#!/usr/bin/env python3
"""/scamdesk Scam Report Desk for the Costco Cat ($CCAT) group bot (Dec 30 2026).

Community scam reporting with admin review, in a private chat with the bot:
- Members report a suspected scam (wallet address, token contract, website link or @handle) with one-tap buttons,
  pick a reason and may add a short note. Reports go into a review queue.
- Admins get a private review queue (/scamqueue or the Review queue button) with Approve / Reject / Need more info /
  Reject + block reporter buttons. Approved entries form the community blocklist.
- /isitscam <address|link|@handle> checks the community blocklist, pending reports, our posted Red Flag Alerts
  (research_work/redflags_posted.json), the local ~493k phishing/drainer domain feed (safety_tools) and look-alike
  domains / handles (lookalike_v2). Plain-English verdict; "not proof it's safe" when nothing is found.
- Anti-spam: per-user daily limits and a minimum gap, dedupe (a repeat report of the same target adds the member to
  the existing report), reporter reputation (approved / rejected counts, trusted / low trust, admin block), lookup
  limits and a cap on the pending queue.
- Privacy: only Telegram user ids are stored for reporters, never names or usernames. The desk never asks for a seed
  phrase or private key, and pasted secrets are deleted and refused.
- In the group every desk command only replies with one button that opens the private chat.

Hooks into guided_tools.py (KEY, COMMANDS, MENU_BUTTON, mode(), run(), RUN_ON_OPEN) plus CALLBACK_PREFIX/on_callback.
State: data/scam_desk.json (atomic writes, file lock). Config: config.json -> "scam_report_desk". Offline except for
Telegram messages (the phishing feed and look-alike checks are local).
"""
import json
import os
import re
import sys
import tempfile
import threading
import time

try:
    import fcntl
except ImportError:  # pragma: no cover - non-POSIX
    fcntl = None

try:
    from zoneinfo import ZoneInfo
    _TZ = ZoneInfo("America/Vancouver")
except Exception:  # noqa: BLE001 - fall back to UTC labels
    _TZ = None

HERE = os.path.dirname(os.path.abspath(__file__))
KEY = "scamdesk"
COMMANDS = ("scamdesk", "reportscam", "isitscam", "scamqueue")
CALLBACK_PREFIX = "srd:"
CFG_PATH = os.path.join(HERE, "config.json")
STATE_PATH = os.path.join(HERE, "data", "scam_desk.json")
REDFLAGS_PATH = os.path.join(HERE, "research_work", "redflags_posted.json")
SAME_DEV_DIR = "/workspace/tools/same-dev"
DEFAULTS = {
    "mode": "off",
    "max_reports_per_day": 5,
    "trusted_reports_per_day": 10,
    "low_trust_reports_per_day": 1,
    "min_seconds_between_reports": 60,
    "lookups_per_hour": 60,
    "lookup_gap_seconds": 3,
    "max_pending": 300,
    "note_max_chars": 300,
    "notify_admins": True,
    "notify_gap_seconds": 900,
    "official_handles": [],
    # Kepler #2 review fixes (Dec 30 2026)
    "protected_addresses": [],
    "needs_info_timeout_hours": 72,
    "pending_expire_days": 30,
    "new_reporter_pending_cap": 50,
    "low_trust_pending_cap": 10,
    "public_pending_min_reporters": 2,
    "last_lookup_seconds": 600,
    # v2 fix check (Dec 30 2026): N1, "regular reporter" needs approved reports AND desk age
    "regular_min_approved": 1,
    "regular_min_age_days": 7,
}
MOD_EXEMPT = False
RUN_ON_OPEN = True
BOT_USERNAME = "CostcopussycatCCAT_bot"
ICON = "\U0001F6A8"
NAME = "Scam Report Desk"
MENU_BUTTON = {"text": ICON + " Scam Report Desk", "callback_data": KEY + ":open"}
WAIT_SECONDS = 600
FORM_SECONDS = 1800
TAP_GAP_SECONDS = 0.6
MAX_RESOLVED = 3000
MAX_USERS = 20000
FOOTER = "Never share your seed phrase or private key. Admins never DM first. NFA, DYOR."
CAVEAT = ("\u2139\uFE0F Nothing found is NOT proof it's safe. New scams appear every day, and our lists only know what "
          "has been reported or flagged.")

TYPES = {
    "w": ("wallet", "\U0001F45B Wallet address"),
    "c": ("contract", "\U0001FA99 Token contract"),
    "u": ("site", "\U0001F517 Website link"),
    "h": ("handle", "\U0001F464 @handle"),
}
REASONS = (
    ("sup", "Fake support / admin DM"),
    ("air", "Fake airdrop or claim site"),
    ("drn", "Drained a wallet / stole funds"),
    ("imp", "Pretending to be Costco Cat"),
    ("rug", "Rug pull or honeypot token"),
    ("inv", "Fake investment / 'double your crypto'"),
    ("oth", "Something else"),
)
REASON_TEXT = dict(REASONS)
STATUS_ICON = {"pending": "\u23F3 waiting for review", "needs_info": "\u2753 admins asked for more info",
               "approved": "\u2705 approved (on the blocklist)", "rejected": "\u274C not added"}
# Big public platforms: anyone can post there, so the platform itself is never "the scam".
BIG_PLATFORMS = {
    "google.com", "youtube.com", "youtu.be", "x.com", "twitter.com", "t.me", "telegram.me", "telegram.org",
    "github.com", "medium.com", "discord.com", "discord.gg", "facebook.com", "instagram.com", "tiktok.com",
    "reddit.com", "linktr.ee", "dexscreener.com", "solscan.io", "birdeye.so", "jup.ag", "raydium.io",
    "coingecko.com", "coinmarketcap.com", "etherscan.io", "basescan.org", "pump.fun", "apple.com",
    "microsoft.com", "amazon.com", "wikipedia.org", "whatsapp.com", "wa.me", "threads.net", "threads.com",
}
RESERVED_PATHS = {"joinchat", "c", "s", "share", "home", "i", "search", "explore", "settings", "login", "addstickers",
                  "addemoji", "proxy", "socks", "iv", "intent", "hashtag", "messages", "notifications", "compose"}

_CB_RE = re.compile(r"^srd:(home|rep|chk|mine|how|list|rl|q|skip|sub|x|t:([wcuh])|r:([a-z]{3})|"
                    r"(ap|rj|mi|bk|nx|info|rm|rmy):(\d{1,7}))$")
_CMD_RE = re.compile(r"^/([A-Za-z_]+)(?:@(\w+))?(?![A-Za-z0-9_])(.*)$", re.S)
_EVM_RE = re.compile(r"0x[0-9a-fA-F]{40}")
_B58_RE = re.compile(r"[1-9A-HJ-NP-Za-km-z]{32,44}")
_HANDLE_RE = re.compile(r"@?([A-Za-z0-9_]{3,32})")
_EVM_LINK_RE = re.compile(r"https?://(?:www\.)?(?:etherscan\.io|basescan\.org|bscscan\.com|arbiscan\.io|polygonscan\.com)"
                          r"/(?:address|token)/(0x[0-9a-fA-F]{40})/?(?:[?#]\S*)?", re.I)
_SOCIAL_POST_RE = re.compile(r"(?:https?://)?(?:www\.|mobile\.)?(t\.me|telegram\.me|x\.com|twitter\.com)/@?([A-Za-z0-9_]{1,32})"
                             r"/(?:status/\d+|\d+)/?(?:[?#]\S*)?", re.I)   # L13: x.com/<handle>/status/<id>, t.me/<handle>/<id>
_DEX_LINK_RE = re.compile(r"(?i)^(?:https?://)?(?:www\.)?dexscreener\.com/")
_SOCIAL_RE = re.compile(r"(?:https?://)?(?:www\.)?(t\.me|telegram\.me|x\.com|twitter\.com)/(@?[A-Za-z0-9_+]{1,64})/?(?:\?\S*)?", re.I)
_HOST_OK = re.compile(r"^(?=.{4,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z][a-z0-9-]{1,62}$")
_IP_RE = re.compile(r"^\d{1,3}(?:\.\d{1,3}){3}$")
_CTRL_RE = re.compile(r"[\u0000-\u0008\u000b-\u001f\u007f\u200b-\u200f\u202a-\u202e\u2066-\u2069]")
_UNICODE_DOTS = {0xFF0E: ".", 0x3002: ".", 0xFF61: "."}
_STRIP_CHARS = "<>\"'\u0060"

_lock = threading.RLock()
_last_tap = {}
_lookups = {}


# ---------- config ----------
def _top_cfg():
    try:
        with open(CFG_PATH, encoding="utf-8") as f:
            top = json.load(f)
        return top if isinstance(top, dict) else {}
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("scam_desk config read failed: %s\n" % type(e).__name__)
        return {}


def cfg():
    c = dict(DEFAULTS)
    top = _top_cfg()
    section = top.get("scam_report_desk")
    if isinstance(section, dict):
        c.update(section)
    for k, v in DEFAULTS.items():
        if isinstance(v, bool):
            c[k] = bool(c.get(k))
        elif isinstance(v, int):
            try:
                c[k] = max(0, int(c.get(k, v)))
            except (TypeError, ValueError):
                c[k] = v
    c["_contract"] = str(top.get("contract_address") or "")
    c["_allowlist"] = [str(x) for x in (top.get("allowlist") or []) if isinstance(x, str)]
    c["_bot_username"] = str(top.get("bot_username") or BOT_USERNAME)
    c["protected_addresses"] = [str(x).strip() for x in (c.get("protected_addresses") or []) if isinstance(x, str) and x.strip()] \
        if isinstance(c.get("protected_addresses"), list) else []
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
    if m == "admins":
        return _is_admin(B, frm)
    return False


def prompt_text():
    return ICON + " " + NAME + ": tap /scamdesk to report a scam or check an address, link or @handle."


def redact_for_log(text):
    """Our commands with input are logged without the input."""
    s = str(text or "").strip()
    m = re.match(r"(?i)^/(scamdesk|reportscam|isitscam|scamqueue)(?:@\w+)?(?![A-Za-z0-9_])(.*)$", s, re.S)
    if m and m.group(2).strip():
        return "/" + m.group(1).lower() + " [input not logged]"
    return None


def mod_input_ok(rest):
    return False


# ---------- state ----------
def _empty():
    return {"v": 1, "next_id": 1, "reports": {}, "blocklist": {}, "rep": {}, "users": {}, "meta": {}}


BAK_SUFFIX = ".bak"
_broken = {"on": False, "alerted": 0.0, "copied": None}


class StateUnavailable(Exception):
    """The state file is unreadable and no good backup exists: refuse to write (L6)."""


def _parse_state(path):
    with open(path, encoding="utf-8") as f:
        d = json.load(f)
    if not isinstance(d, dict) or not isinstance(d.get("reports"), dict):
        raise ValueError("bad shape")
    base = _empty()
    for k, v in base.items():
        if not isinstance(d.get(k), type(v)):
            d[k] = v
    return d


def _load(strict=False):
    """Load the state. L6: a corrupt file is COPIED aside (never moved), the newest good .bak copy is used if there is
    one, and otherwise writes are refused (strict=True raises) so the blocklist and reputations are never wiped."""
    try:
        d = _parse_state(STATE_PATH)
        _broken["on"] = False
        return d
    except FileNotFoundError:
        _broken["on"] = False
        return _empty()
    except Exception as e:  # noqa: BLE001
        try:   # N3: one copy per corruption, identified by the broken file's mtime, size and content hash
            with open(STATE_PATH, "rb") as fi:
                raw = fi.read()
            st = os.stat(STATE_PATH)
            import hashlib
            sig = (st.st_mtime_ns, st.st_size, hashlib.sha256(raw).hexdigest())
            if _broken.get("copied") != sig:
                bad = STATE_PATH + ".corrupt-%d" % int(time.time())
                n = 0
                while os.path.exists(bad):
                    n += 1
                    bad = STATE_PATH + ".corrupt-%d-%d" % (int(time.time()), n)
                with open(bad, "wb") as fo:
                    fo.write(raw)
                os.chmod(bad, 0o600)
                _broken["copied"] = sig
                sys.stderr.write("scam_desk: state file unreadable (%s), copied aside\n" % type(e).__name__)
        except OSError:
            sys.stderr.write("scam_desk: could not copy unreadable state aside\n")
        try:
            d = _parse_state(STATE_PATH + BAK_SUFFIX)
            sys.stderr.write("scam_desk: using the last good backup copy\n")
            _broken["on"] = False
            d.setdefault("meta", {})["restored_from_backup"] = time.time()
            return d
        except Exception:  # noqa: BLE001
            _broken["on"] = True
            if strict:
                raise StateUnavailable("state unreadable") from None
            return _empty()


def _save(d):
    if _broken["on"]:
        raise StateUnavailable("state unreadable")
    folder = os.path.dirname(STATE_PATH)
    os.makedirs(folder, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".scam_desk_", dir=folder)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(d, f, separators=(",", ":"), ensure_ascii=False)
            f.flush()
            os.fsync(f.fileno())
        os.chmod(tmp, 0o600)
        if os.path.exists(STATE_PATH):   # L6: keep the previous good copy as a backup
            try:
                with open(STATE_PATH, "rb") as fi:
                    old = fi.read()
                json.loads(old.decode("utf-8"))
                btmp = STATE_PATH + BAK_SUFFIX + ".tmp"
                with open(btmp, "wb") as fo:
                    fo.write(old)
                os.chmod(btmp, 0o600)
                os.replace(btmp, STATE_PATH + BAK_SUFFIX)
            except Exception:  # noqa: BLE001 - never back up a broken file
                sys.stderr.write("scam_desk: backup copy skipped\n")
        os.replace(tmp, STATE_PATH)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            sys.stderr.write("scam_desk: could not remove temp file\n")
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


def _tx(fn):
    """Load, change and save the state under the thread lock and the file lock. Returns fn(d).
    Raises StateUnavailable (nothing written) if the state file is corrupt and no backup exists (L6)."""
    with _lock, _FileLock():
        d = _load(strict=True)
        _maintain(d, cfg())
        out = fn(d)
        _prune(d)
        _save(d)
        return out


def _read():
    with _lock, _FileLock():   # L6: never inspect the file outside the file lock
        d = _load()
        if not _broken["on"] and _maintain(d, cfg(), dry=True):
            try:
                d = _load(strict=True)
                _maintain(d, cfg())
                _prune(d)
                _save(d)
            except StateUnavailable:
                pass
        return d


OPEN = ("pending", "needs_info")


def _maintain(d, c, dry=False):
    """M1: a needs_info report with no reply for needs_info_timeout_hours goes back to pending (admins can decide it).
    L11: open reports older than pending_expire_days are closed as expired (no reputation change).
    L10: a member's last checked target is forgotten after last_lookup_seconds. Returns True if anything changed."""
    now = time.time()
    changed = _backfill_since(d, dry)   # N6
    ni_limit = max(1, int(c.get("needs_info_timeout_hours", 72) or 72)) * 3600
    exp_limit = max(1, int(c.get("pending_expire_days", 30) or 30)) * 86400
    last_limit = max(60, int(c.get("last_lookup_seconds", 600) or 600))
    for r in d["reports"].values():
        st = r.get("status")
        if st not in OPEN:
            continue
        if now - float(r.get("created", now)) > exp_limit:
            changed = True
            if not dry:
                r["status"] = "rejected"
                r["expired"] = True
                r["updated"] = now
            continue
        if st == "needs_info" and now - float(r.get("info_asked", r.get("updated", now))) > ni_limit:
            changed = True
            if not dry:
                r["status"] = "pending"
                r["info_timed_out"] = True
                r["updated"] = now
    for u in d["users"].values():
        last = u.get("last")
        if isinstance(last, dict) and now - float(last.get("t", 0)) > last_limit:
            changed = True
            if not dry:
                u.pop("last", None)
        elif last is not None and not isinstance(last, dict):
            changed = True
            if not dry:
                u.pop("last", None)
    return changed


def _prune(d):
    now = time.time()
    done = [r for r in d["reports"].values() if r.get("status") in ("approved", "rejected")]
    if len(done) > MAX_RESOLVED:
        done.sort(key=lambda r: r.get("updated", 0))
        for r in done[:len(done) - MAX_RESOLVED]:
            d["reports"].pop(str(r.get("id")), None)
    users = d["users"]
    for k in [k for k, u in users.items() if not u.get("step") and now - float(u.get("at", 0)) > 7 * 86400]:
        users.pop(k, None)
    if len(users) > MAX_USERS:
        for k in sorted(users, key=lambda k: users[k].get("at", 0))[:len(users) - MAX_USERS]:
            users.pop(k, None)
    for r in d["rep"].values():
        r["sent"] = [t for t in r.get("sent", []) if now - t < 86400][-50:]


def _rep(d, uid):
    r = d["rep"].setdefault(str(uid), {"ok": 0, "rej": 0, "blocked": False, "sent": []})
    r.setdefault("ok", 0)
    r.setdefault("rej", 0)
    r.setdefault("blocked", False)
    r.setdefault("sent", [])
    if not r.get("since"):   # N1: desk age = time since this account's first report
        r["since"] = time.time()
    return r


def _backfill_since(d, dry=False):
    """N6: reputation records saved before v3 have no "since". Use the earliest report the account is on; if none is
    left and the account has approved reports, treat it as old enough to be regular. Returns True if anything changed."""
    missing = {k for k, r in d["rep"].items() if isinstance(r, dict) and not r.get("since")}
    if not missing:
        return False
    earliest = {}
    for rep_ in d["reports"].values():
        try:
            created = float(rep_.get("created", 0) or 0)
        except (TypeError, ValueError):
            continue
        if created <= 0:
            continue
        for u in rep_.get("reporters") or []:
            k = str(u)
            if k in missing and (k not in earliest or created < earliest[k]):
                earliest[k] = created
    changed = False
    for k in missing:
        since = earliest.get(k)
        if since is None:
            if int(d["rep"][k].get("ok", 0) or 0) >= 1:
                since = 1.0   # approved before, no report left: old enough
            else:
                continue
        changed = True
        if not dry:
            d["rep"][k]["since"] = since
    return changed


def trust(r, c=None):
    """'blocked' | 'trusted' | 'low' | 'new' | 'normal' from a reputation record.
    v2 fix check N1: rejections never promote anyone. "normal" (regular reporter) needs at least
    regular_min_approved APPROVED reports and at least regular_min_age_days since the account's first report.
    Anyone else who is not trusted, low or blocked stays "new", so they stay under the new-reporter pending cap."""
    if not r:
        return "new"
    if r.get("blocked"):
        return "blocked"
    ok, rej = int(r.get("ok", 0)), int(r.get("rej", 0))
    if ok >= 3 and rej * 3 <= ok:
        return "trusted"
    if rej >= 3 and rej > ok:
        return "low"
    if c is None:
        c = cfg()
    min_ok = max(1, int(c.get("regular_min_approved", 1) or 1))
    min_age = max(0, int(c.get("regular_min_age_days", 7) or 0)) * 86400
    since = float(r.get("since", 0) or 0)
    if ok >= min_ok and since and time.time() - since >= min_age:
        return "normal"
    return "new"


TRUST_LABEL = {"trusted": "trusted reporter", "low": "low trust (mostly rejected)", "new": "new reporter",
               "normal": "regular reporter", "blocked": "blocked from reporting"}


# ---------- text helpers ----------
def _clean(text, limit):
    s = _CTRL_RE.sub("", str(text or ""))
    s = re.sub(r"[ \t]+", " ", s).strip()
    s = re.sub(r"\n{3,}", "\n\n", s)
    return s[:limit]


def defang(text):
    """Stop Telegram from turning user text into clickable links or @mentions."""
    s = str(text or "")
    s = re.sub(r"(?i)\bhttp(s?)://", r"hxxp\1://", s)
    s = re.sub(r"(?i)\btg://", "tg[:]//", s)   # L7
    # L7: any dot followed by a letter in any script (Latin, Cyrillic, ...)
    s = re.sub(r"(?<=[^\W_])\.(?=[^\W\d_])", "[.]", s)
    return s.replace("@", "\uFF20")


def show_target(kind, key):
    if kind == "domain":
        return defang(key)
    if kind == "handle":
        return "\uFF20" + key
    return key


def _date(ts):
    try:
        if _TZ is not None:
            import datetime
            return datetime.datetime.fromtimestamp(float(ts), _TZ).strftime("%b %-d, %Y") + " PT"
        return time.strftime("%b %d, %Y", time.gmtime(float(ts))) + " UTC"
    except Exception:  # noqa: BLE001
        return "an earlier date"


# ---------- input parsing ----------
def _is_solana(tok):
    if not _B58_RE.fullmatch(tok or ""):
        return False
    if SAME_DEV_DIR not in sys.path:
        sys.path.insert(0, SAME_DEV_DIR)
    try:
        from samedev.addresses import is_solana_address
        return bool(is_solana_address(tok))
    except Exception:  # noqa: BLE001 - decoder missing: accept the Base58 shape only
        return True


def _explorer_address(tok):
    try:
        import guided_tools
        for rx in guided_tools._EXPLORER_RES:
            mm = rx.fullmatch(tok)
            if mm and _is_solana(mm.group(1)):
                return mm.group(1)
    except Exception:  # noqa: BLE001
        return None
    return None


def _official_handles(c):
    out = {str(c.get("_bot_username") or BOT_USERNAME).lower()}
    for h in c.get("official_handles") or []:
        out.add(str(h).lstrip("@").lower())
    for a in c.get("_allowlist") or []:
        mm = re.match(r"(?i)^(?:www\.)?(x\.com|twitter\.com|t\.me|telegram\.me|youtube\.com|instagram\.com|tiktok\.com|"
                      r"threads\.com|threads\.net|truthsocial\.com|fomo\.family/profile)/@?([A-Za-z0-9_.]{3,40})$", a)
        if mm:
            out.add(mm.group(2).lower())
    return out


def _allow_hosts(c):
    return {a.lower() for a in (c.get("_allowlist") or []) if "/" not in a}


def _lookalike():
    try:
        import lookalike_v2
        return lookalike_v2
    except Exception:  # noqa: BLE001
        return None


def domain_key(host):
    """The part a scammer controls: the full host on shared hosting (x.vercel.app), else the registrable domain."""
    L = _lookalike()
    h = host.lower().rstrip(".")
    if h.startswith("www."):
        h = h[4:]
    if L is None:
        parts = h.split(".")
        return ".".join(parts[-2:])
    sr = L.shared_root_of(h)
    if sr:
        return h
    return L.base_domain(h)


def parse_target(raw):
    """One address, link or @handle -> {"kind": address|domain|handle, "key", "chain"?, "host"?} or {"error": text}."""
    s = str(raw or "").translate(_UNICODE_DOTS).strip().strip(_STRIP_CHARS)
    if not s:
        return {"error": "Send one wallet or token address, one website link, or one @handle."}
    if len(s.split()) != 1:
        return {"error": "Send just ONE address, link or @handle, with nothing else in the message."}
    if len(s) > 300:
        return {"error": "That's too long. Send just the address, link or @handle."}
    if _EVM_RE.fullmatch(s):
        return {"kind": "address", "chain": "evm", "key": s.lower()}
    m = _EVM_LINK_RE.fullmatch(s)
    if m:
        return {"kind": "address", "chain": "evm", "key": m.group(1).lower()}
    if _B58_RE.fullmatch(s):
        if _is_solana(s):
            return {"kind": "address", "chain": "sol", "key": s}
        if len(s) >= 32:
            return {"error": "That doesn't look like a valid Solana address. Copy it again from the explorer or wallet."}
    addr = _explorer_address(s)
    if addr:
        return {"kind": "address", "chain": "sol", "key": addr}
    m = _SOCIAL_POST_RE.fullmatch(s) or _SOCIAL_RE.fullmatch(s)
    if m:
        name = m.group(2).lstrip("@")
        if name.startswith("+") or name.lower() in RESERVED_PATHS:
            return {"error": "Private invite links can't be checked. Send the @handle of the account instead."}
        if not _HANDLE_RE.fullmatch(name):
            return {"error": "That doesn't look like a valid @handle."}
        return {"kind": "handle", "key": name.lower()}
    if s.startswith("@"):
        m = _HANDLE_RE.fullmatch(s)
        if not m:
            return {"error": "That doesn't look like a valid @handle (letters, numbers and _ only)."}
        return {"kind": "handle", "key": m.group(1).lower()}
    if "." not in s:
        m = _HANDLE_RE.fullmatch(s)
        if m and not s.isdigit():
            return {"kind": "handle", "key": m.group(1).lower()}
        return {"error": "I couldn't read that. Send one wallet or token address, one website link, or one @handle."}
    u = s if re.match(r"(?i)^[a-z][a-z0-9+.-]*://", s) else "https://" + s
    if not re.match(r"(?i)^https?://", u):
        return {"error": "Only website links (http or https) can be checked."}
    # full code audit H (Jan 1 2027): read the link the way a browser does - a backslash is a "/" - so the
    # host after a backslash-@ trick is the real destination, not the official-looking name after it.
    u = u.replace(chr(92), "/")
    try:
        from urllib.parse import urlsplit
        sp = urlsplit(u)
        host = (sp.hostname or "").lower().rstrip(".")
    except ValueError:
        return {"error": "That link looks broken. Send it again, or send just the website name."}
    if host and not host.isascii():
        try:
            host = host.encode("idna").decode("ascii").lower()
        except Exception:  # noqa: BLE001
            return {"error": "That website name uses characters I can't read. Send it again as plain text."}
    if _IP_RE.fullmatch(host or ""):
        return {"kind": "domain", "key": host, "host": host}
    if not _HOST_OK.fullmatch(host or ""):
        return {"error": "That doesn't look like a website link. Example: costcocat.com"}
    return {"kind": "domain", "key": domain_key(host), "host": host}


# ---------- lookups ----------
_rf_cache = {"mtime": None, "data": {}}


def redflags():
    try:
        mt = os.path.getmtime(REDFLAGS_PATH)
    except OSError:
        return {}
    if _rf_cache["mtime"] != mt:
        try:
            with open(REDFLAGS_PATH, encoding="utf-8") as f:
                d = json.load(f)
            _rf_cache["data"] = d if isinstance(d, dict) else {}
        except Exception as e:  # noqa: BLE001
            sys.stderr.write("scam_desk redflags read failed: %s\n" % type(e).__name__)
            _rf_cache["data"] = {}
        _rf_cache["mtime"] = mt
    return _rf_cache["data"]


def phish_hit(host, key):
    try:
        import safety_tools
        return bool(safety_tools.check_local_phish(host, key))
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("scam_desk phishing feed check failed: %s\n" % type(e).__name__)
        return False


def handle_lookalike(name, c):
    """The official handle this one imitates (not equal to it), or None."""
    r = handle_lookalike_level(name, c)
    return r[0] if r else None


def handle_lookalike_level(name, c):
    """(official handle, 'strong'|'weak') or None. L2: only a same-skeleton copy (e.g. earIy4lph4) is strong; a name
    that merely contains an official name (costcopussycat_fan) or is within 2 edits (earlyalpha) is weak."""
    L = _lookalike()
    official = _official_handles(c)
    if name in official:
        return None
    sk = L.skeleton(name) if L else name
    flat = sk.replace("_", "").replace(".", "")
    weak = None
    for o in sorted(official):
        osk = (L.skeleton(o) if L else o).replace("_", "").replace(".", "")
        if len(osk) < 5:
            continue
        if flat == osk:
            return o, "strong"
        if osk in flat:
            weak = weak or (o, "weak")
        elif L is not None and abs(len(flat) - len(osk)) <= 2 and L.damerau(flat, osk) <= 2:
            weak = weak or (o, "weak")
    return weak


def _kind_ok(entry, kind):
    """L4: an entry only matches a target of the same kind (older entries without a kind still match)."""
    k = entry.get("kind") if isinstance(entry, dict) else None
    return not k or k == kind


def _shared_root(host):
    L = _lookalike()
    if L is None:
        return None
    try:
        return L.shared_root_of(host)
    except Exception:  # noqa: BLE001
        return None


def is_bare_shared_root(t):
    """L1: the target IS a shared-hosting root (vercel.app, github.io, ...), not a site on it."""
    if t.get("kind") != "domain":
        return False
    host = (t.get("host") or t["key"]).lower().rstrip(".")
    if host.startswith("www."):
        host = host[4:]
    sr = _shared_root(host)
    return bool(sr and (host == sr or t["key"] == sr))


def _blocklist_hit(d, t):
    bl = d.get("blocklist") or {}
    e = bl.get(t["key"])
    if isinstance(e, dict) and _kind_ok(e, t["kind"]):
        return e
    if t["kind"] == "domain":
        parts = (t.get("host") or t["key"]).split(".")
        for i in range(len(parts) - 1):
            k = ".".join(parts[i:])
            e = bl.get(k)
            if isinstance(e, dict) and e.get("kind") == "domain":
                sr = _shared_root(k)
                if sr and k == sr:
                    continue   # L1: a bare shared-hosting root never flags the sites hosted on it
                return e
    return None


def _open_report(d, key, kind=None):
    for r in d["reports"].values():
        if r.get("key") == key and r.get("status") in ("pending", "needs_info") and (kind is None or _kind_ok(r, kind)):
            return r
    return None


def _protected_addresses(c):
    out = set()
    for a in c.get("protected_addresses") or []:
        a = str(a).strip()
        out.add(a.lower() if a.lower().startswith("0x") else a)
    return out


def official_of(t, c):
    """Text naming what this is officially, or None."""
    if t["kind"] == "address":
        key = t["key"].lower() if t["key"].lower().startswith("0x") else t["key"]
        con = str(c.get("_contract") or "")
        if con and key == (con.lower() if con.lower().startswith("0x") else con):
            return "the official Costco Cat ($CCAT) contract address"
        if key in _protected_addresses(c):
            return "an official Costco Cat wallet"
        return None
    if t["kind"] == "handle":
        if t["key"] in _official_handles(c):
            return "an official Costco Cat account name"
        return None
    host = t.get("host") or t["key"]
    hosts = _allow_hosts(c)
    if host in hosts or t["key"] in hosts:
        return "the official Costco Cat website"
    L = _lookalike()
    if L is not None:
        try:
            r = L.lookalike_v2(host)
            if r.get("level") == "official":
                brand = r.get("brand")
                if not brand:
                    for b in L.BRANDS:
                        if host in b.get("official", []) or t["key"] in b.get("official", []):
                            brand = b.get("brand")
                            break
                return "the real %s website" % (brand or "brand") if brand != "Costco Cat" else "the official Costco Cat website"
        except Exception:  # noqa: BLE001
            return None
    return None


def _redflag_for(t):
    rf = redflags()
    hit = rf.get(t["key"])
    if hit is None and t["key"].lower().startswith("0x"):   # L5: checksummed 0x keys
        low = t["key"].lower()
        for k, v in rf.items():
            if str(k).lower() == low:
                return v
    return hit


def pending_is_public(d, rep, c):
    """M4: unreviewed reports are shown to members only once enough different members reported it AND at least one of
    them is a trusted reporter. Otherwise only admins see them."""
    reps = list(dict.fromkeys(rep.get("reporters") or []))
    if len(reps) < max(2, int(c.get("public_pending_min_reporters", 2) or 2)):
        return False
    return any(trust(d["rep"].get(str(u)), c) == "trusted" for u in reps)


def signals(d, t, c, admin=False):
    """Everything our lists know about a target: (red, yellow, official, blocklist_entry, open_report)."""
    red, yellow = [], []
    off = official_of(t, c)
    bl = _blocklist_hit(d, t)
    rep = _open_report(d, t["key"], t["kind"])
    if bl:
        red.append("It's on the Costco Cat community blocklist (confirmed by an admin on %s%s)." % (
            _date(bl.get("added", 0)), "; reason: " + ", ".join(REASON_TEXT.get(x, x) for x in bl.get("reasons", [])[:3])
            if bl.get("reasons") else ""))
    if t["kind"] == "address":
        rf = _redflag_for(t)
        if isinstance(rf, dict):
            sym = _clean(rf.get("symbol") or "", 24)
            red.append("We posted a Red Flag Alert about this coin%s on %s." % (
                (" (" + defang(sym) + ")") if sym else "", _date(rf.get("ts", 0))))
    elif t["kind"] == "domain" and not off:
        host = t.get("host") or t["key"]
        if t["key"] in BIG_PLATFORMS or host in BIG_PLATFORMS:
            yellow.append("This is a big public platform. Anyone can post there, so check the exact page, @handle or address instead.")
        else:
            if phish_hit(host, t["key"]):
                red.append("It's on a public phishing and wallet-drainer domain list (about 490,000 known bad sites).")
            L = _lookalike()
            if L is not None:
                try:
                    r = L.lookalike_v2(host)
                except Exception:  # noqa: BLE001
                    r = {}
                for f in (r.get("flags") or [])[:2]:
                    (red if r.get("level") == "high" else yellow).append(defang(f))
                for w in (r.get("warn") or [])[:2]:
                    yellow.append(defang(w))
    elif t["kind"] == "handle" and not off:
        lv = handle_lookalike_level(t["key"], c)
        if lv:
            o, level = lv
            line = "This name looks like a copy of the official account \uFF20%s. Impersonators use names like this." % o
            if level == "strong" or bl:
                red.append(line)
            else:   # L2: look-alike-only weak match is a caution, not LIKELY SCAM
                yellow.append(line + " It could also be a fan or unrelated account, so check carefully.")
    if rep and not bl and (admin or pending_is_public(d, rep, c)):   # M4
        n = len(rep.get("reporters") or [])
        yellow.append("%d member report%s waiting for admin review (not confirmed yet).%s" % (
            n, "" if n == 1 else "s", " (Only admins see this until it's confirmed.)" if admin and not pending_is_public(d, rep, c) else ""))
    return red, yellow, off, bl, rep


def lookup_text(d, t, c, admin=False):
    red, yellow, off, bl, _rep_ = signals(d, t, c, admin=admin)
    head = "\U0001F50E Is it a scam?\n" + show_target(t["kind"], t["key"]) + "\n\n"
    if off:   # M3: official / protected always wins, even over an old blocklist entry
        body = ("\u2705 This is " + off + ".\n\nScammers copy names and links, so always compare every character. "
                "A real website can still list coins or pages made by strangers."
                "\n\nIf you think this official account, site or wallet was hacked, contact an admin right away.")
        verdict = "official"
    elif red:
        body = ("\U0001F6A9 LIKELY SCAM. Do not send money, connect your wallet or sign anything.\n\nWhy:\n"
                + "\n".join("\u2022 " + x for x in red + yellow))
        verdict = "red"
    elif yellow:
        body = ("\u26A0\uFE0F BE CAREFUL. Something about this needs a closer look.\n\n"
                + "\n".join("\u2022 " + x for x in yellow) + "\n\n" + CAVEAT)
        verdict = "yellow"
    else:
        body = ("\U0001F937 Nothing found in our blocklist, Red Flag Alerts, phishing list or look-alike checks.\n\n" + CAVEAT
                + "\n\nIf someone DM'd you first, promised free money or asked you to connect a wallet, treat it as a scam.")
        verdict = "none"
    return head + body + "\n\n" + FOOTER, verdict, bool(off), bl


# ---------- Telegram helpers ----------
def deep_link():
    return "https://t.me/%s?start=%s" % (BOT_USERNAME, KEY)


def _btn(text, data):
    return {"text": text, "callback_data": CALLBACK_PREFIX + data}


def _answer_cb(B, cb, text=None):
    try:
        p = {"callback_query_id": cb.get("id")}
        if text:
            p["text"] = text
        B.act("answerCallbackQuery", "scamdesk_tap", **p)
    except Exception:  # noqa: BLE001
        sys.stderr.write("scam_desk: could not answer tap\n")


def _show(B, cb, text, markup, why):
    """Edit the message the button was on; if that fails, send a new one."""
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
            sys.stderr.write("scam_desk: edit failed, sending new\n")
    uid = (cb.get("from") or {}).get("id")
    return B.send(text, why, chat_id=chat_id if chat_id is not None else uid, reply_markup=markup)


def _dm(B, uid, text, why, markup=None):
    try:
        return B.send(text, why, chat_id=int(uid), reply_markup=markup)
    except Exception as e:  # noqa: BLE001 - member blocked the bot or never opened it
        B.log("scamdesk_dm_failed", error=type(e).__name__)
        return None


def _wait(B, uid):
    """This member's next DM comes to the desk (replaces any other tool's pending prompt)."""
    try:
        import guided_tools
        guided_tools.end_prompts(B, uid)
    except Exception:  # noqa: BLE001
        sys.stderr.write("scam_desk: could not clear other prompts\n")
    import dm_waiting
    dm_waiting.set_waiting(uid, KEY, WAIT_SECONDS)


def _unwait(uid):
    try:
        import dm_waiting
        if dm_waiting.current(uid) == KEY:
            dm_waiting.clear(uid)
    except Exception:  # noqa: BLE001
        sys.stderr.write("scam_desk: could not clear prompt\n")


def _too_fast(uid, data):
    now = time.monotonic()
    with _lock:
        last = _last_tap.get(uid)
        _last_tap[uid] = (data, now)
        if len(_last_tap) > 5000:
            _last_tap.clear()
    return bool(last and last[0] == data and now - last[1] < TAP_GAP_SECONDS)


def _lookup_limited(uid, c):
    """None if this lookup may run, else the text to show."""
    now = time.monotonic()
    with _lock:
        hist = [x for x in _lookups.get(uid, []) if now - x < 3600]
        if hist and now - hist[-1] < c["lookup_gap_seconds"]:
            return "\u23F3 One check every few seconds, please. Try again in a moment."
        if len(hist) >= c["lookups_per_hour"]:
            return "\u23F3 You've hit the hourly check limit. Please try again later."
        hist.append(now)
        _lookups[uid] = hist
        if len(_lookups) > 20000:
            _lookups.clear()
    return None


def _secret(rest):
    s = str(rest or "").strip()
    if not s:
        return False
    try:
        import dm_secret_guard
        if dm_secret_guard._strict_secret(s):
            return True
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("scam_desk strict secret check failed: %s\n" % type(e).__name__)
    try:
        import guided_tools
        return bool(guided_tools._secret(s))
    except Exception:  # noqa: BLE001
        return len(s.split()) >= 12 or len(s) >= 64


_pasted_secret = _secret

SECRET_WARNING = ("\U0001F6D1 STOP. That looks like a seed phrase or private key. I deleted it if I could. Never share it "  # noqa: S105  # nosec B105 - warning text
                  "with anyone, not even a bot. The Scam Report Desk NEVER needs it. If you pasted it anywhere, move your "
                  "funds to a new wallet now.")


def run_secret_refusal(B, msg, private):
    try:
        import guided_base as GB
        GB.delete(B, msg, private, "scamdesk_secret_paste")
        GB.send(B, msg, SECRET_WARNING, private, "scamdesk_secret_warning")
    except Exception as e:  # noqa: BLE001
        B.log("scamdesk_error", error=type(e).__name__)
    B.log("scamdesk_secret_refused", private=private)
    return True


# ---------- screens ----------
def home_screen(d, admin):
    pend = sum(1 for r in d["reports"].values() if r.get("status") in OPEN)
    nbl = len(d.get("blocklist") or {})
    text = (ICON + " " + NAME + "\n\n"
            "Spotted a scam? Report it here and admins will review it. Approved reports go on our community blocklist, "
            "so everyone can check before they click, send or buy.\n\n"
            "\U0001F50E Check an address, link or @handle any time: /isitscam\n"
            "\U0001F9F1 Community blocklist: %d confirmed\n\n" % nbl + FOOTER)
    rows = [[_btn("\U0001F6A8 Report a scam", "rep"), _btn("\U0001F50E Is it a scam?", "chk")],
            [_btn("\U0001F4CB My reports", "mine"), _btn("\U0001F9F1 Latest confirmed", "list")],
            [_btn("\u2753 How it works", "how")]]
    if admin:
        rows.append([_btn("\U0001F6E1\uFE0F Review queue (%d)" % pend, "q")])
    return text, {"inline_keyboard": rows}


def how_screen():
    text = ("\u2753 How the Scam Report Desk works\n\n"
            "1\uFE0F\u20E3 Tap Report a scam and pick what it is: wallet, token contract, website or @handle.\n"
            "2\uFE0F\u20E3 Send it, pick a reason, and add a short note if you like.\n"
            "3\uFE0F\u20E3 Admins review every report. Approved ones join the community blocklist, and I'll let you know.\n\n"
            "\U0001F50E /isitscam checks our blocklist, our Red Flag Alerts, a big public phishing-site list and "
            "look-alike names. If nothing shows up, that is NOT proof it's safe.\n\n"
            "\U0001F512 Privacy: I only keep your Telegram user number with a report, never your name. Admins never see "
            "who you are from here.\n"
            "\U0001F6AB I will never ask for your seed phrase, private key or password. Anyone who does is a scammer.\n\n"
            "Fair use: a few reports a day, and repeated junk reports can get reporting switched off for an account.")
    return text, {"inline_keyboard": [[_btn("\u2B05\uFE0F Back", "home")]]}


def type_screen():
    text = ICON + " Report a scam\n\nWhat are you reporting?"
    kb = [[_btn(TYPES["w"][1], "t:w"), _btn(TYPES["c"][1], "t:c")],
          [_btn(TYPES["u"][1], "t:u"), _btn(TYPES["h"][1], "t:h")],
          [_btn("\u274C Cancel", "x")]]
    return text, {"inline_keyboard": kb}


TARGET_PROMPT = {
    "w": "Send the scammer's wallet address (Solana or 0x), or an explorer link to it.",
    "c": "Send the token's contract address (Solana or 0x), or a Solscan / DexScreener link to it.",
    "u": "Send the website link or just its name, e.g. fake-site.com. I won't open it.",
    "h": "Send the @handle (Telegram or X), e.g. @fake_support, or a t.me / x.com link to it.",
}


def reason_screen(t):
    text = ("\U0001F4DD Reporting: " + show_target(t["kind"], t["key"]) + "\n\nWhat kind of scam is it? Tap one.")
    kb, row = [], []
    for code, label in REASONS:
        row.append(_btn(label, "r:" + code))
        if len(row) == 2:
            kb.append(row)
            row = []
    if row:
        kb.append(row)
    kb.append([_btn("\u274C Cancel", "x")])
    return text, {"inline_keyboard": kb}


def note_prompt(c):
    return ("\u270D\uFE0F Add a short note (optional, up to %d characters): what happened and where you saw it. "
            "A transaction link helps.\n\n\U0001F6AB Never include your seed phrase, private key or password." % c["note_max_chars"])


def confirm_screen(dr):
    text = ("\U0001F4E8 Ready to send?\n\n"
            "Type: " + TYPES.get(dr.get("sub"), ("", "Report"))[1] + "\n"
            "Target: " + show_target(dr["kind"], dr["key"]) + "\n"
            "Reason: " + REASON_TEXT.get(dr.get("reason"), "Something else") + "\n"
            "Note: " + (defang(dr.get("note")) if dr.get("note") else "(none)") + "\n\n"
            "Only your Telegram user number is stored with the report, never your name.")
    kb = [[_btn("\u2705 Send report", "sub"), _btn("\u274C Cancel", "x")]]
    return text, {"inline_keyboard": kb}


def mine_screen(d, uid):
    mine = [r for r in d["reports"].values() if uid in (r.get("reporters") or [])]
    mine.sort(key=lambda r: r.get("created", 0), reverse=True)
    if not mine:
        text = "\U0001F4CB My reports\n\nYou haven't reported anything yet."
    else:
        lines = ["\U0001F4CB My reports (latest %d)" % min(10, len(mine)), ""]
        for r in mine[:10]:
            lines.append("#%s %s\n   %s" % (r["id"], show_target(r["kind"], r["key"]), STATUS_ICON.get(r.get("status"), "")))
        text = "\n".join(lines)
    return text, {"inline_keyboard": [[_btn("\u2B05\uFE0F Back", "home")]]}


def list_screen(d):
    bl = sorted((d.get("blocklist") or {}).values(), key=lambda e: e.get("added", 0), reverse=True)
    if not bl:
        text = "\U0001F9F1 Community blocklist\n\nNothing confirmed yet."
    else:
        lines = ["\U0001F9F1 Latest confirmed scams (%d of %d)" % (min(10, len(bl)), len(bl)), ""]
        for e in bl[:10]:
            lines.append("\u2022 %s\n   %s, %s" % (show_target(e["kind"], e["key"]),
                                                    REASON_TEXT.get((e.get("reasons") or ["oth"])[0], "Scam"), _date(e.get("added", 0))))
        lines += ["", "Check anything else with /isitscam."]
        text = "\n".join(lines)
    return text, {"inline_keyboard": [[_btn("\u2B05\uFE0F Back", "home")]]}


def _queue(d, c=None):
    """Pending reports first (most reported, then most trusted first reporter, then oldest), then reports waiting for
    more info from the reporter (M1), so admins can always reach and decide them."""
    pend = [r for r in d["reports"].values() if r.get("status") == "pending"]
    waiting = [r for r in d["reports"].values() if r.get("status") == "needs_info"]
    order = {"trusted": 0, "normal": 1, "new": 2, "low": 3, "blocked": 4}

    def k(r):
        first = (r.get("reporters") or [0])[0]
        return (-len(r.get("reporters") or []), order.get(trust(d["rep"].get(str(first)), c), 2), r.get("created", 0))
    pend.sort(key=k)
    waiting.sort(key=lambda r: float(r.get("info_asked", r.get("updated", 0))))
    return pend + waiting


def queue_screen(d, c, after=None):
    q_all = _queue(d, c)
    q = q_all
    total = len(q)
    waiting_info = sum(1 for r in q if r.get("status") == "needs_info")
    if after is not None and q:   # M2: the first report AFTER this one in queue order, wrapping to the start
        ids = [r["id"] for r in q]
        if after in ids:
            i = ids.index(after)
            q = q[i + 1:] + q[:i + 1]
    if not q:
        text = "\U0001F6E1\uFE0F Review queue\n\nNothing waiting. \U0001F389"
        return text, {"inline_keyboard": [[_btn("\U0001F504 Refresh", "q"), _btn("\U0001F3E0 Home", "home")]]}
    r = q[0]
    t = {"kind": r["kind"], "key": r["key"], "host": r.get("host")}
    red, yellow, off, _bl, _op = signals(d, t, c)
    reps = r.get("reporters") or []
    first = d["rep"].get(str(reps[0])) or {} if reps else {}
    trusted = sum(1 for u in reps if trust(d["rep"].get(str(u)), c) == "trusted")
    why = "; ".join(REASON_TEXT.get(x, x) for x in r.get("reasons", [])) or "-"
    pos = [x["id"] for x in q_all].index(r["id"]) + 1
    lines = ["\U0001F6E1\uFE0F Review queue: %d waiting%s (showing %d of %d)" % (
                 total, " (%d waiting for more info)" % waiting_info if waiting_info else "", pos, total), "",
             "Report #%s \u00B7 %s" % (r["id"], TYPES.get(r.get("sub"), ("", "Report"))[1]),
             "Target: " + show_target(r["kind"], r["key"]),
             "Reported by %d member%s (%d trusted)" % (len(reps), "" if len(reps) == 1 else "s", trusted),
             "First reporter: \u2705 %d approved / \u274C %d rejected, %s" % (
                 first.get("ok", 0), first.get("rej", 0), TRUST_LABEL.get(trust(first, c), "")),
             "First reported: " + _date(r.get("created", 0)),
             "Why: " + why]
    if r.get("status") == "needs_info":
        lines.append("\u2753 Waiting for more info from the reporter since %s. You can still approve or reject it." %
                     _date(r.get("info_asked", r.get("updated", 0))))
    elif r.get("info_timed_out"):
        lines.append("\u2753 More info was asked for, but no reply came in time, so it's back in the queue.")
    prot = _protected_reason({"kind": r["kind"], "key": r["key"], "host": r.get("host")}, c)
    if prot and not off:
        lines.append("\U0001F6AB " + prot + " It can't be approved onto the blocklist.")
    notes = r.get("notes") or []
    if notes:
        lines.append("Notes:")
        for n in notes[-4:]:
            lines.append("\u2022 " + defang(n.get("text", "")))
    lines += ["", "Auto-checks:"]
    if off:
        lines.append("\u2705 This is " + off + ". Reject unless it was hacked.")
    for x in red:
        lines.append("\U0001F6A9 " + x)
    other_yellow = [y for y in yellow if "waiting for admin review" not in y]
    for x in other_yellow:
        lines.append("\u26A0\uFE0F " + x)
    if not off and not red and not other_yellow:
        lines.append("\u2022 Nothing in our lists yet. Judge by the notes.")
    rid = str(r["id"])
    row2 = []
    if r.get("status") != "needs_info":
        row2.append(_btn("\u2753 Need more info", "mi:" + rid))
    if total > 1:
        row2.append(_btn("\u23ED\uFE0F Next", "nx:" + rid))
    kb = [[_btn("\u2705 Approve", "ap:" + rid), _btn("\u274C Reject", "rj:" + rid)]]
    if row2:
        kb.append(row2)
    if len(reps) <= 1:   # L3: with several reporters we can't tell who sent the junk
        kb.append([_btn("\U0001F6AB Reject + block reporter", "bk:" + rid)])
    else:
        lines += ["", "Several members reported this, so \"Reject + block reporter\" is hidden (it could block an honest "
                  "reporter)."]
    kb.append([_btn("\U0001F3E0 Home", "home")])
    return "\n".join(lines), {"inline_keyboard": kb}


# ---------- user form state ----------
def _user(d, uid):
    u = d["users"].setdefault(str(uid), {})
    u["at"] = time.time()
    return u


def _set_step(uid, step, draft=None, keep_draft=False):
    def f(d):
        u = _user(d, uid)
        u["step"] = step
        u["exp"] = time.time() + FORM_SECONDS
        if not keep_draft:
            u["draft"] = draft or {}
        elif draft:
            u.setdefault("draft", {}).update(draft)
        return dict(u)
    return _tx(f)


def _clear_form(uid):
    def f(d):
        u = _user(d, uid)
        u.pop("step", None)
        u.pop("draft", None)
        u.pop("exp", None)
    _tx(f)
    _unwait(uid)


def _form(d, uid):
    u = d["users"].get(str(uid)) or {}
    if not u.get("step") or float(u.get("exp", 0)) < time.time():
        return None, {}
    return u.get("step"), dict(u.get("draft") or {})


# ---------- actions ----------
def _clear_last(uid):
    def f(d):
        (d["users"].get(str(uid)) or {}).pop("last", None)
    try:
        _tx(f)
    except StateUnavailable:
        pass


def _protected_reason(t, c):
    """M3/L1: text if this target must never go on the blocklist, else None."""
    off = official_of(t, c)
    if off:
        return "This is " + off + "."
    if t.get("kind") == "domain" and (t["key"] in BIG_PLATFORMS or (t.get("host") or "") in BIG_PLATFORMS):
        return "This is a big public platform, not one scammer."
    if is_bare_shared_root(t):
        return "This is a shared hosting service that many unrelated sites use, not one scammer."
    return None


def do_lookup(B, uid, raw, admin):
    c = cfg()
    t = parse_target(raw)
    if "error" in t:
        return "\U0001F914 " + t["error"], {"inline_keyboard": [[_btn("\U0001F50E Try again", "chk"), _btn("\U0001F3E0 Home", "home")]]}
    lim = _lookup_limited(uid, c)
    if lim:
        return lim, {"inline_keyboard": [[_btn("\U0001F3E0 Home", "home")]]}
    d = _read()
    text, verdict, off, bl = lookup_text(d, t, c, admin=admin)
    if _DEX_LINK_RE.match(str(raw or "").strip()):   # L13
        text += ("\n\n\u2139\uFE0F DexScreener links can point to a trading pair, not the token itself. To check the "
                 "token, send its contract address.")

    def f(dd):
        u = _user(dd, uid)
        u["last"] = {"kind": t["kind"], "key": t["key"], "host": t.get("host"), "t": time.time()}
    try:
        _tx(f)
    except StateUnavailable:
        pass   # L6: lookups still work while the state file is broken; nothing is written
    rows = []
    if not off and not bl:
        rows.append(_btn("\U0001F6A8 Report this", "rl"))
    rows.append(_btn("\U0001F50E Check another", "chk"))
    kb = [rows, [_btn("\U0001F3E0 Home", "home")]]
    if admin and bl:
        kb.insert(1, [_btn("\U0001F5D1\uFE0F Remove from blocklist", "rm:%s" % bl.get("id", 0))])
    B.log("scamdesk_lookup", user_id=uid, kind=t["kind"], verdict=verdict)
    return text, {"inline_keyboard": kb}


def _check_reportable(t, c, d):
    """None if this target can be reported, else the reason text."""
    off = official_of(t, c)
    if off:
        return ("\u2705 That's " + off + ", so it can't be reported here. If you think an official account, site or "
                "wallet was hacked, tell an admin right away.")
    if t["kind"] == "domain" and (t["key"] in BIG_PLATFORMS or (t.get("host") or "") in BIG_PLATFORMS):
        return ("That's a big public platform, not one scammer. Report the exact @handle, wallet or token address "
                "instead.")
    if is_bare_shared_root(t):   # L1
        return ("That's a shared hosting service that many unrelated sites use, not one scammer. Send the full site "
                "address instead, e.g. the part before it: fake-claim." + t["key"])
    if _blocklist_hit(d, t):
        return "\U0001F9F1 That's already on the community blocklist, so no need to report it again. Thanks for watching out!"
    return None


def submit(B, uid, dr, admin=False):
    """Create or join a report. Returns (text, created_new, report_id)."""
    c = cfg()
    now = time.time()

    def f(d):
        rp = _rep(d, uid)
        tr = trust(rp, c)
        if tr == "blocked":
            return "\U0001F6AB Reporting is switched off for your account. You can still use /isitscam.", False, None
        t = {"kind": dr["kind"], "key": dr["key"], "host": dr.get("host")}
        why = _check_reportable(t, c, d)
        if why:
            return why, False, None
        sent = [x for x in rp.get("sent", []) if now - x < 86400]
        if sent and now - sent[-1] < c["min_seconds_between_reports"] and not admin:
            return "\u23F3 Please wait a minute between reports.", False, None
        limit = {"trusted": c["trusted_reports_per_day"], "low": c["low_trust_reports_per_day"]}.get(tr, c["max_reports_per_day"])
        if len(sent) >= limit and not admin:
            return "\u23F3 You've reached today's report limit (%d). Thanks for helping! Try again tomorrow." % limit, False, None
        note = _clean(dr.get("note") or "", c["note_max_chars"])
        ex = _open_report(d, dr["key"], dr["kind"])
        if ex is not None:
            if uid in ex.get("reporters", []):
                return "\U0001F44D You already reported this one (#%s). Admins will look at it soon." % ex["id"], False, ex["id"]
            ex.setdefault("reporters", []).append(uid)
            if dr.get("reason") and dr["reason"] not in ex.get("reasons", []):
                ex.setdefault("reasons", []).append(dr["reason"])
            if note:
                ex.setdefault("notes", []).append({"by": uid, "t": now, "text": note})
                ex["notes"] = ex["notes"][-10:]
            if ex.get("status") == "needs_info":   # M1: a new report with details answers the admins' question
                if note:
                    ex["status"] = "pending"
                    ex.pop("info_timed_out", None)   # N4
                ex["updated"] = now
            else:
                ex["updated"] = now
            rp["sent"] = sent + [now]
            n = len(ex["reporters"])
            msg = ("\u2705 Thanks! %d other member%s already reported this, so I added your report to #%s. "
                   "Admins will review it." % (n - 1, "" if n - 1 == 1 else "s", ex["id"]))
            if ex.get("status") == "needs_info":
                msg += "\n\n\u2753 Admins asked for more info about this one. Tap Add info if you can help."
            return msg, False, ex["id"]
        pending = sum(1 for r in d["reports"].values() if r.get("status") in OPEN)
        if pending >= c["max_pending"]:
            return "\u23F3 The review queue is full right now. Please try again later.", False, None
        cap = {"new": c.get("new_reporter_pending_cap", 50), "low": c.get("low_trust_pending_cap", 10)}.get(tr)
        if cap is not None and not admin:   # L11: fresh or low-trust accounts can't fill the whole queue
            mine = sum(1 for r in d["reports"].values() if r.get("status") in OPEN
                       and trust(d["rep"].get(str((r.get("reporters") or [0])[0])), c) in ("new", "low"))
            if mine >= int(cap):
                return ("\u23F3 The review queue has a lot of reports from new reporters right now. Please try again "
                        "later."), False, None
        rid = int(d.get("next_id", 1))
        d["next_id"] = rid + 1
        d["reports"][str(rid)] = {
            "id": rid, "kind": dr["kind"], "sub": dr.get("sub"), "key": dr["key"], "host": dr.get("host"),
            "reasons": [dr.get("reason") or "oth"], "notes": [{"by": uid, "t": now, "text": note}] if note else [],
            "reporters": [uid], "status": "pending", "created": now, "updated": now,
        }
        rp["sent"] = sent + [now]
        return ("\u2705 Report #%d sent. Thank you! Admins will review it, and I'll message you when it's decided.\n\n"
                "Until then, don't interact with it, and warn friends to check with /isitscam." % rid), True, rid
    return _tx(f)


def notify_admins(B, reporter_uid):
    c = cfg()
    if not c["notify_admins"]:
        return
    now = time.time()

    def f(d):
        last = float(d["meta"].get("last_notify", 0))
        if now - last < c["notify_gap_seconds"]:
            return None
        d["meta"]["last_notify"] = now
        return len(_queue(d, c))
    n = _tx(f)
    if not n:
        return
    try:
        ids = list(B.admin_ids()) if hasattr(B, "admin_ids") else []
    except Exception:  # noqa: BLE001
        ids = []
    kb = {"inline_keyboard": [[_btn("\U0001F6E1\uFE0F Open review queue", "q")]]}
    for aid in ids[:30]:
        if aid == reporter_uid or not isinstance(aid, int) or aid <= 0:
            continue
        _dm(B, aid, "\U0001F6E1\uFE0F New scam report waiting. %d in the review queue." % n, "scamdesk:notify_admin", kb)


def decide(B, admin_uid, rid, action):
    """Admin decision. action: ap | rj | mi | bk. Returns (toast, reporters_to_notify, report_copy)."""
    now = time.time()

    def f(d):
        r = d["reports"].get(str(rid))
        if not r:
            return "That report no longer exists.", [], None
        if r.get("status") not in ("pending", "needs_info"):
            return "Already handled (%s)." % r.get("status"), [], None
        reps = list(r.get("reporters") or [])
        if action == "ap":
            prot = _protected_reason({"kind": r["kind"], "key": r["key"], "host": r.get("host")}, cfg())
            if prot:   # M3: protected items are never blocklisted
                return "Not approved: " + prot + " Reject it instead.", [], None
            old = d["blocklist"].get(r["key"])
            if isinstance(old, dict) and old.get("kind") and old.get("kind") != r["kind"]:   # L4
                return "Not approved: a different kind of entry already uses this name on the blocklist.", [], None
            r["status"] = "approved"
            d["blocklist"][r["key"]] = {"id": r["id"], "kind": r["kind"], "sub": r.get("sub"), "key": r["key"],
                                        "reasons": list(r.get("reasons") or []), "added": now, "by": admin_uid,
                                        "reports": len(reps)}
            # M5: full credit to the first reporter, and to joiners who added a note; silent joiners get none
            noted = {n.get("by") for n in (r.get("notes") or []) if isinstance(n, dict)}
            for i, u in enumerate(reps):
                if i == 0 or u in noted:
                    _rep(d, u)["ok"] += 1
            toast = "Approved and added to the blocklist"
            if admin_uid in reps:   # L14
                r["self_approved"] = True
                toast = "Approved (you reported this one yourself)"
        elif action in ("rj", "bk"):
            if action == "bk" and len(reps) > 1:   # L3
                return "Several members reported this, so nobody was blocked. Use Reject instead.", [], None
            r["status"] = "rejected"
            for u in reps:
                _rep(d, u)["rej"] += 1
            toast = "Rejected"
            if action == "bk" and reps:
                _rep(d, reps[0])["blocked"] = True
                toast = "Rejected, and the reporter can no longer report"
        elif action == "mi":
            if r.get("status") == "needs_info":   # L9
                return "Already asked for more info. Waiting for the reporter.", [], None
            r["status"] = "needs_info"
            r["info_asked"] = now
            r.pop("info_timed_out", None)   # N4
            toast = "Asked the reporter for more info"
        else:
            return "Unknown action.", [], None
        r["decided_by"] = admin_uid
        r["updated"] = now
        return toast, reps, dict(r)
    return _tx(f)


def _notify_reporters(B, action, reps, r):
    tgt = show_target(r["kind"], r["key"])
    for u in reps:
        if action == "ap":
            _dm(B, u, "\u2705 Your scam report #%s (%s) was approved and added to the community blocklist. Thank you for "
                "protecting the community! \U0001F408" % (r["id"], tgt), "scamdesk:notify_approved")
        elif action in ("rj", "bk"):
            _dm(B, u, "Thanks for your report #%s (%s). An admin reviewed it and didn't add it to the blocklist, usually "
                "because there wasn't enough evidence. That doesn't mean it's safe, so stay careful." % (r["id"], tgt),
                "scamdesk:notify_rejected")
        elif action == "mi":
            kb = {"inline_keyboard": [[_btn("\u2795 Add info", "info:%s" % r["id"])]]}
            _dm(B, u, "\u2753 An admin needs a bit more info about your report #%s (%s). Tap below and tell us where you "
                "saw it and what happened. A transaction link helps.\n\n\U0001F6AB Never send your seed phrase or private "
                "key. Admins will never ask for it." % (r["id"], tgt), "scamdesk:notify_more_info", kb)


def add_info(uid, rid, text, c):
    note = _clean(text, c["note_max_chars"])
    now = time.time()

    def f(d):
        r = d["reports"].get(str(rid))
        if not r or uid not in (r.get("reporters") or []) or r.get("status") != "needs_info":
            return False
        if note:
            r.setdefault("notes", []).append({"by": uid, "t": now, "text": note})
            r["notes"] = r["notes"][-10:]
        r["status"] = "pending"
        r.pop("info_timed_out", None)   # N4
        r["updated"] = now
        return True
    return _tx(f)


def remove_block(rid):
    def f(d):
        for k, e in list(d["blocklist"].items()):
            if str(e.get("id")) == str(rid):
                d["blocklist"].pop(k, None)
                return True
        return False
    return _tx(f)


# ---------- entry points ----------
def _cmd_of(msg):
    text = str(msg.get("text") or msg.get("caption") or "").strip()
    if not text.startswith("/"):
        return None
    m = _CMD_RE.match(text)
    return m.group(1).lower() if m else None


def run(B, msg, rest, private):
    """/scamdesk /reportscam /isitscam /scamqueue, /start scamdesk, the menu button, or the answer to a desk prompt."""
    frm = msg.get("from") or {}
    if not allowed(B, frm):
        return False
    rest = str(rest or "").strip()
    if rest and _secret(rest):
        return run_secret_refusal(B, msg, private)
    if not private:
        markup = {"inline_keyboard": [[{"text": ICON + " Open the Scam Report Desk", "url": deep_link()}]]}
        try:
            import guided_base as GB
            GB.send(B, msg, ICON + " Reports and checks happen in a private chat with me. Tap below.", False,
                    "command:/scamdesk:group", markup=markup)
        except Exception as e:  # noqa: BLE001
            B.log("scamdesk_error", error=type(e).__name__)
        return True
    uid = frm.get("id")
    if not uid:
        return False
    chat_id = (msg.get("chat") or {}).get("id") or uid
    admin = _is_admin(B, frm)
    cmd = _cmd_of(msg)
    try:
        if cmd is None:
            return _answer(B, msg, uid, chat_id, rest, admin)
        if cmd == "isitscam":
            if rest:
                text, kb = do_lookup(B, uid, rest, admin)
                B.send(text, "private:/isitscam", chat_id=chat_id, reply_markup=kb)
                return True
            _set_step(uid, "check")
            _wait(B, uid)
            B.send("\U0001F50E Send the wallet or token address, website link or @handle you want to check. "
                   "I won't open links.\n\n(/cancel to stop)", "private:/isitscam:prompt", chat_id=chat_id,
                   reply_markup={"inline_keyboard": [[_btn("\u274C Cancel", "x")]]})
            return True
        if cmd == "reportscam":
            if rest:
                return _got_target(B, uid, chat_id, rest, {})
            text, kb = type_screen()
            B.send(text, "private:/reportscam", chat_id=chat_id, reply_markup=kb)
            return True
        if cmd == "scamqueue" and not admin:
            B.send("\U0001F6E1\uFE0F The review queue is for admins only. You can report a scam with /reportscam or check "
                   "something with /isitscam.", "private:/scamqueue:denied", chat_id=chat_id)
            return True
        if cmd == "scamqueue" and admin:
            text, kb = queue_screen(_read(), cfg())
            B.send(text, "private:/scamqueue", chat_id=chat_id, reply_markup=kb)
            return True
        text, kb = home_screen(_read(), admin)
        B.send(text, "private:/scamdesk", chat_id=chat_id, reply_markup=kb)
        return True
    except StateUnavailable:
        B.log("scamdesk_state_unavailable")
        alert_state_broken(B)
        B.send("\u26A0\uFE0F The Scam Report Desk can't save right now. Please try again later.", "private:scamdesk:state",
               chat_id=chat_id)
        return True
    except Exception as e:  # noqa: BLE001
        B.log("scamdesk_error", error=type(e).__name__)
        B.send("\u26A0\uFE0F Something went wrong. Please try /scamdesk again.", "private:scamdesk:error", chat_id=chat_id)
        return True


def _got_target(B, uid, chat_id, raw, draft):
    c = cfg()
    t = parse_target(raw)
    if "error" in t:
        tries = int(draft.get("tries", 0)) + 1
        if tries >= 3:
            _clear_form(uid)
            B.send("\U0001F914 " + t["error"] + "\n\nLet's stop here. Tap /scamdesk to start again.", "private:scamdesk:bad_target",
                   chat_id=chat_id)
            return True
        _set_step(uid, "target", {"tries": tries}, keep_draft=True)
        _wait(B, uid)
        B.send("\U0001F914 " + t["error"] + "\n\n(/cancel to stop)", "private:scamdesk:bad_target", chat_id=chat_id,
               reply_markup={"inline_keyboard": [[_btn("\u274C Cancel", "x")]]})
        return True
    why = _check_reportable(t, c, _read())
    if why:
        _clear_form(uid)
        B.send(why, "private:scamdesk:not_reportable", chat_id=chat_id,
               reply_markup={"inline_keyboard": [[_btn("\U0001F3E0 Home", "home")]]})
        return True
    sub = draft.get("sub")
    if t["kind"] == "domain":
        sub = "u"
    elif t["kind"] == "handle":
        sub = "h"
    elif sub not in ("w", "c"):
        sub = "w"
    dr = {"kind": t["kind"], "key": t["key"], "host": t.get("host"), "sub": sub}
    _set_step(uid, "reason", dr)
    _unwait(uid)
    text, kb = reason_screen(t)
    B.send(text, "private:scamdesk:reason", chat_id=chat_id, reply_markup=kb)
    return True


def _waiting_for_desk(uid):
    try:
        import dm_waiting
        if dm_waiting.current(uid) == KEY:
            return True
        # guided_tools.take() consumes the prompt just before it hands the answer to run(), so the prompt this
        # request consumed also counts (it is forgotten by end_take() when the request finishes).
        with dm_waiting._lock:
            taken = dm_waiting._taken.get(int(uid))
        return bool(taken and taken[0] == KEY and taken[1] > dm_waiting.CLOCK())
    except Exception:  # noqa: BLE001
        return False


def alert_state_broken(B):
    """L6: tell admins privately (at most once an hour) that the desk state file is unreadable and writes are paused."""
    now = time.time()
    if now - _broken.get("alerted", 0) < 3600:
        return
    _broken["alerted"] = now
    try:
        ids = list(B.admin_ids()) if hasattr(B, "admin_ids") else []
    except Exception:  # noqa: BLE001
        ids = []
    for aid in ids[:30]:
        if isinstance(aid, int) and aid > 0:
            _dm(B, aid, "⚠️ Scam Report Desk: its saved data file (data/scam_desk.json) can't be read and there is "
                "no good backup, so saving is paused to protect the blocklist. A copy was kept as "
                "data/scam_desk.json.corrupt-*. Please ask Kepler to restore it.", "scamdesk:state_broken")


def clear_form_if_prompt_gone(uid):
    """L8: if the desk's form is still stored but the desk is no longer this member's pending prompt (/cancel, or
    another tool's prompt replaced it), drop the form."""
    step, _dr = _form(_read(), uid)
    if step and not _waiting_for_desk(uid):
        _clear_form(uid)
        return True
    return False


def _answer(B, msg, uid, chat_id, text, admin):
    d = _read()
    step, dr = _form(d, uid)
    c = cfg()
    if step and (not _waiting_for_desk(uid) or not str(text or "").strip()):   # L8
        stale = not _waiting_for_desk(uid)
        if stale:
            _clear_form(uid)
        if stale and not str(text or "").strip():   # N2: the /tools menu button (RUN_ON_OPEN) opens the desk
            out, kb = home_screen(_read(), admin)
            B.send(out, "private:scamdesk:home", chat_id=chat_id, reply_markup=kb)
            return True
        return False
    if step == "check":
        _clear_form(uid)
        out, kb = do_lookup(B, uid, text, admin)
        B.send(out, "private:scamdesk:lookup", chat_id=chat_id, reply_markup=kb)
        return True
    if step == "target":
        return _got_target(B, uid, chat_id, text, dr)
    if step == "note":
        dr["note"] = _clean(text, c["note_max_chars"])
        _set_step(uid, "confirm", dr)
        _unwait(uid)
        out, kb = confirm_screen(dr)
        if len(_clean(text, 100000)) > c["note_max_chars"]:
            out = "(Your note was shortened to %d characters.)\n\n" % c["note_max_chars"] + out
        B.send(out, "private:scamdesk:confirm", chat_id=chat_id, reply_markup=kb)
        return True
    if step == "info":
        ok = add_info(uid, dr.get("rid"), text, c)
        _clear_form(uid)
        B.send("\u2705 Thanks! I added your info to report #%s and sent it back to the admins." % dr.get("rid") if ok else
               "That report isn't waiting for info anymore. Thanks anyway!", "private:scamdesk:info", chat_id=chat_id)
        if ok:
            notify_admins(B, uid)
        return True
    out, kb = home_screen(d, admin)
    B.send(out, "private:scamdesk:home", chat_id=chat_id, reply_markup=kb)
    return True


def on_callback(B, cb):
    data = str(cb.get("data") or "")
    frm = cb.get("from") or {}
    uid = frm.get("id")
    m = _CB_RE.match(data)
    if not m or not uid:
        _answer_cb(B, cb, "That button has expired. Type /scamdesk.")
        return True
    if not allowed(B, frm):
        _answer_cb(B, cb, "The Scam Report Desk is switched off right now.")
        return True
    msg = cb.get("message") or {}
    if (msg.get("chat") or {}).get("type") != "private":
        try:
            B.act("answerCallbackQuery", "scamdesk_open_private", callback_query_id=cb.get("id"), url=deep_link())
        except Exception:  # noqa: BLE001
            sys.stderr.write("scam_desk: could not answer tap\n")
        return True
    if _too_fast(uid, data):
        _answer_cb(B, cb)
        return True
    try:
        return _handle(B, cb, m, uid, frm)
    except StateUnavailable:
        B.log("scamdesk_state_unavailable")
        alert_state_broken(B)
        _answer_cb(B, cb, "The Scam Report Desk can't save right now. Please try again later.")
        return True
    except Exception as e:  # noqa: BLE001
        B.log("scamdesk_error", error=type(e).__name__)
        _answer_cb(B, cb, "Something went wrong. Please try /scamdesk again.")
        return True


def _handle(B, cb, m, uid, frm):
    act = m.group(4) or m.group(1)
    admin = _is_admin(B, frm)
    c = cfg()
    if act == "home":
        _answer_cb(B, cb)
        text, kb = home_screen(_read(), admin)
        _show(B, cb, text, kb, "scamdesk:home")
        return True
    if act == "how":
        _answer_cb(B, cb)
        text, kb = how_screen()
        _show(B, cb, text, kb, "scamdesk:how")
        return True
    if act == "mine":
        _answer_cb(B, cb)
        text, kb = mine_screen(_read(), uid)
        _show(B, cb, text, kb, "scamdesk:mine")
        return True
    if act == "list":
        _answer_cb(B, cb)
        text, kb = list_screen(_read())
        _show(B, cb, text, kb, "scamdesk:list")
        return True
    if act == "x":
        _clear_form(uid)
        _answer_cb(B, cb, "Cancelled")
        text, kb = home_screen(_read(), admin)
        _show(B, cb, text, kb, "scamdesk:cancel")
        return True
    if act == "chk":
        _set_step(uid, "check")
        _wait(B, uid)
        _answer_cb(B, cb)
        _show(B, cb, "\U0001F50E Send the wallet or token address, website link or @handle you want to check. "
              "I won't open links.\n\n(/cancel to stop)", {"inline_keyboard": [[_btn("\u274C Cancel", "x")]]}, "scamdesk:check")
        return True
    if act == "rep":
        _answer_cb(B, cb)
        text, kb = type_screen()
        _show(B, cb, text, kb, "scamdesk:type")
        return True
    if act.startswith("t:"):
        sub = m.group(2)
        _set_step(uid, "target", {"sub": sub})
        _wait(B, uid)
        _answer_cb(B, cb)
        _show(B, cb, "\U0001F4DD " + TARGET_PROMPT[sub] + "\n\n\U0001F6AB Never send your seed phrase or private key.\n\n(/cancel to stop)",
              {"inline_keyboard": [[_btn("\u274C Cancel", "x")]]}, "scamdesk:target")
        return True
    if act == "rl":
        d = _read()
        last = (d["users"].get(str(uid)) or {}).get("last")
        if last:
            _clear_last(uid)   # L10: forget the lookup as soon as it's used
        if not last:
            _answer_cb(B, cb, "Check something first with /isitscam.")
            return True
        why = _check_reportable(last, c, d)
        if why:
            _answer_cb(B, cb)
            _show(B, cb, why, {"inline_keyboard": [[_btn("\U0001F3E0 Home", "home")]]}, "scamdesk:not_reportable")
            return True
        sub = "u" if last["kind"] == "domain" else "h" if last["kind"] == "handle" else "w"
        _set_step(uid, "reason", dict(last, sub=sub))
        _answer_cb(B, cb)
        text, kb = reason_screen(last)
        _show(B, cb, text, kb, "scamdesk:reason")
        return True
    if act.startswith("r:"):
        code = m.group(3)
        step, dr = _form(_read(), uid)
        if step != "reason" or code not in REASON_TEXT or not dr.get("key"):
            _answer_cb(B, cb, "That form expired. Start again with /scamdesk.")
            return True
        dr["reason"] = code
        _set_step(uid, "note", dr)
        _wait(B, uid)
        _answer_cb(B, cb)
        _show(B, cb, note_prompt(c), {"inline_keyboard": [[_btn("\u23ED\uFE0F Skip note", "skip"), _btn("\u274C Cancel", "x")]]},
              "scamdesk:note")
        return True
    if act == "skip":
        step, dr = _form(_read(), uid)
        if step != "note" or not dr.get("key"):
            _answer_cb(B, cb, "That form expired. Start again with /scamdesk.")
            return True
        dr["note"] = ""
        _set_step(uid, "confirm", dr)
        _unwait(uid)
        _answer_cb(B, cb)
        text, kb = confirm_screen(dr)
        _show(B, cb, text, kb, "scamdesk:confirm")
        return True
    if act == "sub":
        step, dr = _form(_read(), uid)
        if step != "confirm" or not dr.get("key"):
            _answer_cb(B, cb, "That form expired. Start again with /scamdesk.")
            return True
        text, created, _rid = submit(B, uid, dr, admin=admin)
        _clear_form(uid)
        _answer_cb(B, cb, "Sent" if created else None)
        row = []
        if not created and _rid is not None and "Tap Add info" in text:
            row.append(_btn("\u2795 Add info", "info:%s" % _rid))
        row.append(_btn("\U0001F3E0 Home", "home"))
        _show(B, cb, text, {"inline_keyboard": [row]}, "scamdesk:submitted")
        B.log("scamdesk_report", user_id=uid, created=created, kind=dr.get("kind"))
        if created:
            notify_admins(B, uid)
        return True
    if act == "info":
        rid = m.group(5)
        r = _read()["reports"].get(rid)
        if not r or uid not in (r.get("reporters") or []) or r.get("status") != "needs_info":
            _answer_cb(B, cb, "That report isn't waiting for info anymore.")
            return True
        _set_step(uid, "info", {"rid": int(rid)})
        _wait(B, uid)
        _answer_cb(B, cb)
        _show(B, cb, "\u270D\uFE0F Report #%s: send your extra info in one message (up to %d characters).\n\n"
              "\U0001F6AB Never include your seed phrase or private key.\n\n(/cancel to stop)" % (rid, c["note_max_chars"]),
              {"inline_keyboard": [[_btn("\u274C Cancel", "x")]]}, "scamdesk:info")
        return True
    # ----- admin only below -----
    if not admin:
        _answer_cb(B, cb, "Admins only.")
        return True
    if act == "q":
        _answer_cb(B, cb)
        text, kb = queue_screen(_read(), c)
        _show(B, cb, text, kb, "scamdesk:queue")
        return True
    rid = int(m.group(5))
    if act == "nx":
        _answer_cb(B, cb)
        text, kb = queue_screen(_read(), c, after=rid)
        _show(B, cb, text, kb, "scamdesk:queue_next")
        return True
    if act in ("ap", "rj", "mi", "bk"):
        toast, reps, r = decide(B, uid, rid, act)
        _answer_cb(B, cb, toast)
        if r is not None:
            _notify_reporters(B, act, [u for u in reps if u != uid] if act != "mi" else reps, r)
            B.log("scamdesk_decision", admin_id=uid, report=rid, decision=act,
                  self_approved=bool(r.get("self_approved")) if act == "ap" else False)
        text, kb = queue_screen(_read(), c)
        _show(B, cb, ("\u2714\uFE0F #%s: %s.\n\n" % (rid, toast) if r is not None else "") + text, kb, "scamdesk:decided")
        return True
    if act == "rm":
        _answer_cb(B, cb)
        _show(B, cb, "\U0001F5D1\uFE0F Remove entry #%s from the community blocklist?" % rid,
              {"inline_keyboard": [[_btn("\u2705 Yes, remove", "rmy:%s" % rid), _btn("\u274C No", "home")]]}, "scamdesk:remove")
        return True
    if act == "rmy":
        ok = remove_block(rid)
        _answer_cb(B, cb, "Removed" if ok else "Not on the blocklist anymore")
        if ok:
            B.log("scamdesk_blocklist_removed", admin_id=uid, report=rid)
        text, kb = home_screen(_read(), admin)
        _show(B, cb, text, kb, "scamdesk:removed")
        return True
    _answer_cb(B, cb)
    return True
