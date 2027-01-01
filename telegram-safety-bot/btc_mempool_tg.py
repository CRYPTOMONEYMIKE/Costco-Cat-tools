#!/usr/bin/env python3
"""/btcmempool Bitcoin Mempool Backlog for the Costco Cat group (Dec 30 2026).

Shows how many Bitcoin transactions are waiting to be confirmed, and how big that waiting list is.
/btcmempool
The /tools button shows the result straight away.
Free public mempool.space API only, no Helius, read-only, stores no member data.
Downloads are bounded (size cap, one overall deadline, same-host redirects only, time left checked on redirects).
Missing, malformed or implausible data is shown as "unknown", never as a made-up number.
Moderation: this tool never exempts anything from moderation (mod_input_ok is always False).
Config: config.json -> "btc_mempool": {"mode": "off|admins|public", "user_cooldown_seconds": 10, "cache_seconds": 600}.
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
KEY = "btcmempool"
CFG_PATH = os.path.join(HERE, "config.json")
DEFAULTS = {"mode": "off", "user_cooldown_seconds": 10, "cache_seconds": 600}
LIMITS = {"user_cooldown_seconds": (0.0, 3600.0), "cache_seconds": (60.0, 21600.0)}
MOD_EXEMPT = False
RUN_ON_OPEN = True
COMMANDS = ("btcmempool",)
MENU_BUTTON = {"text": "\U0001F4E5 Bitcoin Mempool Backlog", "callback_data": "btcmempool:open"}
ICON = "\U0001F4E5"
NFA = "NFA \u00B7 DYOR \U0001F431\U0001F6E1\uFE0F"
HOST = "mempool.space"
URL = "https://mempool.space/api/mempool"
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

USAGE = ICON + " Bitcoin Mempool Backlog\n\nSend just /btcmempool, with nothing after it."
UNKNOWN = ICON + " I couldn't check the Bitcoin mempool right now, so this is unknown. Please try again in a few minutes.\n\n" + NFA


def cfg():
    c = dict(DEFAULTS)
    try:
        with open(CFG_PATH, encoding="utf-8") as f:
            top = json.load(f)
        section = top.get("btc_mempool") if isinstance(top, dict) else None
        if isinstance(section, dict):
            c.update(section)
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("btc_mempool config read failed: %s\n" % type(e).__name__)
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
            raise urllib.error.HTTPError(newurl, code, "redirect outside mempool.space refused", headers, fp)
        new = super().redirect_request(req, fp, code, msg, headers, newurl)
        left = _remaining()
        if left <= 0:
            raise DeadlineHit("bitcoin mempool check deadline")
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
    req = urllib.request.Request(url, headers={"User-Agent": "CostcoCat-btc-mempool/1.0", "Accept": "application/json"})
    deadline = time.monotonic() + max(0.0, min(CHECK_DEADLINE, _remaining()))
    left = deadline - time.monotonic()
    if left <= 0:
        raise DeadlineHit("bitcoin mempool check deadline")
    buf = bytearray()
    with _OPENER.open(req, timeout=min(10.0, left)) as r:  # noqa: S310 - fixed https host, redirects checked first
        if not _ok_url(r.geturl()):
            raise ValueError("redirected")
        while True:
            if time.monotonic() > deadline:
                raise DeadlineHit("bitcoin mempool download deadline")
            chunk = r.read1(CHUNK) if hasattr(r, "read1") else r.read(CHUNK)
            if not chunk:
                break
            buf += chunk
            if len(buf) > MAX_BYTES:
                raise ValueError("too big")
        if time.monotonic() > deadline:
            raise DeadlineHit("bitcoin mempool download deadline")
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
        raise DeadlineHit("bitcoin mempool check deadline")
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




MAX_COUNT = 5_000_000
MAX_VSIZE = 5_000_000_000
MAX_FEE = 100_000_000_000  # sats


def _int(v):
    if isinstance(v, bool) or not isinstance(v, int):
        return None
    return v


def parse_mempool(d):
    count = _int(d.get("count"))
    vsize = _int(d.get("vsize"))
    fee = _int(d.get("total_fee"))
    if count is None or not 0 <= count <= MAX_COUNT:
        raise InvalidData("count")
    if vsize is None or not 0 <= vsize <= MAX_VSIZE:
        raise InvalidData("vsize")
    if fee is None or not 0 <= fee <= MAX_FEE:
        raise InvalidData("fee")
    if count == 0 and (vsize != 0 or fee != 0):
        raise InvalidData("empty mismatch")
    if count > 0 and vsize == 0:
        raise InvalidData("size missing")
    return {"count": count, "vsize": vsize, "fee": fee}


def _blocks(vsize):
    # A Bitcoin block holds about 1,000,000 vbytes of transactions.
    return vsize / 1_000_000



def _retrieved_line():
    with _lock:
        times = [hit[0] for hit in _cache.values() if hit and len(hit) >= 2]
    if not times:
        return None
    from datetime import datetime
    from zoneinfo import ZoneInfo
    when = datetime.fromtimestamp(max(times), ZoneInfo("America/Dawson_Creek"))
    return "Retrieved: %s PT" % when.strftime("%d %b %Y, %I:%M %p").replace(" 0", " ")


def render(a):
    blocks = _blocks(a["vsize"])
    if a["count"] == 0:
        level = "The waiting list is empty right now."
    elif blocks < 2:
        level = "The waiting list is short. Most transactions should confirm soon if they pay the usual fee."
    elif blocks < 10:
        level = "The waiting list is moderate. Some transactions may wait a few blocks."
    else:
        level = "The waiting list is long. Transactions that pay a low fee may wait a while."
    lines = [ICON + " Bitcoin Mempool Backlog", "",
             "Transactions waiting: %s" % format(a["count"], ","),
             "Size of the waiting list: %s vbytes" % format(a["vsize"], ","),
             "About %.1f blocks of transactions are waiting" % blocks,
             "Fees offered by waiting transactions: %s sats" % format(a["fee"], ","),
             "",
             level,
             "The mempool is the list of Bitcoin transactions that are not confirmed yet. "
             "This does not say where the Bitcoin price will go.",
             "This is not advice.",
    ]
    retrieved = _retrieved_line()
    if retrieved:
        lines.append(retrieved)
    lines += ["Source: mempool.space", "", NFA]
    return "\n".join(lines)


def answer(rest):
    if str(rest or "").strip():
        return ICON + " Send just /btcmempool, with nothing after it.\n\n" + NFA
    _deadline.at = time.monotonic() + CHECK_DEADLINE
    try:
        a = parse_mempool(_json(URL))
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("btc_mempool failed: %s\n" % type(e).__name__)
        return UNKNOWN
    finally:
        _deadline.at = None
    return render(a)


def _work(B, msg, rest, private):
    try:
        text = answer(rest)
    except Exception as e:  # noqa: BLE001
        B.log("btc_mempool_error", error=type(e).__name__)
        text = UNKNOWN
    GB.send(B, msg, text, private, "command:/btcmempool")


def _pasted_secret(rest):
    s = str(rest or "").strip()
    if not s:
        return False
    try:
        import dm_secret_guard
        if dm_secret_guard._strict_secret(s):
            return True
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("btc_mempool strict secret check failed: %s\n" % type(e).__name__)
    try:
        return bool(dm_secret_guard._last_resort(s))
    except Exception:  # noqa: BLE001
        return len(s.split()) >= 12


def run_secret_refusal(B, msg, private):
    GB.delete(B, msg, private, "btc_mempool_secret_paste")
    B.log("btc_mempool_secret_refused", private=private)
    GB.send(B, msg, "STOP. That looks like a seed phrase or private key. I deleted it if I could. "
            "Never share it with anyone, not even a bot. Bitcoin Mempool Backlog does not need anything after the command.",
            private, "btc_mempool_secret_warning")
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
            GB.send(B, msg, "One moment, please. Try again in a few seconds.", private, "btc_mempool_cooldown")
        return True
    if not JOBS.try_start(_work, (B, msg, rest, private), sync=SYNC):
        GB.send(B, msg, ICON + " Bitcoin Mempool Backlog is busy right now. Please try again in a minute.", private,
                "btc_mempool_busy")
    return True
