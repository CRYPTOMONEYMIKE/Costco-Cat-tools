#!/usr/bin/env python3
"""/momentum (alias /hotboard) Solana Momentum Board + $CCAT Pool Pulse for the Costco Cat group (Dec 30 2026).

A daily market dashboard, one-tap buttons in a private chat with the bot:

  Busy now        GeckoTerminal's trending Solana pools, ranked by a 0-100 activity score (clean rows first).
  Fresh launches  trending pools (pages 1-2) that are under 72 hours old, with at least $5K pool cash.
  Most traded     the Solana pools with the most trades in 24h (junk pools with tiny cash or fake volume left out).
  $CCAT pulse     the official $CCAT pool (priced in COST): price in USD and in COST, the 24h move split into
                  "COST moved" vs "CCAT vs COST moved", pool cash and its trend since earlier checks, buys vs sells,
                  7-day daily volume, and the biggest trades of the last 24 hours (side, size and time only).

Activity score (v2, activity only, NOT safety, NOT a buy signal), 100 points from 4 public numbers, with no points
for price rises or one-sided buying:
  volume speed-up (last 1h vs the 6h hourly average)  35
  traders in the last hour                             30
  two-sided trading (buys and sells balanced, 1h)      20   (0 when one side is 90% or more)
  pool cash (liquidity)                                15
Labels are neutral: Very busy / Busy / Slowing / Quiet. Each row lists plain-English risk flags, the fake-CCAT flag
always first and never cut off. Rows with a serious flag (fake CCAT, thin pool, launch curve, one-sided trading,
already up 500%+, volume over 50x pool cash) have their score capped at 40 and are listed below clean rows.
Every board starts with "Activity only, NOT a buy list".

Free public GeckoTerminal API only (no Helius, no keys), read-only. Calls are cached (config cache_seconds; replies show
when the data was fetched), paced (MIN_CALL_GAP between calls), bounded (size cap, one overall deadline, same-host redirects only), and a short-lived
stale copy is shown (labelled with its age) when the source is rate-limited. Missing or malformed numbers are shown
as "unknown", never made up. Token names from the API are cleaned (letters, digits and a few symbols only) and no
links are posted.

Stores only pool-level $CCAT snapshots (time, price, pool cash, 24h volume) in data/momentum_board/ccat_pulse.json
for the pool-cash trend. No member data is stored or posted.

Group (v2): /momentum posts NO coin names, only a short "activity only, not a buy list" note plus a button that opens
the full board (with flags and contract addresses) in a private chat. Any /momentum in a group, with or without
extra words, is limited to one post per chat per group_cooldown_seconds; later calls in that window post nothing. Seed phrases, private keys
and other secrets typed after the command are refused before any network call (dm_secret_guard + BIP39 wordlist
ratio), deleted when possible, and never echoed or logged.
Moderation: this tool never exempts anything from moderation (mod_input_ok is always False).
Hooks into guided_tools.py (KEY, COMMANDS, MENU_BUTTON, mode(), run(), RUN_ON_OPEN) plus CALLBACK_PREFIX/on_callback.
Config: config.json -> "momentum_board": {"mode": "off|admins|public", "user_cooldown_seconds": 10,
"cache_seconds": 120, "group_cooldown_seconds": 300}.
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
KEY = "momentum"
CFG_PATH = os.path.join(HERE, "config.json")
HIST_DIR = os.path.join(HERE, "data", "momentum_board")
HIST_PATH = os.path.join(HIST_DIR, "ccat_pulse.json")
DEFAULTS = {"mode": "off", "user_cooldown_seconds": 10, "cache_seconds": 120, "group_cooldown_seconds": 300}
LIMITS = {"user_cooldown_seconds": (0.0, 3600.0), "cache_seconds": (30.0, 1800.0),
          "group_cooldown_seconds": (60.0, 86400.0)}
MOD_EXEMPT = False
RUN_ON_OPEN = True
COMMANDS = ("momentum", "hotboard")
CALLBACK_PREFIX = "mom:"
MENU_BUTTON = {"text": "\U0001F680 Momentum Board & $CCAT Pulse", "callback_data": "momentum:open"}
ICON = "\U0001F680"
CAT = "\U0001F431"
NFA = "NFA \u00B7 DYOR \U0001F431\U0001F6E1\uFE0F"
BOT_USERNAME = "CostcopussycatCCAT_bot"

CCAT_MINT = "EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH"
COST_MINT = "CZEB3WNZuF2Yz1z2H81RcCk8T7fsw82KB33zqamASVsg"
CCAT_POOL_FALLBACK = "3i9HGe74b5UBWBrgJSvVuJj2xL446EBTAwUGoLMNgELW"
HOST = "api.geckoterminal.com"
GT = "https://api.geckoterminal.com/api/v2/networks/solana"
URL_TRENDING = GT + "/trending_pools?page=%d&include=base_token"
URL_TOPVOL = GT + "/pools?page=1&include=base_token&sort=h24_tx_count_desc"
URL_TOKEN_POOLS = GT + "/tokens/%s/pools?page=1"
URL_TRADES = GT + "/pools/%s/trades"
URL_OHLCV = GT + "/pools/%s/ohlcv/day?limit=7&currency=usd"
URL_POOL = GT + "/pools/%s"
# v2 L8: launch-curve dex ids checked against a live GeckoTerminal /networks/solana/dexes call on Dec 30 2026
LAUNCH_CURVE_DEXES = ("pump-fun", "meteora-dbc", "raydium-launchlab", "moonshot", "moonit", "letsbonk-fun", "boop-fun",
                      "bags-fm")
TRADES_CAP = 300            # GeckoTerminal /trades returns at most this many recent trades
_ADDR_RE = re.compile(r"^[1-9A-HJ-NP-Za-km-z]{32,44}$")

MAX_BYTES = 600_000
CHECK_DEADLINE = 25.0
CHUNK = 65536
MIN_CALL_GAP = 2.0          # v2 L3: seconds between outbound GeckoTerminal calls (free tier is ~30/min, shared IP)
PART_FAIL_TTL = 60.0        # a failed URL is not retried for this long
STALE_MAX = 1800.0          # a cached copy up to 30 min old may be shown (labelled) when the source fails
HIST_MIN_GAP = 1800.0       # at most one $CCAT snapshot per 30 minutes
HIST_KEEP_SECONDS = 15 * 86400
HIST_MAX_ROWS = 800
FRESH_MAX_AGE_H = 72.0
FRESH_MIN_LIQ = 5000.0
TOP_MIN_LIQ = 10000.0       # Most traded: pools with less pool cash are left out (fake-volume junk tops GT's sort)
TOP_MIN_TX24 = 100
TOP_MAX_TURNOVER = 200.0    # 24h volume above 200x pool cash is left out of Top volume as implausible
MIN_SPEED_VOL = 1000.0
SERIOUS_CAP = 40            # v2 M1: score cap for rows with a serious flag
FDV_FLAG_MAX_LIQ = 1_000_000.0
BOARD_ROWS = 8

JOBS = GB.Jobs(max_running=2, max_waiting=6)
COOL = GB.Cooldown()
GROUP_COOL = GB.Cooldown()
SYNC = False
FETCH_FN = None             # test hook: FETCH_FN(url) -> JSON text
CLOCK = time.monotonic      # test hook for the double-tap guard
NOW_FN = time.time          # test hook for wall-clock time
_deadline = threading.local()
_cache = {}
_fail = {}
_lock = threading.Lock()
_fetch_lock = threading.Lock()
_hist_lock = threading.Lock()
_last_call = [0.0]
_TAP = {}

UNKNOWN = ICON + " I couldn't reach the market data source right now, so this is unknown. Please try again in a few minutes.\n\n" + NFA
USAGE = (ICON + " Momentum Board\n\n/momentum shows the busiest Solana pools now (activity only, not a buy list).\n/momentum fresh  new launches under 3 days old\n"
         "/momentum top  the most traded pools in 24h\n/momentum ccat  the official $CCAT pool pulse\n\n" + NFA)


# ----------------------------------------------------------------------------------------------- config / access
def cfg():
    c = dict(DEFAULTS)
    try:
        with open(CFG_PATH, encoding="utf-8") as f:
            top = json.load(f)
        section = top.get("momentum_board") if isinstance(top, dict) else None
        if isinstance(section, dict):
            c.update(section)
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("momentum_board config read failed: %s\n" % type(e).__name__)
    for key, (lo, hi) in LIMITS.items():
        v = c.get(key)
        ok = isinstance(v, (int, float)) and not isinstance(v, bool)
        try:
            ok = ok and math.isfinite(v)
        except OverflowError:
            ok = False
        c[key] = min(hi, max(lo, float(v))) if ok else float(DEFAULTS[key])
    return c


def mode():
    return str(cfg().get("mode", "off")).lower()


def is_on():
    return mode() == "public"


def handles(cmd):
    return cmd in COMMANDS and mode() in ("admins", "public")


def allowed(B, frm):
    m = mode()
    if m == "public":
        return True
    if m == "admins":
        try:
            return bool(B.is_privileged({"from": frm or {}}))
        except Exception:  # noqa: BLE001
            return False
    return False


def prompt_text():
    return USAGE


def redact_for_log(text):
    return None


def mod_input_ok(rest):
    """Never exempt."""
    return False


def deep_link():
    return "https://t.me/%s?start=%s" % (BOT_USERNAME, KEY)


# ----------------------------------------------------------------------------------------------- fetching
class InvalidData(ValueError):
    pass


class FetchFailed(Exception):
    pass


class DeadlineHit(TimeoutError):
    """Our own overall deadline ran out."""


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
            raise urllib.error.HTTPError(newurl, code, "redirect outside api.geckoterminal.com refused", headers, fp)
        if _remaining() <= 0:
            raise DeadlineHit("momentum deadline")
        # v2 L1: no timeout tweak here (urllib reuses the original request timeout); the download loop enforces the deadline
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_OPENER = urllib.request.build_opener(_SameHostRedirect)


def _pace():
    gap = MIN_CALL_GAP - (time.monotonic() - _last_call[0])
    if gap > 0:
        if gap >= _remaining():
            raise DeadlineHit("momentum deadline")
        time.sleep(gap)
    _last_call[0] = time.monotonic()


def _fetch(url):
    if FETCH_FN is not None:
        return FETCH_FN(url)
    if not _ok_url(url):
        raise ValueError("unexpected url")
    _pace()
    req = urllib.request.Request(url, headers={"User-Agent": "CostcoCat-momentum/1.0", "Accept": "application/json"})
    deadline = time.monotonic() + max(0.0, min(CHECK_DEADLINE, _remaining()))
    left = deadline - time.monotonic()
    if left <= 0:
        raise DeadlineHit("momentum deadline")
    buf = bytearray()
    with _OPENER.open(req, timeout=min(10.0, left)) as r:  # noqa: S310 - fixed https host, redirects checked first
        if not _ok_url(r.geturl()):
            raise ValueError("redirected")
        while True:
            if time.monotonic() > deadline:
                raise DeadlineHit("momentum download deadline")
            chunk = r.read1(CHUNK) if hasattr(r, "read1") else r.read(CHUNK)
            if not chunk:
                break
            buf += chunk
            if len(buf) > MAX_BYTES:
                raise ValueError("too big")
    return bytes(buf).decode("utf-8", errors="replace")


def _json(url):
    """(data, fetched_at, stale). fetched_at is when the copy was downloaded (v2 L4). stale is True when the source
    failed and a cached copy up to STALE_MAX old is used instead. Only real source failures are remembered in _fail;
    our own deadline running out is not (v2 L2)."""
    ttl = float(cfg().get("cache_seconds", 120))
    now = NOW_FN()
    with _lock:
        hit = _cache.get(url)
        if hit and now - hit[0] < ttl:
            return hit[1], hit[0], False
        failed = _fail.get(url)
        if failed and now - failed < PART_FAIL_TTL:
            if hit and now - hit[0] < STALE_MAX:
                return hit[1], hit[0], True
            raise FetchFailed("cached failure")
    wait = _remaining()
    if wait <= 0 or not _fetch_lock.acquire(timeout=wait):
        raise DeadlineHit("momentum deadline")
    try:
        with _lock:
            hit = _cache.get(url)
            if hit and NOW_FN() - hit[0] < ttl:
                return hit[1], hit[0], False
        try:
            data = json.loads(_fetch(url))
            if not isinstance(data, dict):
                raise InvalidData("not an object")
            if "errors" in data and "data" not in data:
                raise InvalidData("api error")
        except DeadlineHit:
            raise
        except Exception:
            with _lock:
                _fail[url] = NOW_FN()
                hit = _cache.get(url)
                if hit and NOW_FN() - hit[0] < STALE_MAX:
                    return hit[1], hit[0], True
            raise
        with _lock:
            _fail.pop(url, None)
            if len(_cache) > 100:
                _cache.clear()
            got = NOW_FN()
            _cache[url] = (got, data)
        return data, got, False
    finally:
        _fetch_lock.release()


def clear_cache():
    with _lock:
        _cache.clear()
        _fail.clear()


# ----------------------------------------------------------------------------------------------- parsing
def _num(v):
    if isinstance(v, bool) or v is None:
        return None
    try:
        f = float(v)
    except (TypeError, ValueError, OverflowError):
        return None
    return f if math.isfinite(f) else None


def _nonneg(v, cap=1e13):
    f = _num(v)
    return f if f is not None and 0 <= f <= cap else None


def _pct_ok(v):
    f = _num(v)
    return f if f is not None and -100.0 <= f <= 1e6 else None


def _int(v):
    f = _num(v)
    return int(f) if f is not None and 0 <= f < 1e9 else None


def clean_symbol(s):
    s = re.sub(r"[^A-Za-z0-9$._\-]", "", str(s or ""))[:12]
    return s or "?"


def _created(iso):
    try:
        return datetime.strptime(str(iso), "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).timestamp()
    except (TypeError, ValueError):
        return None


def _rel_id(x, name):
    try:
        v = x["relationships"][name]["data"]["id"]
        return str(v) if v else None
    except (KeyError, TypeError):
        return None


def parse_pool(x, included=None, now=None):
    """One GeckoTerminal pool object -> dict, or None when it is unusable."""
    now = NOW_FN() if now is None else now
    if not isinstance(x, dict) or not isinstance(x.get("attributes"), dict):
        return None
    a = x["attributes"]
    addr = str(a.get("address") or "")
    if not _ADDR_RE.match(addr):
        return None
    base_id = _rel_id(x, "base_token") or ""
    mint = base_id.split("_", 1)[1] if base_id.startswith("solana_") else ""
    if mint and not _ADDR_RE.match(mint):
        mint = ""
    sym = None
    if included and base_id in included:
        sym = included[base_id].get("symbol")
    if not sym:
        sym = str(a.get("name") or "?").split(" / ")[0]
    tx = a.get("transactions") if isinstance(a.get("transactions"), dict) else {}
    vol = a.get("volume_usd") if isinstance(a.get("volume_usd"), dict) else {}
    pc = a.get("price_change_percentage") if isinstance(a.get("price_change_percentage"), dict) else {}

    def t(win, k):
        w = tx.get(win) if isinstance(tx.get(win), dict) else {}
        return _int(w.get(k))

    created = _created(a.get("pool_created_at"))
    age_h = (now - created) / 3600.0 if created and created <= now + 3600 else None
    return {
        "pool": addr, "mint": mint, "symbol": clean_symbol(sym),
        "quote": clean_symbol(str(a.get("name") or "").split(" / ")[1] if " / " in str(a.get("name") or "") else ""),
        "dex": re.sub(r"[^a-z0-9\-]", "", str(_rel_id(x, "dex") or "").lower())[:24],
        "price": _nonneg(a.get("base_token_price_usd"), 1e9),
        "price_q": _nonneg(a.get("base_token_price_quote_token"), 1e15),
        "quote_usd": _nonneg(a.get("quote_token_price_usd"), 1e9),
        "liq": _nonneg(a.get("reserve_in_usd")),
        "fdv": _nonneg(a.get("fdv_usd"), 1e15),
        "mcap": _nonneg(a.get("market_cap_usd"), 1e15),
        "v1": _nonneg(vol.get("h1")), "v6": _nonneg(vol.get("h6")), "v24": _nonneg(vol.get("h24")),
        "c1": _pct_ok(pc.get("h1")), "c6": _pct_ok(pc.get("h6")), "c24": _pct_ok(pc.get("h24")),
        "b1": t("h1", "buys"), "s1": t("h1", "sells"), "tr1": t("h1", "unique_traders"),
        "buyers1": t("h1", "buyers"), "sellers1": t("h1", "sellers"),
        "b24": t("h24", "buys"), "s24": t("h24", "sells"), "tr24": t("h24", "unique_traders"),
        "buyers24": t("h24", "buyers"), "sellers24": t("h24", "sellers"),
        "age_h": age_h,
    }


def parse_pool_list(d, now=None):
    if not isinstance(d, dict) or not isinstance(d.get("data"), list):
        raise InvalidData("no pool list")
    inc = {}
    for i in d.get("included") or []:
        if isinstance(i, dict) and i.get("type") == "token" and isinstance(i.get("attributes"), dict):
            inc[str(i.get("id"))] = i["attributes"]
    out = []
    seen = set()
    for x in d["data"][:60]:
        p = parse_pool(x, inc, now)
        if p and p["pool"] not in seen:
            seen.add(p["pool"])
            out.append(p)
    return out


# ----------------------------------------------------------------------------------------------- scoring
def momentum(p):
    """(score 0-100, {part: points}) from public pool numbers (v2 M1: no points for price rises or one-sided buying).
    Rows with a serious flag are capped at SERIOUS_CAP. Missing numbers score 0 for their part."""
    parts = {}
    v1, v6 = p.get("v1"), p.get("v6")
    pts = 0
    if v1 is not None and v6 is not None and v1 > 0:
        avg = v6 / 6.0
        r = v1 / avg if avg > 0 else 3.0
        pts = 35 if r >= 2.0 else 26 if r >= 1.2 else 17 if r >= 0.8 else 9 if r >= 0.4 else 0
        if v1 < MIN_SPEED_VOL:   # a speed-up on a few dollars of volume means little
            pts = min(pts, 9)
    parts["speed"] = pts
    tr = p.get("tr1")
    if tr is None and p.get("buyers1") is not None and p.get("sellers1") is not None:
        tr = p["buyers1"] + p["sellers1"]
    tr = tr or 0
    parts["traders"] = 30 if tr >= 300 else 22 if tr >= 100 else 15 if tr >= 30 else 7 if tr >= 10 else 0
    b, s = p.get("b1"), p.get("s1")
    pts = 0
    if b is not None and s is not None and b + s >= 5:
        share = b / float(b + s)
        pts = int(round(20 * max(0.0, 1.0 - abs(share - 0.5) / 0.4)))
        if _one_sided(b, s):
            pts = 0
    parts["two_sided"] = pts
    liq = p.get("liq") or 0
    parts["pool"] = 15 if liq >= 250_000 else 11 if liq >= 50_000 else 6 if liq >= 10_000 else 0
    score = int(min(100, sum(parts.values())))
    if has_serious(p):
        score = min(score, SERIOUS_CAP)
    return score, parts


def _one_sided(b, s):
    return b is not None and s is not None and b + s >= 50 and not 0.1 < b / float(b + s) < 0.9


def label(score):
    """v2 M1: neutral activity labels, no fire emoji."""
    if score >= 70:
        return "\U0001F4F6 Very busy"
    if score >= 45:
        return "\U0001F4F6 Busy"
    if score >= 25:
        return "\U0001F4C9 Slowing"
    return "\U0001F634 Quiet"


def flag_items(p):
    """[(text, serious)] with the fake-CCAT flag always first (v2 M2)."""
    out = []
    sym = (p.get("symbol") or "").upper()
    if "CCAT" in sym and p.get("mint") != CCAT_MINT:
        out.append(("FAKE: uses the CCAT name but is NOT official $CCAT", True))
    liq, fdv = p.get("liq"), p.get("fdv")
    if liq is None:
        out.append(("pool cash unknown", False))
    elif liq < 10_000:
        out.append(("thin pool (under $10K cash)", True))
    if p.get("dex") in LAUNCH_CURVE_DEXES:
        out.append(("still on a launch curve", True))
    b, s = p.get("b1"), p.get("s1")
    if _one_sided(b, s):
        out.append(("one-sided trading (1h), possibly bots", True))
    c24 = p.get("c24")
    if c24 is not None and c24 >= 500:
        out.append(("already up %s in 24h" % _pct(c24), True))
    if liq and p.get("v24") and p["v24"] / liq > 50:
        out.append(("24h volume %sx pool cash (check /vol)" % _short_num(p["v24"] / liq), True))
    if liq and fdv and liq < FDV_FLAG_MAX_LIQ and fdv / liq > 30:
        out.append(("FDV %sx pool cash" % _short_num(fdv / liq), False))
    age = p.get("age_h")
    if age is not None and age < 6:
        out.append(("under 6 hours old", False))
    if b is not None and s is not None and s >= 10 and s > b * 1.3:
        out.append(("sellers outnumber buyers (1h)", False))
    c6 = p.get("c6")
    if c6 is not None and c6 <= -50:
        out.append(("down %s in 6h" % _pct(c6), False))
    return out


def flags(p):
    return [t for t, _s in flag_items(p)]


def has_serious(p):
    return any(sv for _t, sv in flag_items(p))


def sort_rows(pools):
    """v2 M1: clean rows first, then by score, then by 1h volume."""
    return sorted(pools, key=lambda p: (has_serious(p), -momentum(p)[0], -(p.get("v1") or 0)))


# ----------------------------------------------------------------------------------------------- formatting
def _short_num(v):
    return "%.0f" % v if v >= 10 else "%.1f" % v


def _money(v):
    if v is None:
        return "unknown"
    if v >= 1e9:
        return "$%.2fB" % (v / 1e9)
    if v >= 1e6:
        return "$%.2fM" % (v / 1e6)
    if v >= 1e3:
        return "$%.1fK" % (v / 1e3)
    if v >= 1:
        return "$%.0f" % v
    return "$%.2f" % v


def _price(v):
    if v is None:
        return "unknown"
    if v >= 1:
        return "${:,.2f}".format(v)
    if v >= 0.01:
        return "$%.4f" % v
    return "$%.3g" % v if v >= 1e-4 else "$%.4g" % v


def _pct(v):
    if v is None:
        return "unknown"
    if abs(v) >= 1000:
        return "{:+,.0f}%".format(v)
    return "%+.1f%%" % v


def _age(h):
    if h is None:
        return "age unknown"
    if h < 1:
        return "%dm old" % max(1, int(h * 60))
    if h < 48:
        return "%.0fh old" % h
    return "%.0fd old" % (h / 24.0)


def _short_mint(m):
    return (m[:4] + "\u2026" + m[-4:]) if m and len(m) > 10 else "unknown"


def _buy_share(b, s):
    if b is None or s is None or b + s == 0:
        return "no trades"
    return "%d%% buys (%d/%d)" % (round(100.0 * b / (b + s)), b, s)


def _when_pt(ts):
    from zoneinfo import ZoneInfo
    return datetime.fromtimestamp(ts, ZoneInfo("America/Vancouver")).strftime("%-I:%M %p PT")


def _stale_note(stale, fetched, now):
    if not stale:
        return ""
    return "\n(Source is busy, showing data from %d min ago.)" % max(1, int((now - fetched) // 60))


TOP_NOTE = "\u26A0\uFE0F Activity only, NOT a buy list and NOT a safety check. Fake coins copy these tickers: check the CA."


def row_text(i, p):
    sc, _parts = momentum(p)
    head = "%d. $%s  %s %d/100%s" % (i, p["symbol"], label(sc), sc, " (capped: serious flag)" if has_serious(p) else "")
    l2 = "1h %s \u00B7 24h %s \u00B7 Vol 1h %s \u00B7 Cash %s" % (_pct(p.get("c1")), _pct(p.get("c24")), _money(p.get("v1")),
                                                               _money(p.get("liq")))
    l3 = "%s \u00B7 %s \u00B7 CA %s" % (_buy_share(p.get("b1"), p.get("s1")), _age(p.get("age_h")), _short_mint(p.get("mint")))
    fl = flags(p)
    lines = [head, "   " + l2, "   " + l3]
    if fl:
        lines.append("   \u26A0\uFE0F " + "; ".join(fl[:4]))   # fake-CCAT flag is first, so never cut off (v2 M2)
    return "\n".join(lines)


VIEWS = {
    "hot": ("\U0001F4F6 Busy now on Solana", "GeckoTerminal trending pools, ranked by activity (clean rows first)."),
    "fresh": ("\U0001F331 Fresh launches (under 3 days)", "Trending pools under 72h old with at least $5K pool cash."),
    "top": ("\U0001F4CA Most traded on Solana", "Solana pools with the most trades in the last 24h (pools under $10K cash, "
                                               "with no trading this hour, or with implausible volume left out)."),
}


def dedupe_by_token(pools):
    """One row per token: keep the pool with the most pool cash (input order otherwise kept)."""
    best = {}
    for p in pools:
        k = p.get("mint") or p["pool"]
        if k not in best or (p.get("liq") or 0) > (best[k].get("liq") or 0):
            best[k] = p
    keep = {id(v) for v in best.values()}
    return [p for p in pools if id(p) in keep]


def top_ok(p):
    liq, v24 = p.get("liq") or 0, p.get("v24") or 0
    tx = (p.get("b24") or 0) + (p.get("s24") or 0)
    return (liq >= TOP_MIN_LIQ and tx >= TOP_MIN_TX24 and v24 <= liq * TOP_MAX_TURNOVER
            and (p.get("v1") or 0) > 0)


def board(view, now=None):
    """(text) for hot / fresh / top. Raises on a source failure."""
    now = NOW_FN() if now is None else now
    if view == "top":
        d, fetched, stale = _json(URL_TOPVOL)
        pools = dedupe_by_token([p for p in parse_pool_list(d, now) if top_ok(p)])
        pools.sort(key=lambda p: -((p.get("b24") or 0) + (p.get("s24") or 0)))
    else:
        d, fetched, stale = _json(URL_TRENDING % 1)
        pools = parse_pool_list(d, now)
        if view == "fresh":
            try:
                d2, f2, s2 = _json(URL_TRENDING % 2)
                fetched, stale = min(fetched, f2), stale or s2
                seen = {p["pool"] for p in pools}
                pools += [p for p in parse_pool_list(d2, now) if p["pool"] not in seen]
            except Exception as e:  # noqa: BLE001 - page 2 is optional
                sys.stderr.write("momentum page 2 failed: %s\n" % type(e).__name__)
            pools = [p for p in pools if p.get("age_h") is not None and p["age_h"] <= FRESH_MAX_AGE_H
                     and (p.get("liq") or 0) >= FRESH_MIN_LIQ]
        pools = sort_rows(dedupe_by_token(pools))
    title, sub = VIEWS[view]
    lines = [title, TOP_NOTE, sub, ""]
    if not pools:
        lines.append("Nothing matches right now. Try again later.")
    for i, p in enumerate(pools[:BOARD_ROWS], 1):
        lines += [row_text(i, p), ""]
    lines += ["Activity score = volume speed-up, traders, two-sided trading and pool cash. It gives no points for price "
              "rises. It is NOT a safety check and NOT a buy signal. Most busy coins fall back. Check any coin with /rugscore first.",
              "Data fetched %s \u00B7 Source: GeckoTerminal%s" % (_when_pt(fetched), _stale_note(stale, fetched, now)), "", NFA]
    return "\n".join(lines)


GROUP_TEXT = (ICON + " Momentum Board\n\n"
              "\u26A0\uFE0F Activity only, NOT a buy list and NOT a safety check. Busy coins often dump, and fake coins copy "
              "popular tickers.\n\n"
              "The full board (with risk flags and contract addresses) and the $CCAT pool pulse open in a private chat: "
              "tap below.\n\n" + NFA)


def group_text():
    """v2 H1: the group post names no coins and needs no network call."""
    return GROUP_TEXT


# ----------------------------------------------------------------------------------------------- $CCAT pulse
def split_move(ccat_usd_pct, cost_usd_pct):
    """CCAT's own move vs COST, from its USD move and COST's USD move. None when unknown."""
    if ccat_usd_pct is None or cost_usd_pct is None or cost_usd_pct <= -100:
        return None
    v = ((1 + ccat_usd_pct / 100.0) / (1 + cost_usd_pct / 100.0) - 1) * 100.0
    return v if math.isfinite(v) else None


def pick_ccat_pool(pools):
    """The official $CCAT pool: base token is the official mint, highest pool cash, COST-quoted preferred."""
    mine = [p for p in pools if p.get("mint") == CCAT_MINT]
    if not mine:
        return None
    mine.sort(key=lambda p: (p.get("quote", "").upper() != "COST", -(p.get("liq") or 0)))
    return mine[0]


def pick_cost_change(pools):
    """COST's 24h USD change from its biggest pool where COST is the base token."""
    mine = [p for p in pools if p.get("mint") == COST_MINT and p.get("c24") is not None]
    if not mine:
        return None
    mine.sort(key=lambda p: -(p.get("liq") or 0))
    return mine[0]["c24"]


def parse_trades(d, now=None):
    """(trades in the last 24h, complete, oldest_ts) or None. complete is False when GeckoTerminal returned its full
    TRADES_CAP list, so the trades may cover only part of the 24 hours (v2 M4)."""
    now = NOW_FN() if now is None else now
    out = []
    if not isinstance(d, dict) or not isinstance(d.get("data"), list):
        return None
    raw = d["data"]
    for x in raw[:TRADES_CAP]:
        a = x.get("attributes") if isinstance(x, dict) else None
        if not isinstance(a, dict) or a.get("is_anomalous"):
            continue
        kind = a.get("kind")
        usd = _nonneg(a.get("volume_in_usd"), 1e10)
        ts = _created(a.get("block_timestamp"))
        if kind not in ("buy", "sell") or usd is None or ts is None or now - ts > 86400 or ts > now + 600:
            continue
        out.append({"kind": kind, "usd": usd, "ts": ts})
    oldest = min((t["ts"] for t in out), default=None)
    return out, len(raw) < TRADES_CAP, oldest


def parse_ohlcv(d):
    try:
        rows = d["data"]["attributes"]["ohlcv_list"]
    except (KeyError, TypeError):
        return None
    out = []
    for r in rows[:7] if isinstance(rows, list) else []:
        if not isinstance(r, list) or len(r) < 6:
            continue
        ts, close, vol = _num(r[0]), _nonneg(r[4], 1e9), _nonneg(r[5])
        if ts is None or close is None or vol is None:
            continue
        out.append((ts, close, vol))
    out.sort()
    return out


def load_hist():
    """Snapshot rows with a float "t" (v2 L5: text or bad times are dropped, never crash the pulse)."""
    try:
        with open(HIST_PATH, encoding="utf-8") as f:
            rows = json.load(f)
    except FileNotFoundError:
        return []
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("momentum history read failed: %s\n" % type(e).__name__)
        return []
    out = []
    for r in rows if isinstance(rows, list) else []:
        if not isinstance(r, dict) or isinstance(r.get("t"), (bool, str)):
            continue
        t = _num(r.get("t"))
        if t is None or t <= 0:
            continue
        out.append(dict(r, t=float(t)))
    out.sort(key=lambda r: r["t"])
    return out


def save_snapshot(p, now):
    """Pool-level snapshot only (no member data). At most one per HIST_MIN_GAP. Returns the history list."""
    with _hist_lock:
        rows = load_hist()
        if rows and now - rows[-1]["t"] < HIST_MIN_GAP:
            return rows
        rows.append({"t": float(now), "pool": p.get("pool"), "price": p.get("price"), "liq": p.get("liq"), "v24": p.get("v24")})
        rows = [r for r in rows if now - r["t"] <= HIST_KEEP_SECONDS][-HIST_MAX_ROWS:]
        try:
            os.makedirs(HIST_DIR, exist_ok=True)
            tmp = HIST_PATH + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(rows, f)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, HIST_PATH)
        except Exception as e:  # noqa: BLE001
            sys.stderr.write("momentum history write failed: %s\n" % type(e).__name__)
        return rows


def liq_trend(rows, liq, now, pool=None):
    """Pool cash now vs the snapshot of the SAME pool closest to 24h ago (else the oldest one at least 2h old)."""
    if liq is None:
        return None
    old = [r for r in rows if 2 * 3600 <= now - r["t"] and _num(r.get("liq")) and (pool is None or r.get("pool") == pool)]
    if not old:
        return None
    best = min(old, key=lambda r: abs((now - r["t"]) - 86400))
    prev = _num(best["liq"])
    if not prev:
        return None
    hrs = (now - best["t"]) / 3600.0
    span = "%.0f hours" % hrs if hrs < 48 else "%.0f days" % (hrs / 24)
    return "Pool cash vs %s ago: %s (%s then)" % (span, _pct((liq / prev - 1) * 100.0), _money(prev))


def _official_pool(now):
    """(pool, fetched, stale): from the token's pool list, else the known pool address (v2 L6)."""
    try:
        d, fetched, stale = _json(URL_TOKEN_POOLS % CCAT_MINT)
        p = pick_ccat_pool(parse_pool_list(d, now))
        if p is not None:
            return p, fetched, stale
    except DeadlineHit:
        raise
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("momentum token pools failed: %s\n" % type(e).__name__)
    d, fetched, stale = _json(URL_POOL % CCAT_POOL_FALLBACK)
    x = d.get("data") if isinstance(d, dict) else None
    p = parse_pool(x, None, now) if isinstance(x, dict) else None
    if p is None or p.get("mint") != CCAT_MINT:
        raise InvalidData("no official pool")
    if not p.get("quote") or p["quote"] == "?":
        p["quote"] = "COST"
    return p, fetched, stale


def ccat_pulse(now=None):
    now = NOW_FN() if now is None else now
    p, fetched, stale = _official_pool(now)
    cost_c24 = None
    try:
        dc, f2, s2 = _json(URL_TOKEN_POOLS % COST_MINT)
        fetched, stale = min(fetched, f2), stale or s2
        cost_c24 = pick_cost_change(parse_pool_list(dc, now))
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("momentum COST lookup failed: %s\n" % type(e).__name__)
    trades = None
    try:
        dt, f3, s3 = _json(URL_TRADES % p["pool"])
        fetched, stale = min(fetched, f3), stale or s3
        trades = parse_trades(dt, now)
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("momentum trades lookup failed: %s\n" % type(e).__name__)
    candles = None
    try:
        do, f4, s4 = _json(URL_OHLCV % p["pool"])
        fetched, stale = min(fetched, f4), stale or s4
        candles = parse_ohlcv(do)
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("momentum candles lookup failed: %s\n" % type(e).__name__)
    rows = save_snapshot(p, fetched) if not stale else load_hist()
    return render_pulse(p, cost_c24, trades, candles, rows, now, stale, fetched)


def render_pulse(p, cost_c24, trades, candles, rows, now, stale=False, fetched=None):
    fetched = now if fetched is None else fetched
    L = [CAT + " $CCAT Pool Pulse (official pool, priced in COST)", ""]
    live = p["price_q"] * p["quote_usd"] if p.get("price_q") and p.get("quote_usd") else p.get("price")
    L.append("Price: %s \u00B7 %s COST" % (_price(live), ("%.4g" % p["price_q"]) if p.get("price_q") else "unknown"))
    L.append("Value (FDV): %s \u00B7 Pool cash: %s" % (_money(p.get("fdv")), _money(p.get("liq"))))
    L.append("Change: 1h %s \u00B7 6h %s \u00B7 24h %s" % (_pct(p.get("c1")), _pct(p.get("c6")), _pct(p.get("c24"))))
    no_trades = (p.get("b24"), p.get("s24")) == (0, 0)
    own = split_move(p.get("c24"), cost_c24)
    if no_trades and cost_c24 is not None:
        L.append("24h: no $CCAT trades, so its price in COST did not change. Its dollar value follows COST (%s)."
                 % _pct(cost_c24))
    elif cost_c24 is not None and own is not None:
        L.append("24h move split: COST %s \u00B7 $CCAT vs COST %s" % (_pct(cost_c24), _pct(own)))
        L.append("(Because $CCAT is priced in COST, a COST move changes $CCAT's dollar price too.)")
    else:
        L.append("24h move split: unknown (COST price change unavailable)")
    L.append("")
    L.append("Last 24h: volume %s \u00B7 %s \u00B7 %s traders" % (
        _money(p.get("v24")), _buy_share(p.get("b24"), p.get("s24")), p.get("tr24") if p.get("tr24") is not None else "unknown"))
    if p.get("liq") and p.get("v24") is not None:
        L.append("Turnover: %.1f%% of pool cash traded in 24h" % (100.0 * p["v24"] / p["liq"]))
    if trades is None:
        L.append("Big trades: unknown right now")
    elif not trades[0]:
        L.append("Big trades: no trades in the last 24 hours")
    else:
        tlist, complete, oldest = trades
        span = "24h" if complete else "last %d trades, since %s" % (len(tlist), _when_pt(oldest))
        bu = sum(t["usd"] for t in tlist if t["kind"] == "buy")
        se = sum(t["usd"] for t in tlist if t["kind"] == "sell")
        tot = bu + se
        L.append("Buy vs sell dollars (%s): %s bought, %s sold%s" % (
            span, _money(bu), _money(se), (" \u2192 %d%% buying" % round(100 * bu / tot)) if tot > 0 else ""))
        big = sorted(tlist, key=lambda t: -t["usd"])[:5]
        L.append("Biggest trades (%s):" % span)
        for t in big:
            mins = int(max(0.0, now - t["ts"]) // 60)
            L.append("  %s %s \u00B7 %s" % ("\U0001F7E2 buy " if t["kind"] == "buy" else "\U0001F534 sell", _money(t["usd"]),
                                          ("%dm ago" % mins) if mins < 60 else ("%dh ago" % (mins // 60))))
    tr = liq_trend(rows or [], p.get("liq"), now, p.get("pool"))
    if tr:
        L.append(tr)
    if candles:
        L.append("")
        L.append("Last %d trading days (UTC day \u00B7 close \u00B7 volume; days with no trades are skipped):" % len(candles))
        for ts, close, vol in candles:
            L.append("  %s \u00B7 %s \u00B7 %s" % (datetime.fromtimestamp(ts, timezone.utc).strftime("%b %d"), _price(close),
                                              _money(vol)))
    L += ["", "Official mint: %s" % CCAT_MINT,
          "Pool cash is what the pool holds on both sides; thin pools move a lot on small trades. Not advice.",
          "Data fetched %s \u00B7 Source: GeckoTerminal%s" % (_when_pt(fetched), _stale_note(stale, fetched, now)), "", NFA]
    return "\n".join(L)


# ----------------------------------------------------------------------------------------------- screens / buttons
def _btn(text, data):
    return {"text": text, "callback_data": CALLBACK_PREFIX + data}


def keyboard():
    return {"inline_keyboard": [
        [_btn("\U0001F4F6 Busy now", "hot"), _btn("\U0001F331 Fresh", "fresh")],
        [_btn("\U0001F4CA Most traded", "top"), _btn(CAT + " $CCAT pulse", "ccat")],
        [_btn("\u2753 How to read this", "how")],
    ]}


def how_text():
    return "\n".join([
        ICON + " How to read the Momentum Board", "",
        "\u26A0\uFE0F Activity only, NOT a buy list and NOT a safety check.", "",
        "The activity score (0-100) adds up 4 public numbers:",
        "\u2022 Volume speed-up: last hour vs the 6-hour hourly average (35)",
        "\u2022 Traders in the last hour (30)",
        "\u2022 Two-sided trading: buys and sells balanced (20; 0 when one side is 90%+)",
        "\u2022 Pool cash, the money in the pool (15)",
        "Price rises get no points.", "",
        "70+ Very busy \u00B7 45+ Busy \u00B7 25+ Slowing \u00B7 under 25 Quiet", "",
        "\u26A0\uFE0F flags are reasons to be careful. A serious flag (fake CCAT, thin pool, launch curve, one-sided trading, "
        "already up 500%+, volume over 50x pool cash) caps the score at 40 and moves the coin below clean ones.", "",
        "Busy coins often dump. Never buy just because a coin is on this board. Check the contract address (CA), then "
        "/rugscore and /vol, and only use money you can lose.", "", NFA])


def screen(view):
    """Text for a view. Never raises."""
    _deadline.at = time.monotonic() + CHECK_DEADLINE
    try:
        if view == "how":
            return how_text()
        if view == "ccat":
            return ccat_pulse()
        return board(view)
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("momentum %s failed: %s\n" % (view, type(e).__name__))
        return UNKNOWN
    finally:
        _deadline.at = None


ARG_VIEWS = {"": "hot", "hot": "hot", "now": "hot", "trending": "hot", "fresh": "fresh", "new": "fresh",
             "launches": "fresh", "top": "top", "volume": "top", "ccat": "ccat", "$ccat": "ccat", "pulse": "ccat",
             "how": "how", "help": "how"}


def _work(B, chat_id, view, why):
    text = screen(view)
    try:
        B.send(text, why, chat_id=chat_id, reply_markup=keyboard())
    except Exception as e:  # noqa: BLE001
        B.log("momentum_send_error", error=type(e).__name__)


def _work_edit(B, chat_id, mid, view):
    text = screen(view)
    _edit(B, chat_id, mid, text, keyboard())


def _work_group(B, msg):
    markup = {"inline_keyboard": [[{"text": ICON + " Open the full Momentum Board", "url": deep_link()}]]}
    GB.send(B, msg, group_text(), False, "command:/momentum:group", markup=markup)


def _pasted_secret(rest):
    s = str(rest or "").strip()
    if not s:
        return False
    if s.lower() in ARG_VIEWS:
        return False
    try:
        import dm_secret_guard
        if dm_secret_guard._strict_secret(s):
            return True
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("momentum strict secret check failed: %s\n" % type(e).__name__)
    try:
        import bip39_ratio
        if bip39_ratio.bip39_ratio_secret(s):
            return True
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("momentum bip39 check failed: %s\n" % type(e).__name__)
    try:
        import dm_secret_guard
        return bool(dm_secret_guard._last_resort(s))
    except Exception:  # noqa: BLE001
        return len(s.split()) >= 12


def run_secret_refusal(B, msg, private):
    GB.delete(B, msg, private, "momentum_secret_paste")
    B.log("momentum_secret_refused", private=private)
    GB.send(B, msg, "\U0001F6D1 STOP. That looks like a seed phrase or private key. I deleted it if I could. "
            "Never share it with anyone, not even a bot. If you pasted it anywhere online, move your funds to a new "
            "wallet. The Momentum Board never needs it.", private, "momentum_secret_warning")
    return True


def run(B, msg, rest, private):
    frm = msg.get("from") or {}
    if not allowed(B, frm):
        return False
    rest = str(rest or "").strip()
    if rest and _pasted_secret(rest):
        return run_secret_refusal(B, msg, private)
    uid = frm.get("id")
    if not private:   # v2 M3: every group call (any extra words) goes through the per-chat limit first
        chat = (msg.get("chat") or {}).get("id")
        if GROUP_COOL.hit("g:%s" % chat, float(cfg()["group_cooldown_seconds"])):
            B.log("momentum_group_rate_limited")
            return True
        _work_group(B, msg)
        return True
    view = ARG_VIEWS.get(rest.lower())
    if view is None:
        GB.send(B, msg, USAGE, private, "command:/momentum:usage")
        return True
    if COOL.hit("u:%s" % uid, float(cfg()["user_cooldown_seconds"])) and not B.is_privileged(msg):
        if not COOL.hit("c:%s" % uid, float(cfg()["user_cooldown_seconds"])):
            GB.send(B, msg, "One moment, please. Try again in a few seconds.", True, "momentum_cooldown")
        return True
    chat_id = (msg.get("chat") or {}).get("id") or uid
    if not JOBS.try_start(_work, (B, chat_id, view, "private:/momentum:" + view), sync=SYNC):
        GB.send(B, msg, ICON + " The Momentum Board is busy right now. Please try again in a minute.", True, "momentum_busy")
    return True


def _answer_cb(B, cb, text=None):
    p = {"callback_query_id": cb.get("id")}
    if text:
        p["text"] = text
    try:
        B.act("answerCallbackQuery", "momentum_tap", **p)
    except Exception:  # noqa: BLE001
        sys.stderr.write("momentum: could not answer tap\n")


def _edit(B, chat_id, mid, text, markup):
    if chat_id and mid:
        try:
            res = B.act("editMessageText", "momentum_screen", chat_id=chat_id, message_id=mid, text=text, reply_markup=markup)
            if res and res.get("ok"):
                return
            if "not modified" in str((res or {}).get("description") or "").lower():
                return
        except Exception as e:  # noqa: BLE001
            sys.stderr.write("momentum edit failed: %s\n" % type(e).__name__)
    B.send(text, "private:momentum:screen", chat_id=chat_id, reply_markup=markup)


def _too_fast(uid):
    now = CLOCK()
    last = _TAP.get(uid, 0)
    _TAP[uid] = now
    if len(_TAP) > 5000:
        _TAP.clear()
    return now - last < 0.8


_CB_RE = re.compile(r"^mom:(hot|fresh|top|ccat|how)$")


def on_callback(B, cb):
    data = str(cb.get("data") or "")
    m = _CB_RE.match(data)
    if not m:
        if data.startswith(CALLBACK_PREFIX):
            _answer_cb(B, cb)
            return True
        return False
    frm = cb.get("from") or {}
    uid = frm.get("id")
    if not uid:
        return False
    if not allowed(B, frm):
        _answer_cb(B, cb, "The Momentum Board is switched off right now.")
        return True
    msg = cb.get("message") or {}
    if (msg.get("chat") or {}).get("type") != "private":
        try:
            B.act("answerCallbackQuery", "momentum_open_private", callback_query_id=cb.get("id"), url=deep_link())
        except Exception:  # noqa: BLE001
            sys.stderr.write("momentum: could not answer tap\n")
        return True
    if _too_fast(uid):
        _answer_cb(B, cb)
        return True
    _answer_cb(B, cb)
    chat_id = (msg.get("chat") or {}).get("id") or uid
    view = m.group(1)
    if not JOBS.try_start(_work_edit, (B, chat_id, msg.get("message_id"), view), sync=SYNC):
        B.send(ICON + " The Momentum Board is busy right now. Please try again in a minute.", "private:momentum:busy",
               chat_id=chat_id)
    return True
