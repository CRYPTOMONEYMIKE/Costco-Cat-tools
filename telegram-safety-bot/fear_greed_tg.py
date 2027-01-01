#!/usr/bin/env python3
"""/feargreed Crypto Fear & Greed for the Costco Cat group (Dec 29 2026).

Shows the crypto Fear & Greed Index (0 = extreme fear, 100 = extreme greed) for today, yesterday and a week ago.
/feargreed
The /tools button shows the result straight away.
Free public alternative.me Fear and Greed API only, no Helius, read-only, stores no member data.
Downloads are bounded (size cap, one overall deadline, same-host redirects only, time left checked on redirects).
Missing, malformed or inconsistent data is shown as "unknown", never as a made-up number.
Moderation: this tool never exempts anything from moderation (mod_input_ok is always False).
Config: config.json -> "fear_greed": {"mode": "off|admins|public", "user_cooldown_seconds": 10, "cache_seconds": 600}.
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

import guided_base as GB

HERE = os.path.dirname(os.path.abspath(__file__))
KEY = "feargreed"
CFG_PATH = os.path.join(HERE, "config.json")
DEFAULTS = {"mode": "off", "user_cooldown_seconds": 10, "cache_seconds": 600}
LIMITS = {"user_cooldown_seconds": (0.0, 3600.0), "cache_seconds": (30.0, 86400.0)}
MOD_EXEMPT = False
RUN_ON_OPEN = True
COMMANDS = ("feargreed",)
MENU_BUTTON = {"text": "\U0001F628 Crypto Fear & Greed", "callback_data": "feargreed:open"}
ICON = "\U0001F628"
NFA = "NFA \u00B7 DYOR \U0001F431\U0001F6E1\uFE0F"
HOST = "api.alternative.me"
URL = "https://api.alternative.me/fng/?limit=8"
MAX_BYTES = 200_000
CHECK_DEADLINE = 20.0
CHUNK = 64 * 1024
FAIL_TTL = 60.0
JOBS = GB.Jobs(max_running=2, max_waiting=6)
COOL = GB.Cooldown()
SYNC = False
FETCH_FN = None      # test hook: FETCH_FN(url) -> parsed JSON

USAGE = ICON + " Crypto Fear & Greed\n\nSend /feargreed to see today's crypto Fear & Greed Index."
UNKNOWN = ICON + " I couldn't check the Fear & Greed Index right now, so this is unknown. Please try again in a few minutes.\n\n" + NFA

_lock = threading.Lock()
_cache = {}          # key -> (time, data, ttl)
_fail = {}
_fetch_lock = threading.Lock()
_deadline = threading.local()


def cfg():
    c = dict(DEFAULTS)
    try:
        with open(CFG_PATH, encoding="utf-8") as f:
            top = json.load(f)
        section = top.get("fear_greed") if isinstance(top, dict) else None
        if isinstance(section, dict):
            c.update(section)
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("fear_greed config read failed: %s\n" % type(e).__name__)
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
    return USAGE


def redact_for_log(text):
    return None


def mod_input_ok(rest):
    """Never exempt."""
    return False


class InvalidData(ValueError):
    pass


class FetchFailed(Exception):
    pass


def _remaining():
    d = getattr(_deadline, "at", None)
    return CHECK_DEADLINE if d is None else d - time.monotonic()


def _ok_url(url):
    try:
        parts = urllib.parse.urlsplit(url)
        if parts.scheme != "https" or (parts.hostname or "").lower() != HOST:
            return False
        if parts.username is not None or parts.password is not None or "@" in parts.netloc:
            return False
        return parts.port in (None, 443)
    except ValueError:
        return False


class _SameHostRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not _ok_url(newurl):
            raise urllib.error.HTTPError(newurl, code, "redirect outside api.alternative.me refused", headers, fp)
        new = super().redirect_request(req, fp, code, msg, headers, newurl)
        left = _remaining()
        if left <= 0:
            raise TimeoutError("fear greed check deadline")
        # Stablecoin review L2: urllib opens the redirected request with the ORIGINAL request's timeout,
        # so set that one (and the new request) to the time left.
        t = min(10.0, left)
        req.timeout = t
        if new is not None:
            new.timeout = t
        return new


_OPENER = urllib.request.build_opener(_SameHostRedirect)


def _fetch(url):
    if FETCH_FN is not None:
        return FETCH_FN(url)
    if not _ok_url(url):
        raise ValueError("unexpected url")
    req = urllib.request.Request(url, headers={"User-Agent": "CostcoCat-fear-greed/1.0", "Accept": "application/json"})
    deadline = time.monotonic() + max(0.0, min(CHECK_DEADLINE, _remaining()))
    left = deadline - time.monotonic()
    if left <= 0:
        raise TimeoutError("fear greed check deadline")
    buf = bytearray()
    with _OPENER.open(req, timeout=min(10.0, left)) as r:  # noqa: S310 - fixed https host, redirects checked first
        if not _ok_url(r.geturl()):
            raise ValueError("redirected")
        while True:
            if time.monotonic() > deadline:
                raise TimeoutError("fear greed download deadline")
            chunk = r.read1(CHUNK) if hasattr(r, "read1") else r.read(CHUNK)
            if not chunk:
                break
            buf += chunk
            if len(buf) > MAX_BYTES:
                raise ValueError("too big")
        if time.monotonic() > deadline:
            raise TimeoutError("fear greed download deadline")
    return json.loads(bytes(buf))


def _num(v):
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    try:
        return float(v) if math.isfinite(v) else None
    except OverflowError:
        return None


def _amount(d):
    """peggedUSD amount from a DefiLlama circulating object, or None."""
    if not isinstance(d, dict):
        return None
    v = _num(d.get("peggedUSD"))
    return v if v is not None and v >= 0 else None



def _int_str(v):
    if isinstance(v, bool):
        return None
    if isinstance(v, int):
        n = v
    elif isinstance(v, str) and re.fullmatch(r"[0-9]{1,3}", v):
        n = int(v)
    else:
        return None
    return n if 0 <= n <= 100 else None


def _label(n):
    if n <= 24:
        return "Extreme Fear"
    if n <= 44:
        return "Fear"
    if n <= 55:
        return "Neutral"
    if n <= 74:
        return "Greed"
    return "Extreme Greed"


def validate(data):
    """Return newest-first list of (value, timestamp). Any bad row makes the result unknown."""
    if not isinstance(data, dict) or not isinstance(data.get("data"), list) or not data["data"]:
        raise InvalidData("bad data")
    meta = data.get("metadata")
    if isinstance(meta, dict) and meta.get("error") not in (None, ""):
        raise InvalidData("api error")
    rows = []
    for d in data["data"]:
        if not isinstance(d, dict):
            raise InvalidData("bad row")
        v = _int_str(d.get("value"))
        ts = d.get("timestamp")
        if isinstance(ts, str) and re.fullmatch(r"[0-9]{9,11}", ts):
            ts = int(ts)
        if v is None or not isinstance(ts, int) or isinstance(ts, bool) or ts <= 0:
            raise InvalidData("bad value")
        rows.append((v, ts))
    ts_list = [t for _, t in rows]
    if ts_list != sorted(ts_list, reverse=True) or len(set(ts_list)) != len(ts_list):
        raise InvalidData("not newest first")
    _check_fresh(rows)
    return rows


FUTURE_SKEW = 3600  # L1: a timestamp more than 1 hour ahead of now is rejected


def _utc_day(ts):
    return int(ts) // 86400


def _check_fresh(rows, now=None):
    """L1: reject data whose newest point is in the future or more than 3 days old. Also run when serving cached data."""
    now = time.time() if now is None else now
    newest = rows[0][1]
    if newest > now + FUTURE_SKEW or _utc_day(newest) > _utc_day(now):
        raise InvalidData("future")
    if now - newest > 3 * 86400:
        raise InvalidData("stale")


def _load():
    ttl = float(cfg().get("cache_seconds", 600))
    with _lock:
        hit = _cache.get("fng")
        if hit and time.time() - hit[0] < ttl:
            _check_fresh(hit[1])  # L1: recheck freshness when serving cached data
            return hit[1]
        failed = _fail.get("fng")
        if failed and time.time() - failed < FAIL_TTL:
            raise FetchFailed("fng")
    wait = _remaining()
    if wait <= 0 or not _fetch_lock.acquire(timeout=wait):
        raise TimeoutError("fear greed check deadline")
    try:
        with _lock:
            hit = _cache.get("fng")
            if hit and time.time() - hit[0] < ttl:
                _check_fresh(hit[1])  # L1: recheck freshness when serving cached data
                return hit[1]
            failed = _fail.get("fng")
            if failed and time.time() - failed < FAIL_TTL:
                raise FetchFailed("fng")
        try:
            rows = validate(_fetch(URL))
        except Exception:
            with _lock:
                _fail["fng"] = time.time()
            raise
        with _lock:
            _fail.pop("fng", None)
            _cache["fng"] = (time.time(), rows, ttl)
        return rows
    finally:
        _fetch_lock.release()


def clear_cache():
    with _lock:
        _cache.clear()
        _fail.clear()


def _day(ts):
    return time.strftime("%b %d", time.gmtime(ts))


def _cache_note():
    mins = float(cfg().get("cache_seconds", 600)) / 60.0
    if mins >= 1:
        return "This result can be up to %d minute%s old." % (round(mins), "" if round(mins) == 1 else "s")
    return "This result can be up to %d seconds old." % round(mins * 60)


def answer(rest):
    if str(rest or "").strip():
        return ICON + " Send just /feargreed, with nothing after it.\n\n" + NFA
    _deadline.at = time.monotonic() + CHECK_DEADLINE
    try:
        rows = _load()
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("fear_greed failed: %s\n" % type(e).__name__)
        return UNKNOWN
    finally:
        _deadline.at = None
    # L1: label by each point's actual UTC date, relative to the current UTC day.
    now = time.time()
    today_day = _utc_day(now)
    by_day = {}
    for v, ts in rows:
        by_day.setdefault(_utc_day(ts), (v, ts))
    newest = rows[0]
    lines = [ICON + " Crypto Fear & Greed", ""]
    if _utc_day(newest[1]) == today_day:
        lines.append("Today (%s UTC): %d out of 100, %s" % (_day(newest[1]), newest[0], _label(newest[0])))
    else:
        lines.append("Latest (%s UTC): %d out of 100, %s (no value for today yet)" % (_day(newest[1]), newest[0], _label(newest[0])))
        if today_day not in by_day:
            lines.append("Today: unknown")
    y = by_day.get(today_day - 1)
    if y is not None:
        line = "Yesterday (%s UTC): %d, %s" % (_day(y[1]), y[0], _label(y[0]))
        t = by_day.get(today_day)
        if t is not None:
            diff = t[0] - y[0]
            move = "same as yesterday" if diff == 0 else ("up %d from yesterday" % diff if diff > 0 else "down %d from yesterday" % -diff)
            line += " (%s)" % move
        lines.append(line)
    else:
        lines.append("Yesterday: unknown")
    w = by_day.get(today_day - 7)
    if w is not None:
        lines.append("A week ago (%s UTC): %d, %s" % (_day(w[1]), w[0], _label(w[0])))
    else:
        lines.append("A week ago: unknown")
    lines.append("")
    lines.append("0 means extreme fear and 100 means extreme greed. It describes the mood of the crypto market. "
                 "It is not a prediction and not advice to buy or sell.")
    lines.append(_cache_note())
    lines.append("Source: alternative.me")
    lines.append("")
    lines.append(NFA)
    return "\n".join(lines)


def _work(B, msg, rest, private):
    try:
        text = answer(rest)
    except Exception as e:  # noqa: BLE001
        B.log("fear_greed_error", error=type(e).__name__)
        text = UNKNOWN
    GB.send(B, msg, text, private, "command:/feargreed")


def _pasted_secret(rest):
    s = str(rest or "").strip()
    if not s:
        return False
    try:
        import dm_secret_guard
        if dm_secret_guard._strict_secret(s):
            return True
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("fear_greed strict secret check failed: %s\n" % type(e).__name__)
    try:
        return bool(GB.is_secret(s))
    except Exception:  # noqa: BLE001
        return len(s.split()) >= 12


def run_secret_refusal(B, msg, private):
    GB.delete(B, msg, private, "fear_greed_secret_paste")
    B.log("fear_greed_secret_refused", private=private)
    GB.send(B, msg, "STOP. That looks like a seed phrase or private key. I deleted it if I could. "
            "Never share it with anyone, not even a bot. If you pasted it anywhere online, move your funds to a new wallet.",
            private, "fear_greed_secret_warning")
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
            GB.send(B, msg, "One moment, please. Try again in a few seconds.", private, "fear_greed_cooldown")
        return True
    if not JOBS.try_start(_work, (B, msg, rest, private), sync=SYNC):
        GB.send(B, msg, ICON + " Crypto Fear & Greed is busy right now. Please try again in a minute.", private,
                "fear_greed_busy")
    return True
