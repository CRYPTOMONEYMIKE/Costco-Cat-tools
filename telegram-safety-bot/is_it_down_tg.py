#!/usr/bin/env python3
"""/isitdown Is It Down? for the Costco Cat group (Dec 29 2026).

Shows whether Solana or Coinbase reports an outage, degraded component, unresolved incident or recent incident,
so people don't resend a stuck transaction unnecessarily.
/isitdown            -> both Solana and Coinbase
/isitdown solana     -> Solana only
/isitdown coinbase   -> Coinbase only
The /tools button shows both straight away.
Free official Statuspage feeds only (status.solana.com, status.coinbase.com), no Helius, read-only, stores no member data.
Downloads are bounded (size cap, overall deadline, redirects refused before following).
Missing or failed data is shown as "unknown" or "couldn't check", never as operational.
Moderation: this tool never exempts anything from moderation (mod_input_ok is always False).
Config: config.json -> "is_it_down": {"mode": "off|admins|public", "user_cooldown_seconds": 10, "cache_seconds": 120}.
"""
import json
import math
import os
import re
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

import guided_base as GB

HERE = os.path.dirname(os.path.abspath(__file__))
KEY = "isitdown"
CFG_PATH = os.path.join(HERE, "config.json")
DEFAULTS = {"mode": "off", "user_cooldown_seconds": 10, "cache_seconds": 120}
MOD_EXEMPT = False
RUN_ON_OPEN = True
COMMANDS = ("isitdown",)
MENU_BUTTON = {"text": "\U0001F6A6 Is It Down?", "callback_data": "isitdown:open"}
ICON = "\U0001F6A6"
NFA = "NFA \u00B7 DYOR \U0001F431\U0001F6E1\uFE0F"
SERVICES = {
    "solana": {"label": "Solana", "host": "status.solana.com"},
    "coinbase": {"label": "Coinbase", "host": "status.coinbase.com"},
}
ALIASES = {"solana": "solana", "sol": "solana", "coinbase": "coinbase", "cb": "coinbase", "coin": "coinbase"}
MAX_BYTES = 5_000_000
FETCH_DEADLINE = 20.0
CHUNK = 64 * 1024
RECENT_DAYS = 7
JOBS = GB.Jobs(max_running=2, max_waiting=6)
COOL = GB.Cooldown()
SYNC = False
FETCH_FN = None      # test hook: FETCH_FN(url) -> parsed JSON

UNKNOWN = ICON + " I couldn't check the status pages right now, so this is unknown, not all clear. " \
          "Please try again in a few minutes.\n\n" + NFA

LIMITS = {"user_cooldown_seconds": (0.0, 3600.0), "cache_seconds": (30.0, 3600.0)}


def cfg():
    """Cooldown and cache settings must be finite numbers within sensible limits; anything else falls back to
    DEFAULTS. An unknown mode counts as off."""
    c = dict(DEFAULTS)
    try:
        with open(CFG_PATH, encoding="utf-8") as f:
            top = json.load(f)
        section = top.get("is_it_down") if isinstance(top, dict) else None
        if isinstance(section, dict):
            c.update(section)
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("is_it_down config read failed: %s\n" % type(e).__name__)
    for key, (lo, hi) in LIMITS.items():
        v = c.get(key)
        ok = isinstance(v, (int, float)) and not isinstance(v, bool)
        if ok:
            try:
                ok = math.isfinite(v) and lo <= v <= hi
            except OverflowError:
                ok = False
        c[key] = float(v) if ok else float(DEFAULTS[key])
    if not isinstance(c.get("mode"), str) or c["mode"].lower() not in ("off", "admins", "public"):
        c["mode"] = "off"
    return c


def mode():
    return str(cfg().get("mode", "off")).lower()


def is_on():
    return mode() == "public"


def handles(cmd):
    return cmd in COMMANDS and mode() in ("admins", "public")


def prompt_text():
    return ICON + " Is It Down?\n\nSend solana or coinbase, or send nothing to see both."


def redact_for_log(text):
    return None


def mod_input_ok(rest):
    """Never exempt. /isitdown messages always go through normal moderation, in every mode."""
    return False


# ---------- fetching ----------
_cache = {}
_lock = threading.Lock()
_key_locks = {}
_fail = {}
FAIL_TTL = 60.0


class FetchFailed(Exception):
    """A recent failure is cached; don't download again yet."""


class _SameHostRedirect(urllib.request.HTTPRedirectHandler):
    """Refuse any redirect that leaves the original https status host, before following it."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        parts = urllib.parse.urlsplit(newurl)
        want = urllib.parse.urlsplit(req.full_url).hostname
        if parts.scheme != "https" or (parts.hostname or "").lower() != want or want not in _HOSTS:
            raise urllib.error.HTTPError(newurl, code, "redirect outside the status host refused", headers, fp)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_HOSTS = frozenset(s["host"] for s in SERVICES.values())
_OPENER = urllib.request.build_opener(_SameHostRedirect)


def _fetch(url):
    if FETCH_FN is not None:
        return FETCH_FN(url)
    host = urllib.parse.urlsplit(url).hostname
    if urllib.parse.urlsplit(url).scheme != "https" or host not in _HOSTS:
        raise ValueError("unexpected url")
    req = urllib.request.Request(url, headers={"User-Agent": "CostcoCat-is-it-down/1.0", "Accept": "application/json"})
    deadline = time.monotonic() + FETCH_DEADLINE
    buf = bytearray()
    with _OPENER.open(req, timeout=10) as r:  # noqa: S310 - fixed https status hosts, redirects checked first
        if urllib.parse.urlsplit(r.geturl()).hostname != host:
            raise ValueError("redirected")
        while True:
            if time.monotonic() > deadline:
                raise TimeoutError("status download deadline")
            chunk = r.read1(CHUNK) if hasattr(r, "read1") else r.read(CHUNK)
            if not chunk:
                break
            buf += chunk
            if len(buf) > MAX_BYTES:
                raise ValueError("too big")
    return json.loads(bytes(buf))


def _cached(key, url):
    ttl = float(cfg().get("cache_seconds", 120))
    now = time.time()
    with _lock:
        hit = _cache.get(key)
        if hit and now - hit[0] < ttl:
            return hit[1], hit[0]
        kl = _key_locks.setdefault(key, threading.Lock())
    with kl:
        now = time.time()
        with _lock:
            hit = _cache.get(key)
            if hit and now - hit[0] < ttl:
                return hit[1], hit[0]
            failed_at = _fail.get(key)
            if failed_at and now - failed_at < FAIL_TTL:
                raise FetchFailed(key)
        try:
            data = _fetch(url)
            if not isinstance(data, dict):
                raise ValueError("bad status response")
        except Exception:
            with _lock:
                _fail[key] = time.time()
            raise
        with _lock:
            _fail.pop(key, None)
            _cache[key] = (now, data)
            if len(_cache) > 20:
                for k in sorted(_cache, key=lambda k: _cache[k][0])[:10]:
                    _cache.pop(k, None)
        return data, now


def clear_cache():
    with _lock:
        _cache.clear()
        _fail.clear()


# ---------- formatting ----------
_URLISH_RE = re.compile(r"(?i)://|%2e|%e3%80%82|%ef%bc%8e|%ef%bd%a1|\bwww\d*\.|\bt\.me/")


def _clean(s, n=90):
    """Display text from the status pages: no links, mentions or control characters."""
    raw = str(s or "")
    if _URLISH_RE.search(raw):
        return "unknown"
    s = "".join(ch for ch in raw if ch.isprintable() and ch not in "\u200b\u200c\u200d\u2060\ufeff\u200e\u200f")
    s = s.replace(".", "\u2024").replace("\u3002", "\u2024").replace("\uff0e", "\u2024").replace("\uff61", "\u2024")
    s = s.replace("@", "\uff20")
    s = re.sub(r"\s+", " ", s).strip()
    return s[:n] if s else "unknown"


def _ts(v):
    if not isinstance(v, str) or not v:
        return None
    try:
        d = datetime.fromisoformat(v.replace("Z", "+00:00"))
    except ValueError:
        return None
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)
    return d.timestamp()


def _when(ts):
    return time.strftime("%b %-d, %-I:%M %p PT", time.localtime(ts))


INDICATOR = {"none": "\u2705 All systems operational", "minor": "\u26A0\uFE0F Minor issues reported",
             "major": "\U0001F6D1 Major outage reported", "critical": "\U0001F6D1 Critical outage reported",
             "maintenance": "\U0001F6E0\uFE0F Maintenance in progress"}
COMPONENT_OK = {"operational"}


def service_report(key, now=None):
    now = time.time() if now is None else now
    svc = SERVICES[key]
    base = "https://%s/api/v2/" % svc["host"]
    lines = ["%s %s" % (ICON, svc["label"])]
    try:
        summ, fetched = _cached(key + ":summary", base + "summary.json")
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("is_it_down %s summary failed: %s\n" % (key, type(e).__name__))
        lines.append("Current status: couldn't check (unknown, not all clear)")
        return lines, False
    st = summ.get("status") if isinstance(summ.get("status"), dict) else {}
    ind = st.get("indicator")
    if isinstance(ind, str) and ind.lower() in INDICATOR:
        lines.append("Current status: %s" % INDICATOR[ind.lower()])
        if st.get("description"):
            lines.append("Status page says: %s" % _clean(st.get("description")))
    else:
        lines.append("Current status: unknown (status page gave no clear status)")
    comps = summ.get("components")
    if isinstance(comps, list) and comps:
        # L4: group containers (group is True) are not parts. Skip them from the count, and from the bad list when
        # one of their own children is listed, so a degraded group is not counted twice.
        dicts = [c for c in comps if isinstance(c, dict)]
        child_groups = {c.get("group_id") for c in dicts if c.get("group") is not True and c.get("group_id")}
        parts = [c for c in dicts if c.get("group") is not True]
        bad = [c for c in dicts if str(c.get("status", "")).lower() not in COMPONENT_OK
               and not (c.get("group") is True and c.get("id") in child_groups)]
        if bad:
            lines.append("Parts not fully operational:")
            for c in bad[:8]:
                lines.append("\u2022 %s: %s" % (_clean(c.get("name"), 50), _clean(str(c.get("status") or "unknown").replace("_", " "), 30)))
            if len(bad) > 8:
                lines.append("\u2022 and %d more" % (len(bad) - 8))
        elif parts:
            lines.append("All %d listed parts: operational" % len(parts))
        else:
            lines.append("Parts: couldn't check")
    else:
        lines.append("Parts: couldn't check")
    open_inc = summ.get("incidents")
    if isinstance(open_inc, list):
        unresolved = [i for i in open_inc if isinstance(i, dict) and str(i.get("status", "")).lower() not in ("resolved", "postmortem", "completed")]
        if unresolved:
            lines.append("Open incidents:")
            for i in unresolved[:5]:
                t = _ts(i.get("created_at"))
                lines.append("\u2022 %s (%s%s)" % (_clean(i.get("name")), _clean(i.get("status"), 20),
                                                 ", started " + _when(t) if t else ""))
        else:
            lines.append("Open incidents: none listed")
    else:
        lines.append("Open incidents: couldn't check")
    maint = summ.get("scheduled_maintenances")
    if isinstance(maint, list):
        active = [m for m in maint if isinstance(m, dict) and str(m.get("status", "")).lower() in ("scheduled", "in_progress", "verifying")]
        for m in active[:3]:
            t = _ts(m.get("scheduled_for"))
            lines.append("Scheduled maintenance: %s (%s%s)" % (_clean(m.get("name")), _clean(m.get("status"), 20),
                                                              ", " + _when(t) if t else ""))
    try:
        inc, _ = _cached(key + ":incidents", base + "incidents.json")
        rows = inc.get("incidents")
        if not isinstance(rows, list):
            raise ValueError("bad incidents")
        recent = []
        for i in rows:
            if not isinstance(i, dict):
                continue
            t = _ts(i.get("created_at"))
            if t is not None and now - t <= RECENT_DAYS * 86400:
                recent.append((t, i))
        recent.sort(key=lambda x: -x[0])
        if recent:
            lines.append("Incidents started in the last %d days:" % RECENT_DAYS)
            for t, i in recent[:5]:
                lines.append("\u2022 %s (%s, %s)" % (_clean(i.get("name")), _clean(i.get("status"), 20), _when(t)))
            if len(recent) > 5:
                lines.append("\u2022 and %d more" % (len(recent) - 5))
        else:
            lines.append("Incidents started in the last %d days: none listed" % RECENT_DAYS)
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("is_it_down %s incidents failed: %s\n" % (key, type(e).__name__))
        lines.append("Recent incidents: couldn't check")
    lines.append("Checked: %s" % _when(fetched))
    return lines, True


FOOTER = ("A status page can lag behind a real outage. If a transaction is stuck, check it on an explorer before "
          "sending it again. \"Operational\" is the status page's own report, not a guarantee.")


def answer(rest):
    rest = str(rest or "").strip().lower()
    if not rest:
        keys = ["solana", "coinbase"]
    elif rest in ALIASES:
        keys = [ALIASES[rest]]
    else:
        return (ICON + " Send /isitdown, /isitdown solana or /isitdown coinbase.\n\n" + NFA)
    blocks = []
    any_ok = False
    for k in keys:
        lines, ok = service_report(k)
        any_ok = any_ok or ok
        blocks.append("\n".join(lines))
    if not any_ok:
        return UNKNOWN
    text = "\n\n".join(blocks) + "\n\n" + FOOTER + "\n\nStatus pages: status.solana.com and status.coinbase.com\n\n" + NFA
    if len(text.encode("utf-16-le")) // 2 > 4000:
        # L5: drop whole lines from the end of the reports, and always keep the FOOTER caveat and NFA.
        tail = "\n...\n\n" + FOOTER + "\n\n" + NFA
        # Optional nit (round 2): trim each service block on its own, longest first, so both services stay
        # visible, and never leave a heading ("...:") with nothing under it.
        parts = [b.split("\n") for b in blocks]

        def joined():
            return "\n\n".join("\n".join(p) for p in parts)

        def drop_last(p):
            if len(p) <= 1:
                return False
            p.pop()
            while len(p) > 1 and p[-1].rstrip().endswith(":"):
                p.pop()
            return True

        while len((joined() + tail).encode("utf-16-le")) // 2 > 4000:
            longest = max(parts, key=len)
            if not drop_last(longest):
                break
        body = joined()
        while body and len((body + tail).encode("utf-16-le")) // 2 > 4000:
            body = body.rsplit("\n", 1)[0] if "\n" in body else ""
        text = body + tail
    return text


def _work(B, msg, rest, private):
    try:
        text = answer(rest)
    except Exception as e:  # noqa: BLE001
        B.log("is_it_down_error", error=type(e).__name__)
        text = UNKNOWN
    GB.send(B, msg, text, private, "command:/isitdown")


def _pasted_secret(rest):
    try:
        import dm_secret_guard
        if dm_secret_guard._strict_secret(str(rest)):
            return True
    except Exception as e:  # noqa: BLE001 - fall through to the shared secret check
        sys.stderr.write("is_it_down strict secret check failed: %s\n" % type(e).__name__)
    try:
        return bool(GB.is_secret(str(rest)))
    except Exception:  # noqa: BLE001
        return len(str(rest).split()) >= 12


def run_secret_refusal(B, msg, private):
    GB.delete(B, msg, private, "is_it_down_secret_paste")
    B.log("is_it_down_secret_refused", private=private)
    GB.send(B, msg, "STOP. That looks like a seed phrase or private key. I deleted it if I could. "
            "Never share it with anyone, not even a bot. Is It Down only needs solana or coinbase.",
            private, "command:/isitdown", reply=False)
    return True


def run(B, msg, rest, private):
    m = mode()
    if m not in ("admins", "public") or (m == "admins" and not B.is_privileged(msg)):
        return False
    if rest and _pasted_secret(rest):
        return run_secret_refusal(B, msg, private)
    uid = (msg.get("from") or {}).get("id")
    if COOL.hit("u:%s" % uid, float(cfg().get("user_cooldown_seconds", 10))) and not B.is_privileged(msg):
        if not COOL.hit("c:%s" % uid, float(cfg().get("user_cooldown_seconds", 10))):
            GB.send(B, msg, "One moment, please. Try again in a few seconds.", private, "is_it_down_cooldown")
        return True
    if not JOBS.try_start(_work, (B, msg, rest, private), sync=SYNC):
        GB.send(B, msg, ICON + " Is It Down is busy right now. Please try again in a minute.", private, "is_it_down_busy")
    return True
