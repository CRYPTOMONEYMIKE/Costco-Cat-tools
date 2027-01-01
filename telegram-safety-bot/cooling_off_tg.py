#!/usr/bin/env python3
"""/coolingoff Cooling-Off Check for the Costco Cat group (Dec 30 2026).

Checks whether trading in a coin is fading even when the price looks calm.
/coolingoff <Solana token address, $TICKER, or DexScreener link>. The /tools button asks for the coin.
Compares the last hour of trading volume with the average hour of the 23 hours before it, using the coin's
most liquid DexScreener pair, and shows the 1h, 6h and 24h price change.
Free public DexScreener API only, no Helius, read-only, stores no member data.
Downloads are bounded (size cap, one overall deadline, same-host redirects only, time left checked on redirects).
Missing, malformed or implausible data is shown as "unknown", never as a made-up number.
Moderation: this tool never exempts anything from moderation (mod_input_ok is always False).
Config: config.json -> "cooling_off": {"mode": "off|admins|public", "user_cooldown_seconds": 10, "cache_seconds": 300}.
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
KEY = "coolingoff"
CFG_PATH = os.path.join(HERE, "config.json")
DEFAULTS = {"mode": "off", "user_cooldown_seconds": 10, "cache_seconds": 300}
LIMITS = {"user_cooldown_seconds": (0.0, 3600.0), "cache_seconds": (60.0, 3600.0)}
MOD_EXEMPT = False
RUN_ON_OPEN = False
COMMANDS = ("coolingoff",)
MENU_BUTTON = {"text": "\U0001F976 Cooling-Off Check", "callback_data": "coolingoff:open"}
ICON = "\U0001F976"
NFA = "NFA \u00B7 DYOR \U0001F431\U0001F6E1\uFE0F"
HOST = "api.dexscreener.com"
JUP_HOST = "lite-api.jup.ag"
JUP_URL = "https://lite-api.jup.ag/tokens/v2/search?query=%s"
TOKEN_URL = "https://api.dexscreener.com/latest/dex/tokens/%s"
SEARCH_URL = "https://api.dexscreener.com/latest/dex/search?q=%s"
MAX_BYTES = 3_000_000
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
FAIL_MAX_ENTRIES = 1000   # C4: _fail is pruned and capped like wallet_health_tg (W6)
_lock = threading.Lock()
_fetch_lock = threading.Lock()

USAGE = (ICON + " Cooling-Off Check\n\nSend /coolingoff followed by a Solana token address, a $TICKER, "
         "or a DexScreener link.\nExample: /coolingoff BONK")
UNKNOWN = ICON + " I couldn't check that coin right now, so this is unknown. Please try again in a few minutes.\n\n" + NFA

SOL_RE = re.compile(r"^[1-9A-HJ-NP-Za-km-z]{32,44}$")
TICKER_RE = re.compile(r"^\$?[A-Za-z0-9]{1,15}$")
LINK_RE = re.compile(r"^(?:https?://)?(?:www\.)?dexscreener\.com/solana/([1-9A-HJ-NP-Za-km-z]{32,44})/?(?:[?#]\S*)?$", re.I)

# Verdict thresholds
COOL_RATIO = 0.5     # last hour at or below half the earlier hourly average = fading
WARM_RATIO = 1.5     # last hour at or above 1.5x the earlier hourly average = picking up
CALM_H1 = 3.0        # |1h price change| at or under 3% = price looks calm
CALM_H6 = 6.0        # |6h price change| at or under 6% = price looks calm
MIN_H24_VOLUME = 1000.0   # below this, there is too little trading to judge
MIN_PAIR_AGE_H = 24.0


def cfg():
    c = dict(DEFAULTS)
    try:
        with open(CFG_PATH, encoding="utf-8") as f:
            top = json.load(f)
        section = top.get("cooling_off") if isinstance(top, dict) else None
        if isinstance(section, dict):
            c.update(section)
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("cooling_off config read failed: %s\n" % type(e).__name__)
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


class QuoteOnly(NotFound):
    """C1: the address only appears as the quote token of other coins' pairs."""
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
        if parts.scheme != "https" or (parts.hostname or "").lower() not in (HOST, JUP_HOST):
            return False
        if parts.username is not None or parts.password is not None or "@" in parts.netloc:
            return False
        return parts.port in (None, 443)
    except ValueError:
        return False


class _SameHostRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not _ok_url(newurl):
            raise urllib.error.HTTPError(newurl, code, "redirect outside api.dexscreener.com refused", headers, fp)
        new = super().redirect_request(req, fp, code, msg, headers, newurl)
        left = _remaining()
        if left <= 0:
            raise DeadlineHit("cooling-off check deadline")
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
    req = urllib.request.Request(url, headers={"User-Agent": "CostcoCat-cooling-off/1.0", "Accept": "application/json"})
    deadline = time.monotonic() + max(0.0, min(CHECK_DEADLINE, _remaining()))
    left = deadline - time.monotonic()
    if left <= 0:
        raise DeadlineHit("cooling-off check deadline")
    buf = bytearray()
    with _OPENER.open(req, timeout=min(10.0, left)) as r:  # noqa: S310 - fixed https host, redirects checked first
        if not _ok_url(r.geturl()):
            raise ValueError("redirected")
        while True:
            if time.monotonic() > deadline:
                raise DeadlineHit("cooling-off download deadline")
            chunk = r.read1(CHUNK) if hasattr(r, "read1") else r.read(CHUNK)
            if not chunk:
                break
            buf += chunk
            if len(buf) > MAX_BYTES:
                raise ValueError("too big")
        if time.monotonic() > deadline:
            raise DeadlineHit("cooling-off download deadline")
    return bytes(buf).decode("utf-8", errors="replace")


def _json(url):
    ttl = float(cfg().get("cache_seconds", 300))

    def cached():
        hit = _cache.get(url)
        if hit and time.time() - hit[0] < min(hit[2], ttl):
            return hit[1]
        return None

    with _lock:
        hit = cached()
        if hit is not None:
            return hit
        if _recently_failed(url):
            raise FetchFailed("cached failure")
    wait = _remaining()
    if wait <= 0 or not _fetch_lock.acquire(timeout=wait):
        raise DeadlineHit("cooling-off check deadline")
    try:
        with _lock:
            hit = cached()
            if hit is not None:
                return hit
            if _recently_failed(url):
                raise FetchFailed("cached failure")
        try:
            data = json.loads(_fetch(url))
            if isinstance(data, list) and urllib.parse.urlsplit(url).hostname == JUP_HOST:
                data = {"tokens": data}  # Jupiter search returns a list
            if not isinstance(data, dict):
                raise InvalidData("not an object")
        except Exception as e:
            if not isinstance(e, DeadlineHit):
                with _lock:
                    _mark_failed(url)
            raise
        with _lock:
            _fail.pop(url, None)
            if len(_cache) > 200:
                _cache.clear()
            _cache[url] = (time.time(), data, ttl)
        return data
    finally:
        _fetch_lock.release()


def _recently_failed(url):
    """C4: caller holds _lock. Expired entries are dropped when seen."""
    t = _fail.get(url)
    if t is None:
        return False
    if time.time() - t < PART_FAIL_TTL:
        return True
    _fail.pop(url, None)
    return False


def _mark_failed(url):
    """C4: record a failure and keep _fail bounded (expired first, then oldest). Caller holds _lock."""
    now = time.time()
    for k in [k for k, t in _fail.items() if now - t >= PART_FAIL_TTL]:
        _fail.pop(k, None)
    while len(_fail) >= FAIL_MAX_ENTRIES:
        _fail.pop(min(_fail, key=lambda k: _fail[k]), None)
    _fail[url] = now


class FetchFailed(Exception):
    pass


def clear_cache():
    with _lock:
        _cache.clear()
        _fail.clear()


def parse_input(rest):
    """('address'|'ticker'|'empty'|'bad', value)"""
    r = str(rest or "").strip()
    if not r:
        return "empty", ""
    m = LINK_RE.match(r)
    if m:
        return "address", m.group(1)
    if SOL_RE.match(r) and not r.isalpha() and any(ch.isdigit() for ch in r):
        return "address", r
    if TICKER_RE.match(r):
        return "ticker", r.lstrip("$").upper()
    return "bad", r


def _num(v):
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    try:
        f = float(v)
    except (OverflowError, ValueError):
        return None
    return f if math.isfinite(f) else None


def _pairs(data):
    pairs = data.get("pairs")
    if pairs is None:
        return []
    if not isinstance(pairs, list):
        raise InvalidData("pairs")
    return [p for p in pairs if isinstance(p, dict) and p.get("chainId") == "solana"]


def _liq(p):
    liq = p.get("liquidity")
    v = _num(liq.get("usd")) if isinstance(liq, dict) else None
    return v if v is not None and v >= 0 else 0.0


def _usable(p):
    vol = p.get("volume")
    return isinstance(vol, dict) and _num(vol.get("h1")) is not None and _num(vol.get("h24")) is not None


def _best(pairs):
    # prefer the most liquid pair that actually reports 1h and 24h volume
    usable = [p for p in pairs if _usable(p)]
    pool = usable or pairs
    return max(pool, key=_liq) if pool else None


def resolve(kind, val):
    """Return (pair, token_address)."""
    if kind == "address":
        data = _json(TOKEN_URL % urllib.parse.quote(val, safe=""))
        found = _pairs(data)
        pairs = [p for p in found if (p.get("baseToken") or {}).get("address") == val]
        # C1 (Kepler #2, Dec 30 2026): a pair where the requested token is only the quote token describes the OTHER
        # coin (the base), so it is never used. Say the pair is not suitable instead of reporting a different coin.
        quote_only = not pairs and any((p.get("quoteToken") or {}).get("address") == val for p in found)
        # a DexScreener link can point at a pair address instead of a token address
        if not pairs and not quote_only:
            pairs = [p for p in found if p.get("pairAddress") == val]
        if not pairs and not quote_only:
            data2 = _json("https://api.dexscreener.com/latest/dex/pairs/solana/%s" % urllib.parse.quote(val, safe=""))
            pairs = _pairs(data2)
            if not pairs and isinstance(data2.get("pair"), dict) and data2["pair"].get("chainId") == "solana":
                pairs = [data2["pair"]]
            # C1: the pair fallback only accepts a pair whose own address is the requested address
            pairs = [p for p in pairs if p.get("pairAddress") == val]
        if not pairs and quote_only:
            raise QuoteOnly(val)
        if not pairs:
            raise NotFound(val)
        best = _best(pairs)
        base = (best.get("baseToken") or {}).get("address")
        return best, base
    # DexScreener search misses some well-known tickers (WIF), so resolve the ticker with Jupiter first.
    try:
        found = _json(JUP_URL % urllib.parse.quote(val, safe=""))
        tokens = found.get("tokens") if isinstance(found, dict) else None
        if tokens is None and isinstance(found, list):
            tokens = found
        if not isinstance(tokens, list):
            # _json requires an object; Jupiter returns a list, so handle it separately
            raise InvalidData("jupiter search")
    except DeadlineHit:
        raise
    except Exception:  # noqa: BLE001
        # C3 (Kepler #2, Dec 30 2026): Jupiter failed, so fall back to the DexScreener search.
        return _resolve_ticker_dex(val)
    cands = []
    for t in tokens:
        if not isinstance(t, dict):
            continue
        sym = str(t.get("symbol") or "").lstrip("$").upper()
        addr = t.get("id")
        if sym != val or not isinstance(addr, str) or not SOL_RE.match(addr):
            continue
        liq = _num(t.get("liquidity")) or 0.0
        cands.append((liq, addr, str(t.get("name") or "")))
    if not cands:
        raise NotFound(val)
    cands.sort(key=lambda c: -c[0])
    if len(cands) > 1 and cands[1][0] >= 0.2 * cands[0][0]:
        raise Ambiguous([(a, n) for _l, a, n in cands[:5]])
    return resolve("address", cands[0][1])


def _resolve_ticker_dex(val):
    """C3: ticker lookup through DexScreener search, used only when Jupiter fails. Same rules as Jupiter."""
    pairs = _pairs(_json(SEARCH_URL % urllib.parse.quote(val, safe="")))
    best = {}
    for p in pairs:
        base = p.get("baseToken") or {}
        sym = str(base.get("symbol") or "").lstrip("$").upper()
        addr = base.get("address")
        if sym != val or not isinstance(addr, str) or not SOL_RE.match(addr):
            continue
        liq = _liq(p)
        old = best.get(addr)
        if old is None or liq > old[0]:
            best[addr] = (liq, str(base.get("name") or ""), p)
    if not best:
        raise NotFound(val)
    cands = sorted(((v[0], a, v[1]) for a, v in best.items()), key=lambda c: -c[0])
    if len(cands) > 1 and cands[1][0] >= 0.2 * cands[0][0]:
        raise Ambiguous([(a, n) for _l, a, n in cands[:5]])
    mine = [p for p in pairs if (p.get("baseToken") or {}).get("address") == cands[0][1]]
    return _best(mine), cands[0][1]


def analyse(pair, now_ms=None):
    vol = pair.get("volume")
    chg = pair.get("priceChange")
    if not isinstance(vol, dict) or not isinstance(chg, dict):
        raise InvalidData("missing volume or price change")
    h1 = _num(vol.get("h1"))
    h24 = _num(vol.get("h24"))
    if h1 is None or h24 is None or h1 < 0 or h24 < 0 or h1 > h24 + 0.01:
        raise InvalidData("bad volume")
    created = _num(pair.get("pairCreatedAt"))
    now_ms = time.time() * 1000 if now_ms is None else now_ms
    if created is None or created <= 0 or created > now_ms + 3600_000:
        raise InvalidData("bad pair age")
    age_h = (now_ms - created) / 3600_000
    pc1 = _num(chg.get("h1"))
    pc6 = _num(chg.get("h6"))
    pc24 = _num(chg.get("h24"))
    earlier_hourly = (h24 - h1) / 23.0
    ratio = h1 / earlier_hourly if earlier_hourly > 0 else None
    calm = pc1 is not None and pc6 is not None and abs(pc1) <= CALM_H1 and abs(pc6) <= CALM_H6
    # C2: cooling off, but the 1h or 6h price change is missing, or a known change is bigger than the calm limit
    moved = (pc1 is not None and abs(pc1) > CALM_H1) or (pc6 is not None and abs(pc6) > CALM_H6)
    if age_h < MIN_PAIR_AGE_H:
        verdict = "too new"
    elif h24 < MIN_H24_VOLUME or ratio is None:
        verdict = "too little trading"
    elif ratio <= COOL_RATIO:
        if calm:
            verdict = "cooling off, price calm"
        elif moved:
            verdict = "cooling off, price moving"
        else:
            verdict = "cooling off, price unknown"
    elif ratio >= WARM_RATIO:
        verdict = "picking up"
    else:
        verdict = "steady"
    return {"h1": h1, "h24": h24, "earlier_hourly": earlier_hourly, "ratio": ratio, "pc1": pc1, "pc6": pc6,
            "pc24": pc24, "calm": calm, "age_h": age_h, "verdict": verdict}


def _money(v):
    if v >= 1_000_000_000:
        return "$%.2fB" % (v / 1_000_000_000)
    if v >= 1_000_000:
        return "$%.2fM" % (v / 1_000_000)
    if v >= 1000:
        return "$%.1fK" % (v / 1000)
    return "$%.0f" % v


def _pct(v):
    if v is None:
        return "unknown"
    return "%+.1f%%" % v if v else "0.0%"


def _clean(s, n=30):
    s = re.sub(r"[^A-Za-z0-9 ._\-$]", "", str(s or ""))[:n].strip()
    return s or "this coin"


HEADLINES = {
    "cooling off, price calm": "Trading is cooling off, even though the price looks calm.",
    "cooling off, price moving": "Trading is cooling off, and the price is moving.",
    "cooling off, price unknown": "Trading is cooling off. The price change is unknown, so I can't say if the price is calm.",
    "picking up": "Trading is picking up, not cooling off.",
    "steady": "Trading looks steady, not cooling off.",
    "too new": "This pair is less than a day old, so there is not enough history to judge. Unknown.",
    "too little trading": "There is too little trading in the last 24 hours to judge. Unknown.",
}


def render(pair, a):
    base = pair.get("baseToken") or {}
    name = _clean(base.get("name"))
    sym = _clean(base.get("symbol"), 15)
    lines = [ICON + " Cooling-Off Check: %s (%s)" % (name, sym), "", HEADLINES[a["verdict"]], ""]
    lines.append("Last hour volume: %s" % _money(a["h1"]))
    lines.append("Average hour over the 23 hours before that: %s" % _money(a["earlier_hourly"]))
    if a["ratio"] is not None:
        lines.append("Last hour vs that average: %d%%" % round(a["ratio"] * 100))
    lines.append("24h volume: %s" % _money(a["h24"]))
    lines.append("")
    lines.append("Price change: 1h %s, 6h %s, 24h %s" % (_pct(a["pc1"]), _pct(a["pc6"]), _pct(a["pc24"])))
    lines.append("")
    lines.append("Cooling off means the last hour traded at half or less of the earlier hourly average. "
                 "The price looks calm when it moved 3% or less in 1 hour and 6% or less in 6 hours. "
                 "Uses the coin's most liquid Solana pair. Fading trading does not say where the price will go.")
    lines.append("This is not advice.")
    lines.append("Source: DexScreener")
    lines.append("")
    lines.append(NFA)
    return "\n".join(lines)


def answer(rest):
    kind, val = parse_input(rest)
    if kind == "empty":
        return USAGE
    if kind == "bad":
        return ICON + " Send a Solana token address, a $TICKER, or a DexScreener link after /coolingoff.\n\n" + NFA
    _deadline.at = time.monotonic() + CHECK_DEADLINE
    try:
        pair, _addr = resolve(kind, val)
        a = analyse(pair)
    except QuoteOnly:
        return (ICON + " That address only shows up as the other side of another coin's trading pair on DexScreener, "
                "so there is no pair for this coin itself to check. Unknown.\n\n" + NFA)
    except NotFound:
        return (ICON + " I couldn't find that coin on DexScreener. Check the address or ticker. "
                "Not finding it does not mean it is safe.\n\n" + NFA)
    except Ambiguous as e:
        opts = "\n".join("\u2022 %s: %s" % (_clean(n), addr) for addr, n in e.options)
        return (ICON + " More than one Solana coin uses that ticker. Send the token address instead:\n\n"
                + opts + "\n\n" + NFA)
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("cooling_off failed: %s\n" % type(e).__name__)
        return UNKNOWN
    finally:
        _deadline.at = None
    return render(pair, a)


def _work(B, msg, rest, private):
    try:
        text = answer(rest)
    except Exception as e:  # noqa: BLE001
        B.log("cooling_off_error", error=type(e).__name__)
        text = UNKNOWN
    GB.send(B, msg, text, private, "command:/coolingoff")


def _pasted_secret(rest):
    s = str(rest or "").strip()
    if not s:
        return False
    try:
        import dm_secret_guard
        if dm_secret_guard._strict_secret(s):
            return True
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("cooling_off strict secret check failed: %s\n" % type(e).__name__)
    try:
        return bool(GB.is_secret(s))
    except Exception:  # noqa: BLE001
        return len(s.split()) >= 12


def run_secret_refusal(B, msg, private):
    GB.delete(B, msg, private, "cooling_off_secret_paste")
    B.log("cooling_off_secret_refused", private=private)
    GB.send(B, msg, "STOP. That looks like a seed phrase or private key. I deleted it if I could. "
            "Never share it with anyone, not even a bot. Cooling-Off Check only needs a token address or ticker.",
            private, "cooling_off_secret_warning")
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
            GB.send(B, msg, "One moment, please. Try again in a few seconds.", private, "cooling_off_cooldown")
        return True
    if not JOBS.try_start(_work, (B, msg, rest, private), sync=SYNC):
        GB.send(B, msg, ICON + " Cooling-Off Check is busy right now. Please try again in a minute.", private,
                "cooling_off_busy")
    return True
