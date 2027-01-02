#!/usr/bin/env python3
"""/marketoverview Crypto Market Overview for the Costco Cat group (Dec 30 2026).

Shows the total crypto market value, its 24h change, Bitcoin dominance, and 24h trading volume.
/marketoverview
The /tools button shows the result straight away.
Free public CoinPaprika global API only, no Helius, read-only, stores no member data.
Downloads are bounded (size cap, one overall deadline, same-host redirects only, time left checked on redirects).
Missing, malformed or implausible data is shown as "unknown", never as a made-up number.
Moderation: this tool never exempts anything from moderation (mod_input_ok is always False).
Config: config.json -> "market_overview": {"mode": "off|admins|public", "user_cooldown_seconds": 10, "cache_seconds": 600}.
"""
import json
import math
import os
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

import guided_base as GB

HERE = os.path.dirname(os.path.abspath(__file__))
KEY = "marketoverview"
CFG_PATH = os.path.join(HERE, "config.json")
DEFAULTS = {"mode": "off", "user_cooldown_seconds": 10, "cache_seconds": 600}
LIMITS = {"user_cooldown_seconds": (0.0, 3600.0), "cache_seconds": (60.0, 21600.0)}
MOD_EXEMPT = False
RUN_ON_OPEN = True
COMMANDS = ("marketoverview",)
MENU_BUTTON = {"text": "\U0001F30D Crypto Market Overview", "callback_data": "marketoverview:open"}
ICON = "\U0001F30D"
NFA = "NFA \u00B7 DYOR \U0001F431\U0001F6E1\uFE0F"
HOST = "api.coinpaprika.com"
URL = "https://api.coinpaprika.com/v1/global"
MAX_BYTES = 200_000
CHECK_DEADLINE = 20.0
CHUNK = 65536
JOBS = GB.Jobs(max_running=2, max_waiting=6)
COOL = GB.Cooldown()
SYNC = False
FETCH_FN = None      # test hook: FETCH_FN(url) -> JSON text
PART_FAIL_TTL = 60.0
_deadline = threading.local()
_cache = {}
_fail = {}
_lock = threading.Lock()
_fetch_lock = threading.Lock()

USAGE = ICON + " Crypto Market Overview\n\nSend just /marketoverview, with nothing after it."
UNKNOWN = ICON + " I couldn't check the crypto market right now, so this is unknown. Please try again in a few minutes.\n\n" + NFA


def cfg():
    c = dict(DEFAULTS)
    try:
        with open(CFG_PATH, encoding="utf-8") as f:
            top = json.load(f)
        section = top.get("market_overview") if isinstance(top, dict) else None
        if isinstance(section, dict):
            c.update(section)
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("market_overview config read failed: %s\n" % type(e).__name__)
    for key, (lo, hi) in LIMITS.items():
        v = c.get(key)
        ok = isinstance(v, (int, float)) and not isinstance(v, bool)
        try:
            ok = ok and math.isfinite(v)
        except OverflowError:
            ok = False
        if not ok:
            c[key] = DEFAULTS[key]
        else:
            c[key] = min(hi, max(lo, float(v)))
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


class NotFound(Exception):
    pass


class Ambiguous(Exception):
    def __init__(self, options):
        super().__init__("ambiguous")
        self.options = options


class DeadlineHit(TimeoutError):
    """Our own overall deadline ran out. A plain TimeoutError is a slow source."""


def _remaining():
    d = getattr(_deadline, "at", None)
    return CHECK_DEADLINE if d is None else d - time.monotonic()


def _ok_url(url):
    try:
        parts = urllib.parse.urlsplit(url)
        if parts.scheme != "https" or (parts.hostname or "").lower() not in (HOST,):
            return False
        if parts.username is not None or parts.password is not None or "@" in parts.netloc:
            return False
        return parts.port in (None, 443)
    except ValueError:
        return False


class _SameHostRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not _ok_url(newurl):
            raise urllib.error.HTTPError(newurl, code, "redirect outside api.coinpaprika.com refused", headers, fp)
        new = super().redirect_request(req, fp, code, msg, headers, newurl)
        left = _remaining()
        if left <= 0:
            raise DeadlineHit("market overview check deadline")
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
    req = urllib.request.Request(url, headers={"User-Agent": "CostcoCat-market-overview/1.0", "Accept": "application/json"})
    deadline = time.monotonic() + max(0.0, min(CHECK_DEADLINE, _remaining()))
    left = deadline - time.monotonic()
    if left <= 0:
        raise DeadlineHit("market overview check deadline")
    buf = bytearray()
    with _OPENER.open(req, timeout=min(10.0, left)) as r:  # noqa: S310 - fixed https host, redirects checked first
        if not _ok_url(r.geturl()):
            raise ValueError("redirected")
        while True:
            if time.monotonic() > deadline:
                raise DeadlineHit("market overview download deadline")
            chunk = r.read1(CHUNK) if hasattr(r, "read1") else r.read(CHUNK)
            if not chunk:
                break
            buf += chunk
            if len(buf) > MAX_BYTES:
                raise ValueError("too big")
        if time.monotonic() > deadline:
            raise DeadlineHit("market overview download deadline")
    return bytes(buf).decode("utf-8", errors="replace")


def _json(url):
    ttl = float(cfg().get("cache_seconds", 600))

    def cached():
        hit = _cache.get(url)
        if hit and time.time() - hit[0] < min(hit[2], ttl):
            return hit[1]
        return None

    with _lock:
        hit = cached()
        if hit is not None:
            return hit
        failed = _fail.get(url)
        if failed and time.time() - failed < PART_FAIL_TTL:
            raise FetchFailed("cached failure")
    wait = _remaining()
    if wait <= 0 or not _fetch_lock.acquire(timeout=wait):
        raise DeadlineHit("market overview check deadline")
    try:
        with _lock:
            hit = cached()
            if hit is not None:
                return hit
            failed = _fail.get(url)
            if failed and time.time() - failed < PART_FAIL_TTL:
                raise FetchFailed("cached failure")
        try:
            data = json.loads(_fetch(url))
            if not isinstance(data, dict):
                raise InvalidData("not an object")
        except Exception as e:
            if not isinstance(e, DeadlineHit):
                with _lock:
                    _fail[url] = time.time()
            raise
        with _lock:
            _fail.pop(url, None)
            if len(_cache) > 200:
                _cache.clear()
            _cache[url] = (time.time(), data, ttl)
        return data
    finally:
        _fetch_lock.release()


class FetchFailed(Exception):
    pass


def clear_cache():
    with _lock:
        _cache.clear()
        _fail.clear()


MAX_AGE = 6 * 3600      # older than 6 hours is stale
MAX_FUTURE = 3600       # more than 1 hour ahead is bad
MAX_CAP = 1e15          # $1 quadrillion, far above any real market value


def _num(v):
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    try:
        f = float(v)
    except (OverflowError, ValueError):
        return None
    return f if math.isfinite(f) else None


def parse_global(d, now=None):
    now = time.time() if now is None else now
    cap = _num(d.get("market_cap_usd"))
    vol = _num(d.get("volume_24h_usd"))
    btc = _num(d.get("bitcoin_dominance_percentage"))
    chg = _num(d.get("market_cap_change_24h"))
    vchg = _num(d.get("volume_24h_change_24h"))
    upd = _num(d.get("last_updated"))
    coins = _num(d.get("cryptocurrencies_number"))
    if cap is None or cap <= 0 or cap > MAX_CAP:
        raise InvalidData("market cap")
    if vol is None or vol < 0 or vol > MAX_CAP:
        raise InvalidData("volume")
    if btc is None or not 0 < btc <= 100:
        raise InvalidData("dominance")
    if chg is not None and abs(chg) > 100:
        raise InvalidData("change")
    if upd is None or upd <= 0:
        raise InvalidData("updated")
    if now - upd > MAX_AGE or upd - now > MAX_FUTURE:
        raise InvalidData("stale or future")
    return {"cap": cap, "vol": vol, "btc": btc, "chg": chg, "vchg": vchg, "upd": upd, "coins": coins}


def _money(v):
    if v >= 1e12:
        return "$%.2f trillion" % (v / 1e12)
    if v >= 1e9:
        return "$%.2f billion" % (v / 1e9)
    if v >= 1e6:
        return "$%.2f million" % (v / 1e6)
    return "$%.0f" % v


def _pct(v):
    if v is None:
        return "unknown"
    return "%+.1f%%" % v if v else "0.0%"


def render(a):
    from datetime import datetime
    from zoneinfo import ZoneInfo
    when = datetime.fromtimestamp(a["upd"], ZoneInfo("America/Vancouver")).strftime("%d %b %Y, %-I:%M %p PT")
    lines = [ICON + " Crypto Market Overview", "",
             "Total crypto market value: %s" % _money(a["cap"]),
             "Change over the last 24 hours: %s" % _pct(a["chg"]),
             "Bitcoin dominance: %.1f%%" % a["btc"],
             "24h trading volume: %s (change %s)" % (_money(a["vol"]), _pct(a["vchg"]))]
    if a["coins"] is not None and a["coins"] > 0:
        lines.append("Coins tracked: %s" % format(int(a["coins"]), ","))
    lines += ["",
              "Bitcoin dominance is Bitcoin's share of the total crypto market value. "
              "Market value and volume do not say where prices will go.",
              "This is not advice.",
              "Data updated: %s" % when,
              "Source: CoinPaprika", "", NFA]
    return "\n".join(lines)


def answer(rest):
    if str(rest or "").strip():
        return ICON + " Send just /marketoverview, with nothing after it.\n\n" + NFA
    _deadline.at = time.monotonic() + CHECK_DEADLINE
    try:
        a = parse_global(_json(URL))
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("market_overview failed: %s\n" % type(e).__name__)
        return UNKNOWN
    finally:
        _deadline.at = None
    return render(a)


def _work(B, msg, rest, private):
    try:
        text = answer(rest)
    except Exception as e:  # noqa: BLE001
        B.log("market_overview_error", error=type(e).__name__)
        text = UNKNOWN
    GB.send(B, msg, text, private, "command:/marketoverview")


def _pasted_secret(rest):
    s = str(rest or "").strip()
    if not s:
        return False
    try:
        import dm_secret_guard
        if dm_secret_guard._strict_secret(s):
            return True
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("market_overview strict secret check failed: %s\n" % type(e).__name__)
    try:
        return bool(dm_secret_guard._last_resort(s))
    except Exception:  # noqa: BLE001
        return len(s.split()) >= 12


def run_secret_refusal(B, msg, private):
    GB.delete(B, msg, private, "market_overview_secret_paste")
    B.log("market_overview_secret_refused", private=private)
    GB.send(B, msg, "STOP. That looks like a seed phrase or private key. I deleted it if I could. "
            "Never share it with anyone, not even a bot. Crypto Market Overview does not need anything after the command.",
            private, "market_overview_secret_warning")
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
            GB.send(B, msg, "One moment, please. Try again in a few seconds.", private, "market_overview_cooldown")
        return True
    if not JOBS.try_start(_work, (B, msg, rest, private), sync=SYNC):
        GB.send(B, msg, ICON + " Crypto Market Overview is busy right now. Please try again in a minute.", private,
                "market_overview_busy")
    return True
