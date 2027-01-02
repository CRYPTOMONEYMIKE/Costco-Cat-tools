#!/usr/bin/env python3
"""/stablechains Stablecoin Chains for the Costco Cat group (Dec 30 2026).

Shows which blockchains hold the most dollar stablecoins, and each chain's share of the total.
/stablechains
The /tools button shows the result straight away.
Free public DefiLlama API only, no Helius, read-only, stores no member data.
Downloads are bounded (size cap, one overall deadline, same-host redirects only, time left checked on redirects).
Missing, malformed or implausible data is shown as "unknown", never as a made-up number.
Moderation: this tool never exempts anything from moderation (mod_input_ok is always False).
Config: config.json -> "stable_chains": {"mode": "off|admins|public", "user_cooldown_seconds": 10, "cache_seconds": 600}.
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
KEY = "stablechains"
CFG_PATH = os.path.join(HERE, "config.json")
DEFAULTS = {"mode": "off", "user_cooldown_seconds": 10, "cache_seconds": 600}
LIMITS = {"user_cooldown_seconds": (0.0, 3600.0), "cache_seconds": (60.0, 21600.0)}
MOD_EXEMPT = False
RUN_ON_OPEN = True
COMMANDS = ("stablechains",)
MENU_BUTTON = {"text": "\U0001F4B5 Stablecoin Chains", "callback_data": "stablechains:open"}
ICON = "\U0001F4B5"
NFA = "NFA \u00B7 DYOR \U0001F431\U0001F6E1\uFE0F"
HOST = "stablecoins.llama.fi"
URL = "https://stablecoins.llama.fi/stablecoinchains"
MAX_BYTES = 400_000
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

USAGE = ICON + " Stablecoin Chains\n\nSend just /stablechains, with nothing after it."
UNKNOWN = ICON + " I couldn't check stablecoin chains right now, so this is unknown. Please try again in a few minutes.\n\n" + NFA


def cfg():
    c = dict(DEFAULTS)
    try:
        with open(CFG_PATH, encoding="utf-8") as f:
            top = json.load(f)
        section = top.get("stable_chains") if isinstance(top, dict) else None
        if isinstance(section, dict):
            c.update(section)
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("stable_chains config read failed: %s\n" % type(e).__name__)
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
            raise urllib.error.HTTPError(newurl, code, "redirect outside stablecoins.llama.fi refused", headers, fp)
        new = super().redirect_request(req, fp, code, msg, headers, newurl)
        left = _remaining()
        if left <= 0:
            raise DeadlineHit("stablecoin chains check deadline")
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
    req = urllib.request.Request(url, headers={"User-Agent": "CostcoCat-stable-chains/1.0", "Accept": "application/json"})
    deadline = time.monotonic() + max(0.0, min(CHECK_DEADLINE, _remaining()))
    left = deadline - time.monotonic()
    if left <= 0:
        raise DeadlineHit("stablecoin chains check deadline")
    buf = bytearray()
    with _OPENER.open(req, timeout=min(10.0, left)) as r:  # noqa: S310 - fixed https host, redirects checked first
        if not _ok_url(r.geturl()):
            raise ValueError("redirected")
        while True:
            if time.monotonic() > deadline:
                raise DeadlineHit("stablecoin chains download deadline")
            chunk = r.read1(CHUNK) if hasattr(r, "read1") else r.read(CHUNK)
            if not chunk:
                break
            buf += chunk
            if len(buf) > MAX_BYTES:
                raise ValueError("too big")
        if time.monotonic() > deadline:
            raise DeadlineHit("stablecoin chains download deadline")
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
        raise DeadlineHit("stablecoin chains check deadline")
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
            if not isinstance(data, list):
                raise InvalidData("not a list")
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
MAX_CHAINS = 2000
MAX_TVL = 1e13


def _num(v):
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    try:
        f = float(v)
    except (OverflowError, ValueError):
        return None
    return f if math.isfinite(f) else None



def _clean_name(name):
    import re as _re
    name = _re.sub(r"<[^>]*>", " ", name)
    cleaned = "".join(ch if ch.isalnum() or ch in " ._()&'+/-" else " " for ch in name)
    return " ".join(cleaned.split())[:40] or "Unnamed chain"


def parse_chains(d):
    if not isinstance(d, list) or not d or len(d) > MAX_CHAINS:
        raise InvalidData("chains")
    rows = []
    seen = set()
    seen_orig = set()
    skipped = 0
    for item in d:
        if not isinstance(item, dict):
            raise InvalidData("chain")
        name = item.get("name")
        circ = item.get("totalCirculatingUSD")
        if circ is None:
            continue   # no dollar stablecoins on this chain
        if not isinstance(circ, dict):
            # Fix-check L7: a present but malformed value (string, list, number) is counted and reported.
            skipped += 1
            continue
        if "peggedUSD" not in circ or circ.get("peggedUSD") is None:
            continue
        tvl = _num(circ.get("peggedUSD"))
        if tvl is None or tvl < 0 or tvl > MAX_TVL:
            skipped += 1
            continue
        if not isinstance(name, str) or not name.strip():
            missing_name = True
            # Fix-check L6: a valid value with no name is kept as "Unnamed chain".
            name = "Unnamed chain"
        else:
            name = name.strip()
            missing_name = False
        orig_name = name
        if not NAME_OK.match(name):
            name = _clean_name(name)
        # Fix-check L5: duplicates are checked on the ORIGINAL names; cleaned display names that collide get (2), (3)...
        okey = orig_name.lower()
        # Fix check v3 L6: entries with no name are not original-name duplicates; each gets its own suffix below.
        if not missing_name:
            if okey in seen_orig:
                raise InvalidData("duplicate chain")
            seen_orig.add(okey)
        base = name
        n = 2
        while name.lower() in seen:
            suffix = " (%d)" % n
            name = base[:40 - len(suffix)] + suffix
            n += 1
        seen.add(name.lower())
        if tvl > 0:
            rows.append((name, tvl))
    if len(rows) < 3:
        raise InvalidData("too few chains")
    rows.sort(key=lambda r: (-r[1], r[0].lower()))
    total = sum(t for _n, t in rows)
    if total <= 0:
        raise InvalidData("total")
    return {"rows": rows, "total": total, "skipped": skipped}


def _money(v):
    if v >= 1e12:
        return "$%.2f trillion" % (v / 1e12)
    if v >= 1e9:
        return "$%.2f billion" % (v / 1e9)
    if v >= 1e6:
        return "$%.2f million" % (v / 1e6)
    return "$%.0f" % v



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
    lines = [ICON + " Stablecoin Chains", "",
             "Dollar stablecoins across chains: %s" % _money(total),
             "Chains with dollar stablecoins: %s" % len(rows), "",
             "Top chains by dollar stablecoins:"]
    for i, (name, tvl) in enumerate(rows[:8], 1):
        lines.append("%d. %s: %s (%.1f%%)" % (i, name, _money(tvl), 100.0 * tvl / total))
    top3 = sum(t for _n, t in rows[:3])
    lines += ["", "Top 3 chains together: %.1f%% of dollar stablecoins" % (100.0 * top3 / total)]
    if a.get("skipped"):
        lines.append("This total excludes %d %s that could not be read." % (a["skipped"], "entry" if a["skipped"] == 1 else "entries"))
    lines += ["",
              "This counts dollar stablecoins circulating on each chain. "
              "It does not say where prices will go.",
              "This is not advice.",
    ]
    retrieved = _retrieved_line()
    if retrieved:
        lines.append(retrieved)
    lines += ["Source: DefiLlama", "", NFA]
    return "\n".join(lines)


def answer(rest):
    if str(rest or "").strip():
        return ICON + " Send just /stablechains, with nothing after it.\n\n" + NFA
    _deadline.at = time.monotonic() + CHECK_DEADLINE
    try:
        a = parse_chains(_json(URL))
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("stable_chains failed: %s\n" % type(e).__name__)
        return UNKNOWN
    finally:
        _deadline.at = None
    return render(a)


def _work(B, msg, rest, private):
    try:
        text = answer(rest)
    except Exception as e:  # noqa: BLE001
        B.log("stable_chains_error", error=type(e).__name__)
        text = UNKNOWN
    GB.send(B, msg, text, private, "command:/stablechains")


def _pasted_secret(rest):
    s = str(rest or "").strip()
    if not s:
        return False
    try:
        import dm_secret_guard
        if dm_secret_guard._strict_secret(s):
            return True
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("stable_chains strict secret check failed: %s\n" % type(e).__name__)
    try:
        return bool(dm_secret_guard._last_resort(s))
    except Exception:  # noqa: BLE001
        return len(s.split()) >= 12


def run_secret_refusal(B, msg, private):
    GB.delete(B, msg, private, "stable_chains_secret_paste")
    B.log("stable_chains_secret_refused", private=private)
    GB.send(B, msg, "STOP. That looks like a seed phrase or private key. I deleted it if I could. "
            "Never share it with anyone, not even a bot. Stablecoin Chains does not need anything after the command.",
            private, "stable_chains_secret_warning")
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
            GB.send(B, msg, "One moment, please. Try again in a few seconds.", private, "stable_chains_cooldown")
        return True
    if not JOBS.try_start(_work, (B, msg, rest, private), sync=SYNC):
        GB.send(B, msg, ICON + " Stablecoin Chains is busy right now. Please try again in a minute.", private,
                "stable_chains_busy")
    return True
