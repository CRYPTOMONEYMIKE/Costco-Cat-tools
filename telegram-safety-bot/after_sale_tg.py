#!/usr/bin/env python3
"""/aftersale After-the-Sale Check for the Costco Cat group (Dec 29 2026).

Enter a coin and the date it was sold to see what its price did 1 day, 1 week and 1 month later, as a lesson about
selling early or late.
/aftersale SOL 2026-12-01
/aftersale btc Dec 1 2026
/aftersale ETH 2026/11/15
The /tools button asks for the coin and date in a private chat.
Free public DefiLlama Coins historical prices only (coins.llama.fi), no Helius, read-only, stores no member data.
Downloads are bounded (size cap, overall deadline, redirects refused before following).
Missing or failed data is shown as "unknown", never guessed.
Moderation: this tool never exempts anything from moderation (mod_input_ok is always False).
Config: config.json -> "after_sale": {"mode": "off|admins|public", "user_cooldown_seconds": 10, "cache_seconds": 3600}.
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
from datetime import datetime, timedelta, timezone

import guided_base as GB

HERE = os.path.dirname(os.path.abspath(__file__))
KEY = "aftersale"
CFG_PATH = os.path.join(HERE, "config.json")
DEFAULTS = {"mode": "off", "user_cooldown_seconds": 10, "cache_seconds": 3600}
MOD_EXEMPT = False
RUN_ON_OPEN = False
COMMANDS = ("aftersale",)
MENU_BUTTON = {"text": "\U0001F9FE After-the-Sale Check", "callback_data": "aftersale:open"}
ICON = "\U0001F9FE"
NFA = "NFA \u00B7 DYOR \U0001F431\U0001F6E1\uFE0F"
COINS = {
    "btc": ("BTC", "Bitcoin", "coingecko:bitcoin"),
    "eth": ("ETH", "Ethereum", "coingecko:ethereum"),
    "sol": ("SOL", "Solana", "coingecko:solana"),
}
ALIASES = {"btc": "btc", "bitcoin": "btc", "xbt": "btc", "eth": "eth", "ethereum": "eth", "ether": "eth",
           "sol": "sol", "solana": "sol"}
HORIZONS = (("1 day later", 1), ("1 week later", 7), ("1 month later", 30))
HOST = "coins.llama.fi"
MAX_BYTES = 1_000_000
FETCH_DEADLINE = 20.0
CHUNK = 64 * 1024
MAX_GAP = 36 * 3600          # a price sample further than this from the wanted time is not used
EARLIEST = datetime(2013, 1, 1, tzinfo=timezone.utc)
JOBS = GB.Jobs(max_running=2, max_waiting=6)
COOL = GB.Cooldown()
SYNC = False
FETCH_FN = None      # test hook: FETCH_FN(url) -> parsed JSON

USAGE = (ICON + " After-the-Sale Check\n\nSend a coin and the date it was sold, like:\n"
         "SOL 2026-12-01\nBTC Dec 1 2026\n\nCoins: BTC, ETH, SOL. Dates are read in UTC.\n\n" + NFA)
UNKNOWN = ICON + " I couldn't get the price history right now, so this is unknown. Please try again in a few minutes.\n\n" + NFA

LIMITS = {"user_cooldown_seconds": (0.0, 3600.0), "cache_seconds": (30.0, 86400.0)}


def cfg():
    """Cooldown and cache settings must be finite numbers within sensible limits; anything else falls back to
    DEFAULTS. An unknown mode counts as off."""
    c = dict(DEFAULTS)
    try:
        with open(CFG_PATH, encoding="utf-8") as f:
            top = json.load(f)
        section = top.get("after_sale") if isinstance(top, dict) else None
        if isinstance(section, dict):
            c.update(section)
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("after_sale config read failed: %s\n" % type(e).__name__)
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
    return USAGE.rsplit("\n\n" + NFA, 1)[0]


def redact_for_log(text):
    return None


def mod_input_ok(rest):
    """Never exempt. /aftersale messages always go through normal moderation, in every mode."""
    return False


# ---------- input ----------
_MONTH_NAMES = (("january", "jan"), ("february", "feb"), ("march", "mar"), ("april", "apr"), ("may",), ("june", "jun"),
                ("july", "jul"), ("august", "aug"), ("september", "sep", "sept"), ("october", "oct"),
                ("november", "nov"), ("december", "dec"))
_MONTHS = {name: i for i, names in enumerate(_MONTH_NAMES, 1) for name in names}
_ISO_RE = re.compile(r"^(\d{4})([-/.])(\d{1,2})\2(\d{1,2})$")
_MDY_RE = re.compile(r"^([a-z]{3,9})\.? (\d{1,2})(?:st|nd|rd|th)?,? (\d{4})$")
_DMY_RE = re.compile(r"^(\d{1,2})(?:st|nd|rd|th)? ([a-z]{3,9})\.?,? (\d{4})$")


def parse_date(s):
    """Return a UTC datetime at 00:00 for YYYY-MM-DD, YYYY/MM/DD, 'Dec 1 2026', 'December 1, 2026' or '1 Dec 2026'.
    None when it isn't a real date."""
    s = re.sub(r"\s+", " ", str(s or "").strip().lower())
    y = m = d = None
    g = _ISO_RE.match(s)
    if g:
        y, m, d = int(g.group(1)), int(g.group(3)), int(g.group(4))
    else:
        g = _MDY_RE.match(s)
        if g and g.group(1) in _MONTHS:
            y, m, d = int(g.group(3)), _MONTHS[g.group(1)], int(g.group(2))
        else:
            g = _DMY_RE.match(s)
            if g and g.group(2) in _MONTHS:
                y, m, d = int(g.group(3)), _MONTHS[g.group(2)], int(g.group(1))
    if y is None:
        return None
    try:
        return datetime(y, m, d, tzinfo=timezone.utc)
    except ValueError:
        return None


def parse_input(rest):
    """(coin_key, date, error). error is None, 'usage', 'coin', 'date', 'future' or 'old'."""
    s = re.sub(r"\s+", " ", str(rest or "").strip())
    if not s:
        return None, None, "usage"
    toks = s.split(" ")
    coin = ALIASES.get(toks[0].lower().lstrip("$"))
    date_s = " ".join(toks[1:])
    if coin is None:
        coin = ALIASES.get(toks[-1].lower().lstrip("$"))
        date_s = " ".join(toks[:-1])
    if coin is None:
        return None, None, "coin"
    if not date_s:
        return coin, None, "date"
    dt = parse_date(date_s)
    if dt is None:
        return coin, None, "date"
    if dt < EARLIEST:
        return coin, dt, "old"
    if dt.timestamp() > time.time() - 3600:
        return coin, dt, "future"
    return coin, dt, None


# ---------- fetching ----------
_cache = {}
_lock = threading.Lock()
_key_locks = {}
_fail = {}
FAIL_TTL = 60.0


class FetchFailed(Exception):
    """A recent failure is cached; don't download again yet."""


class _SameHostRedirect(urllib.request.HTTPRedirectHandler):
    """Refuse any redirect that leaves https://coins.llama.fi, before following it."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not _ok_url(newurl):
            raise urllib.error.HTTPError(newurl, code, "redirect outside coins.llama.fi refused", headers, fp)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_OPENER = urllib.request.build_opener(_SameHostRedirect)


def _ok_url(url):
    """https, host coins.llama.fi, default port or 443, no username or password."""
    try:
        parts = urllib.parse.urlsplit(url)
        if parts.scheme != "https" or (parts.hostname or "").lower() != HOST:
            return False
        if parts.username is not None or parts.password is not None or "@" in parts.netloc:
            return False
        return parts.port in (None, 443)
    except ValueError:
        return False


def _fetch(url):
    if FETCH_FN is not None:
        return FETCH_FN(url)
    if not _ok_url(url):
        raise ValueError("unexpected url")
    req = urllib.request.Request(url, headers={"User-Agent": "CostcoCat-after-sale/1.0", "Accept": "application/json"})
    deadline = time.monotonic() + FETCH_DEADLINE
    buf = bytearray()
    with _OPENER.open(req, timeout=10) as r:  # noqa: S310 - fixed https host, redirects checked first
        if not _ok_url(r.geturl()):
            raise ValueError("redirected")
        while True:
            if time.monotonic() > deadline:
                raise TimeoutError("price download deadline")
            chunk = r.read1(CHUNK) if hasattr(r, "read1") else r.read(CHUNK)
            if not chunk:
                break
            buf += chunk
            if len(buf) > MAX_BYTES:
                raise ValueError("too big")
    return json.loads(bytes(buf))


NOW_TTL = 180.0          # L6: current prices use a short cache
MAX_KEYS = 500


def _prune_locked(now):
    """L9: drop expired failure entries and per-key locks nobody holds or waits on."""
    for k in [k for k, t in _fail.items() if now - t >= FAIL_TTL]:
        _fail.pop(k, None)
    if len(_key_locks) > MAX_KEYS or len(_fail) > MAX_KEYS:
        for k, lk in list(_key_locks.items()):
            if not lk.locked() and k not in _cache:
                _key_locks.pop(k, None)


def _cached(key, url, ttl=None, validate=None):
    if ttl is None:
        ttl = float(cfg().get("cache_seconds", 3600))
    with _lock:
        hit = _cache.get(key)
        if hit and time.time() - hit[0] < ttl:
            return hit[1]
        kl = _key_locks.setdefault(key, threading.Lock())
    with kl:
        with _lock:
            hit = _cache.get(key)
            if hit and time.time() - hit[0] < ttl:
                return hit[1]
            failed_at = _fail.get(key)
            if failed_at and time.time() - failed_at < FAIL_TTL:
                raise FetchFailed(key)
        try:
            data = _fetch(url)
            if not isinstance(data, dict):
                raise ValueError("bad price response")
        except Exception:
            with _lock:
                _fail[key] = time.time()
                _prune_locked(time.time())
            raise
        # L7: a response that fails validation is a failure (60 s), not a result cached for an hour.
        if validate is not None and not validate(data):
            with _lock:
                _fail[key] = time.time()
                _prune_locked(time.time())
            return data
        with _lock:
            _fail.pop(key, None)
            _cache[key] = (time.time(), data)
            if len(_cache) > 200:
                for k in sorted(_cache, key=lambda k: _cache[k][0])[:100]:
                    _cache.pop(k, None)
            _prune_locked(time.time())
        return data


def clear_cache():
    with _lock:
        _cache.clear()
        _fail.clear()
        for k, lk in list(_key_locks.items()):
            if not lk.locked():
                _key_locks.pop(k, None)


NOW_MAX_GAP = 2 * 3600   # L5: a "current" price older than this is not shown as now


def _price_of(data, coin_id, want_ts, max_gap=MAX_GAP):
    """(price, sample timestamp) from a DefiLlama response, only if the price is a finite positive number sampled
    near the wanted time. (None, None) otherwise."""
    bad = (None, None)
    coins = data.get("coins") if isinstance(data, dict) else None
    row = coins.get(coin_id) if isinstance(coins, dict) else None
    if not isinstance(row, dict):
        return bad
    p, ts = row.get("price"), row.get("timestamp")
    if isinstance(p, bool) or not isinstance(p, (int, float)) or not math.isfinite(p) or p <= 0:
        return bad
    if isinstance(ts, bool) or not isinstance(ts, (int, float)) or not math.isfinite(ts):
        return bad
    if abs(ts - want_ts) > max_gap:
        return bad
    # L7: a missing confidence is fine (live historical responses omit it); a present one must be a finite number.
    if "confidence" in row:
        conf = row.get("confidence")
        if isinstance(conf, bool) or not isinstance(conf, (int, float)) or not math.isfinite(conf) or conf < 0.5:
            return bad
    return float(p), float(ts)


def price_at(coin_key, ts):
    coin_id = COINS[coin_key][2]
    url = "https://%s/prices/historical/%d/%s" % (HOST, int(ts), coin_id)
    try:
        data = _cached("%s:%d" % (coin_key, int(ts)), url,
                       validate=lambda d: _price_of(d, coin_id, ts)[0] is not None)
        return _price_of(data, coin_id, ts)
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("after_sale %s price failed: %s\n" % (coin_key, type(e).__name__))
        return None, None


def price_now(coin_key, now=None):
    now = time.time() if now is None else now
    coin_id = COINS[coin_key][2]
    url = "https://%s/prices/current/%s" % (HOST, coin_id)
    try:
        data = _cached("%s:now" % coin_key, url, ttl=NOW_TTL,
                       validate=lambda d: _price_of(d, coin_id, time.time(), NOW_MAX_GAP)[0] is not None)
        return _price_of(data, coin_id, now, NOW_MAX_GAP)
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("after_sale %s current price failed: %s\n" % (coin_key, type(e).__name__))
        return None, None


# ---------- formatting ----------
def _money(p):
    if p is None:
        return "unknown"
    if p >= 1:
        return "$%s" % format(p, ",.2f")
    return "$%s" % format(p, ".6g")


def _pct(a, b):
    if a is None or b is None or a <= 0:
        return None
    try:
        x = (b - a) / a * 100.0
    except (OverflowError, ZeroDivisionError):
        return None
    # L8: an extreme price can overflow the percentage; show unknown instead of inf.
    return x if math.isfinite(x) else None


def _pct_text(x):
    if x is None:
        return "unknown"
    if abs(x) < 0.05:
        return "about the same"
    return "%s%.1f%%" % ("+" if x > 0 else "-", abs(x))


def _sample_note(sample, want, current=False):
    """L5: show the actual sample time when it differs from the wanted time by more than an hour."""
    if sample is None or abs(sample - want) <= 3600:
        return ""
    d = datetime.fromtimestamp(sample, timezone.utc)
    return " [sampled %s]" % d.strftime("%b %-d, %Y %-I:%M %p UTC")


def _day(dt):
    return dt.strftime("%b %-d, %Y")


def answer(rest, now=None):
    now = time.time() if now is None else now
    coin, dt, err = parse_input(rest)
    if err == "usage":
        return USAGE
    if err == "coin":
        return ICON + " I can check BTC, ETH or SOL. Send it like: SOL 2026-12-01\n\n" + NFA
    if err == "date":
        sym = COINS[coin][0]
        return ICON + " Add the sale date, like: %s 2026-12-01 (or %s Dec 1 2026).\n\n" % (sym, sym) + NFA
    if err == "old":
        return ICON + " Please use a sale date from 2013 or later.\n\n" + NFA
    if err == "future":
        return ICON + " That sale date isn't in the past yet. Send a past date, like: SOL 2026-12-01\n\n" + NFA
    sym, name, _cid = COINS[coin]
    sale_ts = dt.timestamp()
    sale, sale_sample = price_at(coin, sale_ts)
    lines = ["%s After-the-Sale Check: %s (%s)" % (ICON, name, sym),
             "Sale date: %s (price at 00:00 UTC)" % _day(dt),
             "Price on the sale date: %s%s" % (_money(sale), _sample_note(sale_sample, sale_ts))]
    later = []
    missing = []
    for label, days in HORIZONS:
        t = dt + timedelta(days=days)
        if t.timestamp() > now - 3600:
            lines.append("%s (%s): not reached yet" % (label, _day(t)))
            later.append((label, None))
            missing.append("%s not reached yet" % label)
            continue
        p, sample = price_at(coin, t.timestamp())
        ch = _pct(sale, p)
        lines.append("%s (%s): %s (%s)%s" % (label, _day(t), _money(p), _pct_text(ch), _sample_note(sample, t.timestamp())))
        later.append((label, ch))
        if ch is None:
            missing.append("%s unknown" % label)
    cur, cur_sample = price_now(coin, now)
    cur_ch = _pct(sale, cur)
    lines.append("Price now: %s (%s since the sale)%s" % (_money(cur), _pct_text(cur_ch),
                                                        _sample_note(cur_sample, now, current=True)))
    if cur_ch is None:
        missing.append("price now unknown")
    # L4: the lesson uses every displayed price after the sale, including the current price, and says when some
    # prices are missing. "Higher"/"lower" only when every known price moved that way; flat ones are called unchanged.
    known = [ch for _label, ch in later if ch is not None] + ([cur_ch] if cur_ch is not None else [])
    lines.append("")
    if sale is None:
        lines.append("The sale-date price is unknown, so the changes can't be worked out.")
    elif known:
        up = [c for c in known if c > 0.05]
        down = [c for c in known if c < -0.05]
        flat = len(known) - len(up) - len(down)
        if up and not down and not flat:
            lesson = ("Lesson: every later price shown above was higher than the sale-date price. Selling locked in "
                      "the price of that day, and holding would have been worth more at those later points.")
        elif down and not up and not flat:
            lesson = ("Lesson: every later price shown above was lower than the sale-date price. Selling avoided the "
                      "later drop at those points.")
        elif up and not down:
            lesson = ("Lesson: the later prices shown above were higher than or about the same as the sale-date price. "
                      "Holding would not have been worth less at those points.")
        elif down and not up:
            lesson = ("Lesson: the later prices shown above were lower than or about the same as the sale-date price. "
                      "Holding would not have been worth more at those points.")
        elif up and down:
            lesson = ("Lesson: the later prices shown above were sometimes higher and sometimes lower than the "
                      "sale-date price. Timing changes the result a lot.")
        else:
            lesson = "Lesson: the later prices shown above stayed about the same as the sale-date price."
        if missing:
            lesson += " Some prices are missing (%s), so this only covers the prices shown." % ", ".join(missing)
        lines.append(lesson)
    else:
        lines.append("Not enough later prices are known yet to draw a lesson.")
    lines.append("")
    lines.append("Prices are DefiLlama's daily history, a lesson about timing, not advice. Past moves don't predict "
                 "future ones.")
    lines.append("")
    lines.append(NFA)
    text = "\n".join(lines)
    if len(text.encode("utf-16-le")) // 2 > 4000:
        text = USAGE
    return text


def _work(B, msg, rest, private):
    try:
        text = answer(rest)
    except Exception as e:  # noqa: BLE001
        B.log("after_sale_error", error=type(e).__name__)
        text = UNKNOWN
    GB.send(B, msg, text, private, "command:/aftersale")


def _pasted_secret(rest):
    try:
        import dm_secret_guard
        if dm_secret_guard._strict_secret(str(rest)):
            return True
    except Exception as e:  # noqa: BLE001 - fall through to the shared secret check
        sys.stderr.write("after_sale strict secret check failed: %s\n" % type(e).__name__)
    try:
        return bool(GB.is_secret(str(rest)))
    except Exception:  # noqa: BLE001
        return len(str(rest).split()) >= 12


def run_secret_refusal(B, msg, private):
    GB.delete(B, msg, private, "after_sale_secret_paste")
    B.log("after_sale_secret_refused", private=private)
    GB.send(B, msg, "STOP. That looks like a seed phrase or private key. I deleted it if I could. "
            "Never share it with anyone, not even a bot. If you pasted it anywhere online, move your funds to a new wallet.",
            private, "after_sale_secret_warning")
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
            GB.send(B, msg, "One moment, please. Try again in a few seconds.", private, "after_sale_cooldown")
        return True
    if not JOBS.try_start(_work, (B, msg, rest, private), sync=SYNC):
        GB.send(B, msg, ICON + " After-the-Sale Check is busy right now. Please try again in a minute.", private,
                "after_sale_busy")
    return True
