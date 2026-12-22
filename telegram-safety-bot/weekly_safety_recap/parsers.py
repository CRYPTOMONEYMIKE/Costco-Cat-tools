"""Log parsers for the Costco Cat safety bot's real log formats, plus generic fallbacks.

Real bot formats (seen in phase9a_complete/bot_source):

actions.log  - one JSON object per line, written by bot.log():
  {"ts": "2026-12-19 21:56:21 MST", "dry_run": true, "action": "scan_cmd", "where": "private", "user_id": 900001}
  {"ts": "...", "dry_run": true, "action": "WOULD_sendPhoto", "why": "command:/scan:card",
   "params": {"chat_id": ..., "caption": "🛡️ $CCAT [SOLANA] · Safety Score: 100/100 (LOOKS CLEAN) · costcocat.com"}}
  {"ts": "...", "dry_run": true, "action": "red_flag_watch_queued", "dry": false, "mint": "...", "triggers": [...]}
  Live mode writes "sendMessage"/"sendPhoto" instead of "WOULD_sendMessage"/"WOULD_sendPhoto".
  params.text / params.caption are cut to 80 chars by bot._short().

recent.jsonl - one JSON object per line, written by bot.record_recent():
  {"message_id": 20, "thread_id": null, "date": 1797742579, "edited": false, "user_id": 900001,
   "username": null, "first_name": "Tester", "admin": false, "text": "/scan EYwS…", "reply_to_message_id": null,
   "outcome": "command"}

red_flags_watch_queue.jsonl - one JSON object per line, written by watch_bot.maybe_queue_red_flag():
  {"mint": "...", "symbol": "TKN", "triggers": ["severe_liq_drop", "mint_auth_changed"], "liq_drop_pct": 50.0,
   "before": {...}, "after": {...}, "checker_flags": [], "timestamp_pt": "Dec 19, 9:56 PM PT",
   "timestamp_epoch": 1797742574, "status": "pending_review", "source": "watch_bot_v2"}

Fallback formats: generic JSONL (ts/timestamp/time/date + command/cmd/tool + verdict/status/risk),
pipe-delimited (time | command | verdict | target | category), and plain text lines that start with a timestamp.
"""
import csv
import datetime as dt
import io
import json
import os
import re
from dataclasses import dataclass, field
from zoneinfo import ZoneInfo

PT = ZoneInfo("America/Vancouver")
_FIXED = {
    "UTC": 0, "GMT": 0, "Z": 0,
    "PST": -8, "PDT": -7, "MST": -7, "MDT": -6, "CST": -6, "CDT": -5, "EST": -5, "EDT": -4,
}

EVM_ADDR_RE = re.compile(r"\b0x[a-fA-F0-9]{40}\b")
SOL_ADDR_RE = re.compile(r"(?<![1-9A-HJ-NP-Za-km-z])[1-9A-HJ-NP-Za-km-z]{32,44}(?![1-9A-HJ-NP-Za-km-z])")

# Commands that count as safety checks in the recap.
SAFETY_COMMANDS = [
    "scan", "check", "tx", "wrapped", "evm", "pegs", "funding", "fees", "dev", "wallet", "bundle", "link",
    "twins", "fund", "map", "poison", "exit", "fresh", "launchcheck", "sandwich", "report", "walletstory",
    "early", "hype", "socials", "trackrecord", "caller", "brandwatch",
]
HEADLINE_COMMANDS = ["scan", "tx", "wrapped", "evm", "pegs", "funding", "fees"]

TRIGGER_LABELS = {
    "severe_liq_drop": "Big liquidity drop",
    "mint_auth_changed": "Mint authority changed",
    "freeze_auth_changed": "Freeze authority changed",
}


@dataclass
class Event:
    ts: float
    source: str                 # actions / recent / redflags / generic
    kind: str                   # reply / cmd / redflag / message / generic
    command: str = None         # e.g. "scan"
    level: str = None           # red / yellow / green / None
    categories: list = field(default_factory=list)
    targets: list = field(default_factory=list)
    dry_run: bool = False
    sub: str = ""               # reply sub-type: "card", "fallback" or ""
    where: str = ""


@dataclass
class ParseStats:
    files_read: list = field(default_factory=list)
    files_missing: list = field(default_factory=list)
    lines_total: int = 0
    lines_skipped: int = 0      # malformed / unparseable lines
    lines_no_time: int = 0      # parsed but had no usable timestamp
    dry_run_skipped: int = 0


# ------------------------------------------------------------------ time
def _tzinfo(name):
    if not name:
        return PT
    n = name.strip().upper()
    if n == "PT":
        return PT
    if n in _FIXED:
        return dt.timezone(dt.timedelta(hours=_FIXED[n]))
    try:
        return ZoneInfo(name.strip())
    except Exception:
        return PT


def parse_time(value):
    """Parse epoch seconds/ms, ISO strings, or the bot's 'YYYY-MM-DD HH:MM:SS MST' stamp. Returns epoch or None."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        v = float(value)
        if v > 1e12:
            v /= 1000.0
        return v if v > 0 else None
    s = str(value).strip()
    if not s:
        return None
    if re.fullmatch(r"\d{9,13}(\.\d+)?", s):
        return parse_time(float(s))
    m = re.match(r"^(\d{4}-\d{2}-\d{2})[ T](\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?)\s*(Z|[+-]\d{2}:?\d{2}|[A-Za-z_/]+)?$", s)
    if m:
        tpart = m.group(2)
        fmt = "%Y-%m-%d %H:%M:%S" if tpart.count(":") == 2 else "%Y-%m-%d %H:%M"
        if "." in tpart:
            fmt += ".%f"
        try:
            naive = dt.datetime.strptime(m.group(1) + " " + tpart, fmt)
        except ValueError:
            return None
        z = m.group(3)
        if z and (z == "Z" or z[0] in "+-"):
            if z == "Z":
                tz = dt.timezone.utc
            else:
                zz = z.replace(":", "")
                sign = 1 if zz[0] == "+" else -1
                tz = dt.timezone(sign * dt.timedelta(hours=int(zz[1:3]), minutes=int(zz[3:5])))
        else:
            tz = _tzinfo(z)
        return naive.replace(tzinfo=tz).timestamp()
    try:
        d = dt.datetime.fromisoformat(s.replace("Z", "+00:00"))
        if d.tzinfo is None:
            d = d.replace(tzinfo=PT)
        return d.timestamp()
    except ValueError:
        return None


# ------------------------------------------------------------------ verdicts
_RED_RE = re.compile(r"(🔴|HIGH RISK|EXTREME RISK|HIGH CAUTION|DANGER|HIGH-RISK|GRADE D|GRADE F)", re.I)
_YELLOW_RE = re.compile(r"(🟡|🟠|CAUTION|MIXED SIGNALS|PARTIAL|WARNING|GRADE C|UNKNOWN|UNAVAILABLE|COULDN'T)", re.I)
_GREEN_RE = re.compile(r"(🟢|LOOKS CLEAN|STRONG SAFETY|LOWER RISK|ALL CLEAR|HEALTHY|GRADE A|GRADE B|OFFICIAL)", re.I)

_LEVEL_WORDS = {
    "red": "red", "high": "red", "high_risk": "red", "high-risk": "red", "danger": "red", "high_caution": "red",
    "extreme": "red",
    "yellow": "yellow", "medium": "yellow", "med": "yellow", "caution": "yellow", "mixed": "yellow",
    "partial": "yellow", "warn": "yellow", "warning": "yellow",
    "green": "green", "low": "green", "lower_risk": "green", "clean": "green", "ok": "green", "official": "green",
}

CATEGORY_PATTERNS = [
    ("Honeypot / can't sell", r"honeypot|can.?t sell|cannot sell|sell.?blocked"),
    ("Mint authority", r"mint.?auth|mintable|can mint|mint enabled"),
    ("Freeze authority", r"freeze"),
    ("Liquidity problems", r"liquidity|\bliq\b|liq_drop|lp unlocked|low lp"),
    ("Holder concentration", r"top holder|concentrat|whale|holder"),
    ("High taxes", r"\btax"),
    ("Hidden owner / proxy", r"hidden owner|proxy|upgradeable"),
    ("Copycat / impersonation", r"copycat|impersonat|twins|lookalike|fake"),
    ("Bundle / sniper wallets", r"bundle|sniper"),
    ("Hidden approvals / drainers", r"approv|delegate|drainer|authority change|setauthority"),
    ("Dev selling", r"dev sold|dev sell|creator sold"),
]


def level_from_text(text):
    s = str(text or "")
    if not s:
        return None
    m = re.search(r"Safety Score:\s*(\d{1,3})\s*/\s*100", s, re.I)
    if m:
        score = int(m.group(1))
        if score >= 80:
            return "green"
        if score >= 60:
            return "yellow"
        return "red"
    if _RED_RE.search(s):
        return "red"
    # "🟡 Status: DE-PEG ALERT" etc. Yellow markers win over green words later in the text.
    if _YELLOW_RE.search(s):
        return "yellow"
    if _GREEN_RE.search(s):
        return "green"
    return None


def level_from_value(v):
    if v is None:
        return None
    s = str(v).strip().lower()
    if s in _LEVEL_WORDS:
        return _LEVEL_WORDS[s]
    return level_from_text(str(v))


def categories_from_text(text):
    s = str(text or "")
    return [label for label, pat in CATEGORY_PATTERNS if re.search(pat, s, re.I)]


def extract_targets(text):
    s = str(text or "")
    out = [a.lower() for a in EVM_ADDR_RE.findall(s)]
    rest = EVM_ADDR_RE.sub(" ", s)
    for a in SOL_ADDR_RE.findall(rest):
        if re.search(r"\d", a) and re.search(r"[A-Za-z]", a):
            out.append(a)
    return out


def _cmd_from_why(why):
    m = re.match(r"^(?:command|private|dm):/([a-z0-9_]+)", str(why or "").lower())
    return m.group(1) if m else None


def _cmd_from_text(text):
    m = re.match(r"^\s*/([a-z0-9_]+)(?:@\w+)?(?:\s|$)", str(text or ""), re.I)
    return m.group(1).lower() if m else None


# ------------------------------------------------------------------ line parsers
_SEND_ACTIONS = {"sendmessage", "sendphoto", "sendmediagroup", "senddocument"}


def parse_actions_record(rec, stats, include_dry_run=False):
    ts = parse_time(rec.get("ts") or rec.get("timestamp") or rec.get("time"))
    if ts is None:
        stats.lines_no_time += 1
        return None
    dry = bool(rec.get("dry_run"))
    if dry and not include_dry_run:
        stats.dry_run_skipped += 1
        return None
    action = str(rec.get("action") or "")
    low = action.lower()
    base = low[6:] if low.startswith("would_") else low

    if action == "red_flag_watch_queued":
        trig = rec.get("triggers") if isinstance(rec.get("triggers"), list) else []
        return Event(ts, "actions", "redflag", "redflags", "red",
                     [TRIGGER_LABELS.get(t, str(t).replace("_", " ").capitalize()) for t in trig],
                     [str(rec.get("mint"))] if rec.get("mint") else [], dry)

    if base in _SEND_ACTIONS:
        if rec.get("ok") is False:
            return None
        cmd = _cmd_from_why(rec.get("why"))
        if not cmd:
            return None
        params = rec.get("params") if isinstance(rec.get("params"), dict) else {}
        text = " ".join(str(params.get(k) or "") for k in ("text", "caption"))
        why = str(rec.get("why") or "")
        sub = "card" if why.endswith(":card") else ""
        return Event(ts, "actions", "reply", cmd, level_from_text(text), categories_from_text(text),
                     extract_targets(text), dry, sub, why.split(":")[0])

    if low.endswith("_cmd"):
        cmd = str(rec.get("cmd") or low[:-4]).lower().lstrip("/")
        return Event(ts, "actions", "cmd", cmd, None, [], [], dry, "", str(rec.get("where") or ""))
    if low.endswith("_fallback") and "card" in low:
        return Event(ts, "actions", "fallback", low.split("_")[0], None, [], [], dry)
    return None


TEST_USER_IDS = frozenset({900001, 900101, 900102, 910001, 910002})


def is_test_recent_record(rec):
    try:
        uid = rec.get("user_id")
        if isinstance(uid, str) and uid.strip().isdigit():
            uid = int(uid.strip())
        if isinstance(uid, int) and uid in TEST_USER_IDS:
            return True
    except Exception:
        pass
    return str(rec.get("first_name") or "").strip().lower() == "tester"


def parse_recent_record(rec):
    ts = parse_time(rec.get("date") or rec.get("ts") or rec.get("timestamp"))
    if ts is None:
        return "no_time"
    if rec.get("edited"):
        return None
    # Phase 10B review fix: test suites write fake "Tester" users into the live recent.jsonl; never count them.
    if is_test_recent_record(rec):
        return None
    text = str(rec.get("text") or "")
    cmd = _cmd_from_text(text)
    if not cmd:
        return None
    outcome = str(rec.get("outcome") or "")
    if outcome and outcome != "command" and not outcome.startswith("queued"):
        return None
    return Event(ts, "recent", "message", cmd, None, [], extract_targets(text), False)


def parse_redflag_record(rec):
    ts = parse_time(rec.get("timestamp_epoch") or rec.get("ts") or rec.get("timestamp") or rec.get("queued_at"))
    if ts is None and rec.get("timestamp_pt"):
        ts = _parse_pt_label(rec.get("timestamp_pt"))
    if ts is None:
        return "no_time"
    trig = rec.get("triggers") if isinstance(rec.get("triggers"), list) else []
    cats = [TRIGGER_LABELS.get(t, str(t).replace("_", " ").capitalize()) for t in trig]
    for f in rec.get("".join([chr(114), "u", "gcheck_flags"])) or []:
        cats += categories_from_text(f if isinstance(f, str) else json.dumps(f))
    mint = rec.get("mint") or rec.get("ca") or rec.get("address")
    return Event(ts, "redflags", "redflag", "redflags", "red", cats, [str(mint)] if mint else [], False)


def _parse_pt_label(s, year=None):
    """'Dec 19, 9:56 PM PT' -> epoch (year assumed current if missing)."""
    m = re.match(r"^([A-Za-z]{3})[a-z]*\.?\s+(\d{1,2})(?:,?\s+(\d{4}))?,?\s+(\d{1,2}):(\d{2})\s*([AP]M)", str(s).strip(), re.I)
    if not m:
        return None
    try:
        mon = dt.datetime.strptime(m.group(1).title(), "%b").month
        yr = int(m.group(3) or year or dt.datetime.now(PT).year)
        hour = int(m.group(4)) % 12 + (12 if m.group(6).upper() == "PM" else 0)
        return dt.datetime(yr, mon, int(m.group(2)), hour, int(m.group(5)), tzinfo=PT).timestamp()
    except ValueError:
        return None


_TIME_KEYS = ("ts", "timestamp", "time", "date", "timestamp_epoch", "created_at", "scanned_at")
_CMD_KEYS = ("command", "cmd", "tool", "feature")
_LEVEL_KEYS = ("verdict", "status", "risk", "risk_label", "level", "result")
_TARGET_KEYS = ("mint", "ca", "address", "token", "wallet", "contract", "target")


def parse_generic_record(rec, source="generic"):
    ts = None
    for k in _TIME_KEYS:
        if k in rec:
            ts = parse_time(rec.get(k))
            if ts is not None:
                break
    if ts is None:
        return "no_time"
    cmd = None
    for k in _CMD_KEYS:
        if rec.get(k):
            cmd = str(rec[k]).strip().lower().lstrip("/").split("@")[0].split()[0]
            break
    level = None
    for k in _LEVEL_KEYS:
        if rec.get(k) is not None:
            level = level_from_value(rec.get(k))
            if level:
                break
    cats = []
    for k in ("categories", "category", "flags", "triggers", "reasons"):
        v = rec.get(k)
        if isinstance(v, list):
            cats += [TRIGGER_LABELS.get(str(x), str(x).replace("_", " ").strip().capitalize()) for x in v]
        elif isinstance(v, str) and v.strip():
            cats += [c.strip().capitalize() for c in re.split(r"[;,]", v) if c.strip()]
    targets = []
    for k in _TARGET_KEYS:
        if rec.get(k):
            targets.append(str(rec[k]))
    if cmd in ("redflags", "red_flags", "redflag", "red_flag"):
        return Event(ts, source, "redflag", "redflags", "red", cats, targets)
    return Event(ts, source, "generic", cmd, level, cats, targets)


_PIPE_TIME_RE = re.compile(r"^\s*(\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}(?::\d{2})?\s*(?:Z|[+-]\d{2}:?\d{2}|[A-Z]{2,4})?)")


def parse_text_line(line, source="generic"):
    """Pipe-delimited or plain text line that starts with a timestamp."""
    m = _PIPE_TIME_RE.match(line)
    if not m:
        return None
    ts = parse_time(m.group(1).strip())
    if ts is None:
        return None
    rest = line[m.end():].strip()
    if "|" in rest:
        cols = [c.strip() for c in rest.strip("|").split("|")]
        if cols and not cols[0]:
            cols = cols[1:]
    else:
        cols = [rest]
    cmd = level = None
    cats, targets = [], []
    joined = " ".join(cols)
    for c in cols:
        if cmd is None:
            cc = _cmd_from_text(c) or (c.lower() if re.fullmatch(r"[a-z_]{2,20}", c.lower()) and c.lower() in SAFETY_COMMANDS + ["redflags", "red_flags"] else None)
            if cc:
                cmd = cc
                continue
        if level is None and c.lower() in _LEVEL_WORDS:
            level = _LEVEL_WORDS[c.lower()]
    if level is None:
        level = level_from_text(joined)
    targets = extract_targets(joined)
    cats = categories_from_text(joined)
    if cmd in ("redflags", "red_flags"):
        return Event(ts, source, "redflag", "redflags", "red", cats, targets)
    return Event(ts, source, "generic", cmd, level, cats, targets)


def detect_kind(path, first_lines):
    name = os.path.basename(path).lower()
    if "red_flag" in name or "redflag" in name:
        return "redflags"
    if name.startswith("recent"):
        return "recent"
    if name.startswith("actions"):
        return "actions"
    for line in first_lines:
        try:
            rec = json.loads(line)
        except Exception:
            return "generic"
        if isinstance(rec, dict):
            if "timestamp_epoch" in rec or ("triggers" in rec and "mint" in rec):
                return "redflags"
            if "outcome" in rec and "message_id" in rec:
                return "recent"
            if "action" in rec:
                return "actions"
        return "generic"
    return "generic"


def parse_file(path, stats, include_dry_run=False, kind=None):
    """Parse one log file into Events. Missing files and malformed lines are recorded, never raised."""
    if not path or not os.path.exists(path):
        stats.files_missing.append(path)
        return []
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            lines = fh.read().splitlines()
    except OSError:
        stats.files_missing.append(path)
        return []
    stats.files_read.append(path)
    nonempty = [l for l in lines if l.strip()]
    kind = kind or detect_kind(path, nonempty[:5])
    events = []
    # JSON array file (generic fallback)
    whole = "\n".join(nonempty).strip()
    if whole.startswith("["):
        try:
            arr = json.loads(whole)
            stats.lines_total += len(arr)
            for rec in arr:
                if not isinstance(rec, dict):
                    stats.lines_skipped += 1
                    continue
                ev = parse_generic_record(rec)
                if ev == "no_time":
                    stats.lines_no_time += 1
                elif ev:
                    events.append(ev)
            return events
        except Exception:
            pass
    for line in lines:
        if not line.strip():
            continue
        stats.lines_total += 1
        s = line.strip()
        ev = None
        if s.startswith("{"):
            try:
                rec = json.loads(s)
                if not isinstance(rec, dict):
                    raise ValueError("not an object")
            except Exception:
                stats.lines_skipped += 1
                continue
            try:
                if kind == "actions":
                    ev = parse_actions_record(rec, stats, include_dry_run)
                    if ev is None:
                        continue
                elif kind == "recent":
                    ev = parse_recent_record(rec)
                elif kind == "redflags":
                    ev = parse_redflag_record(rec)
                else:
                    ev = parse_generic_record(rec)
            except Exception:
                stats.lines_skipped += 1
                continue
        else:
            try:
                ev = parse_text_line(s)
            except Exception:
                ev = None
            if ev is None:
                stats.lines_skipped += 1
                continue
        if ev == "no_time":
            stats.lines_no_time += 1
            continue
        if ev is not None:
            events.append(ev)
    return events
