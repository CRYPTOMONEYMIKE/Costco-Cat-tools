#!/usr/bin/env python3
"""/miningpools Bitcoin Mining Pools for the Costco Cat group (Dec 30 2026).

Shows which mining pools found the most Bitcoin blocks in the last week, and how concentrated that is.
/miningpools
The /tools button shows the result straight away.
Free public mempool.space API only, no Helius, read-only, stores no member data.
Downloads are bounded (size cap, one overall deadline, same-host redirects only, time left checked on redirects).
Missing, malformed or implausible data is shown as "unknown", never as a made-up number.
Moderation: this tool never exempts anything from moderation (mod_input_ok is always False).
Config: config.json -> "mining_pools": {"mode": "off|admins|public", "user_cooldown_seconds": 10, "cache_seconds": 600}.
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
KEY = "miningpools"
CFG_PATH = os.path.join(HERE, "config.json")
DEFAULTS = {"mode": "off", "user_cooldown_seconds": 10, "cache_seconds": 600}
LIMITS = {"user_cooldown_seconds": (0.0, 3600.0), "cache_seconds": (60.0, 21600.0)}
MOD_EXEMPT = False
RUN_ON_OPEN = True
COMMANDS = ("miningpools",)
MENU_BUTTON = {"text": "\u26CF\uFE0F Bitcoin Mining Pools", "callback_data": "miningpools:open"}
ICON = "\u26CF\uFE0F"
NFA = "NFA \u00B7 DYOR \U0001F431\U0001F6E1\uFE0F"
HOST = "mempool.space"
URL = "https://mempool.space/api/v1/mining/pools/1w"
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

USAGE = ICON + " Bitcoin Mining Pools\n\nSend just /miningpools, with nothing after it."
UNKNOWN = ICON + " I couldn't check Bitcoin mining pools right now, so this is unknown. Please try again in a few minutes.\n\n" + NFA


def cfg():
    c = dict(DEFAULTS)
    try:
        with open(CFG_PATH, encoding="utf-8") as f:
            top = json.load(f)
        section = top.get("mining_pools") if isinstance(top, dict) else None
        if isinstance(section, dict):
            c.update(section)
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("mining_pools config read failed: %s\n" % type(e).__name__)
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
            raise DeadlineHit("mining pools check deadline")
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
    req = urllib.request.Request(url, headers={"User-Agent": "CostcoCat-mining-pools/1.0", "Accept": "application/json"})
    deadline = time.monotonic() + max(0.0, min(CHECK_DEADLINE, _remaining()))
    left = deadline - time.monotonic()
    if left <= 0:
        raise DeadlineHit("mining pools check deadline")
    buf = bytearray()
    with _OPENER.open(req, timeout=min(10.0, left)) as r:  # noqa: S310 - fixed https host, redirects checked first
        if not _ok_url(r.geturl()):
            raise ValueError("redirected")
        while True:
            if time.monotonic() > deadline:
                raise DeadlineHit("mining pools download deadline")
            chunk = r.read1(CHUNK) if hasattr(r, "read1") else r.read(CHUNK)
            if not chunk:
                break
            buf += chunk
            if len(buf) > MAX_BYTES:
                raise ValueError("too big")
        if time.monotonic() > deadline:
            raise DeadlineHit("mining pools download deadline")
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
        raise DeadlineHit("mining pools check deadline")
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



import re

NAME_OK = re.compile(r"^[A-Za-z0-9 ._()&'+/-]{1,40}$")
MIN_BLOCKS = 200
MAX_BLOCKS = 4000
MAX_POOLS = 80


def _int(v):
    if isinstance(v, bool) or not isinstance(v, int):
        return None
    return v


def parse_pools(d):
    pools = d.get("pools")
    total = _int(d.get("blockCount"))
    if not isinstance(pools, list) or not pools or len(pools) > MAX_POOLS:
        raise InvalidData("pools")
    if total is None or not MIN_BLOCKS <= total <= MAX_BLOCKS:
        raise InvalidData("block count")
    rows = []
    seen = set()
    summed = 0
    for p in pools:
        if not isinstance(p, dict):
            raise InvalidData("pool")
        name = p.get("name")
        blocks = _int(p.get("blockCount"))
        if not isinstance(name, str) or not NAME_OK.match(name.strip()):
            raise InvalidData("name")
        name = name.strip()
        if name.lower() in seen:
            raise InvalidData("duplicate pool")
        seen.add(name.lower())
        if blocks is None or blocks < 0 or blocks > total:
            raise InvalidData("pool blocks")
        summed += blocks
        rows.append((name, blocks))
    if summed != total:
        raise InvalidData("pool blocks do not add up")
    rows = [r for r in rows if r[1] > 0]
    if not rows:
        raise InvalidData("no blocks")
    rows.sort(key=lambda r: (-r[1], r[0].lower()))
    hr = d.get("lastEstimatedHashrate1w")
    hashrate = None
    if isinstance(hr, (int, float)) and not isinstance(hr, bool):
        try:
            h = float(hr)
        except (OverflowError, ValueError):
            h = None
        if h is not None and math.isfinite(h) and 1e18 <= h <= 1e24:
            hashrate = h
    return {"rows": rows, "total": total, "hashrate": hashrate}


def _share(blocks, total):
    return 100.0 * blocks / total


def _hashrate(h):
    eh = h / 1e18
    if eh >= 1000:
        return "%.2f ZH/s" % (eh / 1000)
    return "%.0f EH/s" % eh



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
    rows, total = a["rows"], a["total"]
    known = [r for r in rows if r[0].lower() != "unknown"]
    unknown_blocks = sum(b for n, b in rows if n.lower() == "unknown")
    lines = [ICON + " Bitcoin Mining Pools", "",
             "Blocks found in the last 7 days: %s" % format(total, ","),
             "Mining pools that found blocks: %s" % len(known), ""]
    if unknown_blocks:
        lines.append("Unidentified blocks: %s" % format(unknown_blocks, ","))
        lines.append("")
    lines.append("Top pools by blocks found:")
    shown = 0
    for name, blocks in rows:
        if shown >= 8:
            break
        label = "Unknown (unidentified blocks)" if name.lower() == "unknown" else name
        shown += 1
        lines.append("%d. %s: %s blocks (%.1f%%)" % (shown, label, format(blocks, ","), _share(blocks, total)))
    top3 = sum(b for _n, b in known[:3])
    lines += ["", "Top 3 pools together: %.1f%% of blocks" % _share(top3, total)]
    if a["hashrate"] is not None:
        lines.append("Estimated network hashrate, 1 week: %s" % _hashrate(a["hashrate"]))
    lines += ["",
              "A mining pool is a group of miners who share the blocks they find. "
              "A high share for a few pools means block production is concentrated, but it does not say where the Bitcoin price will go.",
              "This is not advice.",
    ]
    retrieved = _retrieved_line()
    if retrieved:
        lines.append(retrieved)
    lines += ["Source: mempool.space", "", NFA]
    return "\n".join(lines)


def answer(rest):
    if str(rest or "").strip():
        return ICON + " Send just /miningpools, with nothing after it.\n\n" + NFA
    _deadline.at = time.monotonic() + CHECK_DEADLINE
    try:
        a = parse_pools(_json(URL))
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("mining_pools failed: %s\n" % type(e).__name__)
        return UNKNOWN
    finally:
        _deadline.at = None
    return render(a)


def _work(B, msg, rest, private):
    try:
        text = answer(rest)
    except Exception as e:  # noqa: BLE001
        B.log("mining_pools_error", error=type(e).__name__)
        text = UNKNOWN
    GB.send(B, msg, text, private, "command:/miningpools")


def _pasted_secret(rest):
    s = str(rest or "").strip()
    if not s:
        return False
    try:
        import dm_secret_guard
        if dm_secret_guard._strict_secret(s):
            return True
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("mining_pools strict secret check failed: %s\n" % type(e).__name__)
    try:
        return bool(dm_secret_guard._last_resort(s))
    except Exception:  # noqa: BLE001
        return len(s.split()) >= 12


def run_secret_refusal(B, msg, private):
    GB.delete(B, msg, private, "mining_pools_secret_paste")
    B.log("mining_pools_secret_refused", private=private)
    GB.send(B, msg, "STOP. That looks like a seed phrase or private key. I deleted it if I could. "
            "Never share it with anyone, not even a bot. Bitcoin Mining Pools does not need anything after the command.",
            private, "mining_pools_secret_warning")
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
            GB.send(B, msg, "One moment, please. Try again in a few seconds.", private, "mining_pools_cooldown")
        return True
    if not JOBS.try_start(_work, (B, msg, rest, private), sync=SYNC):
        GB.send(B, msg, ICON + " Bitcoin Mining Pools is busy right now. Please try again in a minute.", private,
                "mining_pools_busy")
    return True
