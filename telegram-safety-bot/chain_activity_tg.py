#!/usr/bin/env python3
"""/chainactivity Chain Activity Board for the Costco Cat group (Dec 29 2026).

Ranks chains by fees paid and by DEX trading volume, over the last 24 hours and the last 7 days.
/chainactivity
The /tools button shows the result straight away.
Free public DefiLlama fees and DEX overview APIs only, no Helius, read-only, stores no member data.
Downloads are bounded (size cap, one overall deadline, same-host redirects only, time left checked on redirects).
The big overview downloads are cached, and each part is cached on its own.
Missing, malformed or implausible data is shown as "unknown", never as a made-up number.
Moderation: this tool never exempts anything from moderation (mod_input_ok is always False).
Config: config.json -> "chain_activity": {"mode": "off|admins|public", "user_cooldown_seconds": 10, "cache_seconds": 1800}.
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
KEY = "chainactivity"
CFG_PATH = os.path.join(HERE, "config.json")
DEFAULTS = {"mode": "off", "user_cooldown_seconds": 10, "cache_seconds": 1800}
LIMITS = {"user_cooldown_seconds": (0.0, 3600.0), "cache_seconds": (300.0, 86400.0)}
MOD_EXEMPT = False
RUN_ON_OPEN = True
COMMANDS = ("chainactivity",)
MENU_BUTTON = {"text": "\U0001F310 Chain Activity Board", "callback_data": "chainactivity:open"}
ICON = "\U0001F310"
NFA = "NFA \u00B7 DYOR \U0001F431\U0001F6E1\uFE0F"
HOST = "api.llama.fi"
FEES_URL = "https://api.llama.fi/overview/fees?excludeTotalDataChart=true&excludeTotalDataChartBreakdown=true"
DEX_URL = "https://api.llama.fi/overview/dexs?excludeTotalDataChart=true&excludeTotalDataChartBreakdown=true"
MAX_BYTES = 24_000_000  # L4: fees overview is about 7 MB now; leaves room for growth
CHECK_DEADLINE = 40.0
CHUNK = 64 * 1024
JOBS = GB.Jobs(max_running=2, max_waiting=6)
COOL = GB.Cooldown()
SYNC = False
FETCH_FN = None      # test hook: FETCH_FN(url) -> parsed JSON

USAGE = ICON + " Chain Activity Board\n\nSend /chainactivity to see which chains have the most fees paid and DEX trading."
UNKNOWN = ICON + " I couldn't check chain activity right now, so this is unknown. Please try again in a few minutes.\n\n" + NFA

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
        section = top.get("chain_activity") if isinstance(top, dict) else None
        if isinstance(section, dict):
            c.update(section)
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("chain_activity config read failed: %s\n" % type(e).__name__)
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


class DeadlineHit(TimeoutError):
    """Our own overall deadline ran out. A plain TimeoutError is a slow source."""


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
            raise urllib.error.HTTPError(newurl, code, "redirect outside api.llama.fi refused", headers, fp)
        new = super().redirect_request(req, fp, code, msg, headers, newurl)
        left = _remaining()
        if left <= 0:
            raise DeadlineHit("chain activity check deadline")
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
    req = urllib.request.Request(url, headers={"User-Agent": "CostcoCat-chain-activity/1.0", "Accept": "application/json"})
    deadline = time.monotonic() + max(0.0, min(CHECK_DEADLINE, _remaining()))
    left = deadline - time.monotonic()
    if left <= 0:
        raise DeadlineHit("chain activity check deadline")
    buf = bytearray()
    with _OPENER.open(req, timeout=min(10.0, left)) as r:  # noqa: S310 - fixed https host, redirects checked first
        if not _ok_url(r.geturl()):
            raise ValueError("redirected")
        while True:
            if time.monotonic() > deadline:
                raise DeadlineHit("chain activity download deadline")
            chunk = r.read1(CHUNK) if hasattr(r, "read1") else r.read(CHUNK)
            if not chunk:
                break
            buf += chunk
            if len(buf) > MAX_BYTES:
                raise ValueError("too big")
        if time.monotonic() > deadline:
            raise DeadlineHit("chain activity download deadline")
    return json.loads(bytes(buf))




import re

TOP_N = 5
CANDIDATES = 12  # L1: fetch the top 12 by the overview sum (overview sums can be far off, e.g. Tron), then keep the top 5 by the displayed chain-page 24h
PATH = {"fees": "fees", "dex": "dexs"}  # H1: DefiLlama's DEX route is /overview/dexs
DISPLAY_NAMES = {
    "bsc": "BSC", "avax": "Avalanche", "era": "ZKsync Era", "xdai": "Gnosis", "hyperliquid": "Hyperliquid L1",
    "op_bnb": "opBNB", "optimism": "OP Mainnet", "ton": "TON", "tron": "Tron", "ethereum": "Ethereum",
    "solana": "Solana", "base": "Base", "arbitrum": "Arbitrum", "polygon": "Polygon", "bitcoin": "Bitcoin",
}
MAX_USD = 1e13          # $10 trillion; far above any real chain total
SLUG_RE = re.compile(r"[a-z0-9][a-z0-9 ._()'-]{0,40}")
SKIP_KEYS = {"off_chain", "offchain"}
PART_FAIL_TTL = 60.0


def _num(v):
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    try:
        f = float(v)
    except OverflowError:
        return None
    return f if math.isfinite(f) else None


def _usd_ok(v):
    f = _num(v)
    return f if f is not None and 0 <= f <= MAX_USD else None


def aggregate_24h(data):
    """Sum each protocol's 24h breakdown by chain. Returns {slug: usd}. Raises InvalidData if unusable."""
    if not isinstance(data, dict) or not isinstance(data.get("protocols"), list) or not data["protocols"]:
        raise InvalidData("bad overview")
    totals = {}
    seen = 0
    for p in data["protocols"]:
        if not isinstance(p, dict):
            continue
        b = p.get("breakdown24h")
        if not isinstance(b, dict):
            continue
        for ch, v in b.items():
            if not isinstance(ch, str):
                continue
            key = ch.strip().lower()
            if key in SKIP_KEYS or not SLUG_RE.fullmatch(key):
                continue
            if isinstance(v, dict):
                vals = [_usd_ok(x) for x in v.values()]
            else:
                vals = [_usd_ok(v)]
            vals = [x for x in vals if x is not None]
            if not vals:
                continue
            totals[key] = totals.get(key, 0.0) + sum(vals)
            seen += 1
    if not totals or seen == 0:
        raise InvalidData("no chain breakdown")
    return totals


def chain_totals(data):
    """(name, total24h, total7d) from a per-chain overview. Bad numbers become None."""
    if not isinstance(data, dict):
        raise InvalidData("bad chain overview")
    name = data.get("chain")
    name = name.strip() if isinstance(name, str) and 0 < len(name.strip()) <= 40 else None
    if name is not None and any(ord(c) < 32 or c in "<>" for c in name):
        name = None
    return name, _usd_ok(data.get("total24h")), _usd_ok(data.get("total7d"))


def _chain_url(kind, slug):
    path = PATH.get(kind, kind)  # H1: "dex" maps to "dexs"
    return "https://api.llama.fi/overview/%s/%s?excludeTotalDataChart=true&excludeTotalDataChartBreakdown=true" % (
        path, urllib.parse.quote(slug, safe=""))


def display_name(slug):
    """L2: proper display name for a slug when the chain page gives no usable name."""
    if slug in DISPLAY_NAMES:
        return DISPLAY_NAMES[slug]
    words = [w for w in re.split(r"[_\-]+", slug) if w]
    return " ".join(w[:1].upper() + w[1:] for w in words) or slug


def _cached(key, ttl):
    hit = _cache.get(key)
    if hit and time.time() - hit[0] < min(hit[2], ttl):
        return True, hit[1]
    return False, None


def _failed_recently(key):
    failed = _fail.get(key)
    return bool(failed and time.time() - failed < PART_FAIL_TTL)


def _get(key, url, check, ttl):
    """Cached fetch of one part. Returns parsed value or None. Caller holds _fetch_lock."""
    with _lock:
        ok, val = _cached(key, ttl)
        if ok:
            return val
        if _failed_recently(key):
            return None
    try:
        val = check(_fetch(url))
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("chain_activity %s failed: %s\n" % (key, type(e).__name__))
        if not isinstance(e, DeadlineHit):  # L2: only our own deadline skips the fail mark; source read timeouts are marked
            with _lock:
                _fail[key] = time.time()
        return None
    with _lock:
        _fail.pop(key, None)
        _cache[key] = (time.time(), val, ttl)
    return val


def _load():
    ttl = float(cfg().get("cache_seconds", 1800))
    wait = _remaining()
    if wait <= 0 or not _fetch_lock.acquire(timeout=wait):
        raise DeadlineHit("chain activity check deadline")
    try:
        fees = _get("fees", FEES_URL, aggregate_24h, ttl)
        dex = _get("dex", DEX_URL, aggregate_24h, ttl)
        if fees is None and dex is None:
            raise FetchFailed("chain activity")
        board = {"fees": None, "dex": None}
        for kind, agg in (("fees", fees), ("dex", dex)):
            if agg is None:
                continue
            rows = []
            skipped = []
            top = sorted(agg.items(), key=lambda kv: (-kv[1], kv[0]))[:CANDIDATES]
            for slug, _agg24 in top:
                detail = _get("%s:%s" % (kind, slug), _chain_url(kind, slug), chain_totals, ttl)
                if detail is None:
                    skipped.append(slug)  # never show the overview sum as the chain figure
                    continue
                name, h24, d7 = detail
                if h24 is None:
                    skipped.append(slug)
                    continue
                rows.append({"name": name or display_name(slug), "h24": h24, "d7": d7, "slug": slug})
            # sort on the same 24h figure that is shown
            rows.sort(key=lambda r: (-r["h24"], r["name"]))
            rows = rows[:TOP_N]
            # M1: note when a skipped candidate could belong in the shown list.
            note = 0
            if skipped:
                if len(rows) < TOP_N:
                    note = len(skipped)
                else:
                    # L1: overview sums can be far from the chain-page figure, so any skipped candidate may belong
                    note = len(skipped)
            board[kind] = {"rows": rows, "skipped": note}
        return board
    finally:
        _fetch_lock.release()


def clear_cache():
    with _lock:
        _cache.clear()
        _fail.clear()


def _money(v):
    if v is None:
        return "unknown"
    if v >= 1e9:
        return "$%.2fB" % (v / 1e9)
    if v >= 1e6:
        return "$%.2fM" % (v / 1e6)
    if v >= 1e3:
        return "$%.1fK" % (v / 1e3)
    if 0 < v < 1:
        return "under $1"
    return "$%.0f" % v


def _cache_note():
    secs = float(cfg().get("cache_seconds", 1800))
    if secs >= 60 and secs % 60 == 0:
        m = int(secs // 60)
        return "This result can be up to %d minute%s old." % (m, "" if m == 1 else "s")
    return "This result can be up to %d seconds old." % round(secs)


def _section(title, part):
    lines = [title]
    rows = None if part is None else part["rows"]
    if not rows:
        lines.append("unknown")
        if part is not None and part["skipped"]:
            lines.append(_skip_note(part["skipped"]))
        return lines
    for i, r in enumerate(rows, 1):
        lines.append("%d. %s: %s in 24h, %s in 7 days" % (i, r["name"], _money(r["h24"]), _money(r["d7"])))
    if part["skipped"]:
        lines.append(_skip_note(part["skipped"]))
    return lines


def _skip_note(n):
    if n == 1:
        return "Note: 1 chain skipped (data unavailable), so this list may be missing a chain."
    return "Note: %d chains skipped (data unavailable), so this list may be missing some." % n


def answer(rest):
    if str(rest or "").strip():
        return ICON + " Send just /chainactivity, with nothing after it.\n\n" + NFA
    _deadline.at = time.monotonic() + CHECK_DEADLINE
    try:
        board = _load()
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("chain_activity failed: %s\n" % type(e).__name__)
        return UNKNOWN
    finally:
        _deadline.at = None
    lines = [ICON + " Chain Activity Board", ""]
    lines += _section("Top chains by fees paid:", board["fees"])
    lines.append("")
    lines += _section("Top chains by DEX trading volume:", board["dex"])
    lines.append("")
    lines.append("Fees paid are what users paid to use apps and chains. DEX trading volume is how much was traded on decentralized exchanges. "
                 "More activity can mean more use, but it does not say if prices will go up or down.")
    lines.append("This is not advice.")
    lines.append(_cache_note())
    lines.append("Source: DefiLlama")
    lines.append("")
    lines.append(NFA)
    return "\n".join(lines)


def _work(B, msg, rest, private):
    try:
        text = answer(rest)
    except Exception as e:  # noqa: BLE001
        B.log("chain_activity_error", error=type(e).__name__)
        text = UNKNOWN
    GB.send(B, msg, text, private, "command:/chainactivity")


def _pasted_secret(rest):
    s = str(rest or "").strip()
    if not s:
        return False
    try:
        import dm_secret_guard
        if dm_secret_guard._strict_secret(s):
            return True
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("chain_activity strict secret check failed: %s\n" % type(e).__name__)
    try:
        return bool(GB.is_secret(s))
    except Exception:  # noqa: BLE001
        return len(s.split()) >= 12


def run_secret_refusal(B, msg, private):
    GB.delete(B, msg, private, "chain_activity_secret_paste")
    B.log("chain_activity_secret_refused", private=private)
    GB.send(B, msg, "STOP. That looks like a seed phrase or private key. I deleted it if I could. "
            "Never share it with anyone, not even a bot. If you pasted it anywhere online, move your funds to a new wallet.",
            private, "chain_activity_secret_warning")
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
            GB.send(B, msg, "One moment, please. Try again in a few seconds.", private, "chain_activity_cooldown")
        return True
    if not JOBS.try_start(_work, (B, msg, rest, private), sync=SYNC):
        GB.send(B, msg, ICON + " Chain Activity Board is busy right now. Please try again in a minute.", private,
                "chain_activity_busy")
    return True
