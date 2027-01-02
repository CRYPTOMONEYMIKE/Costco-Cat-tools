#!/usr/bin/env python3
"""/stablesupply Stablecoin Supply Watch for the Costco Cat group (Dec 29 2026).

Shows how much of the big dollar stablecoins (USDT, USDC, USDe, USDS, DAI and others) is in circulation, and how
that changed over 1 day, 7 days and 30 days. Growing supply means more dollars moved into crypto; shrinking supply
means dollars left. Also shows each coin's price so a supply change is not confused with a depeg.
/stablesupply            top stablecoins by supply
/stablesupply USDC       one stablecoin by ticker
The /tools button shows the top list straight away.
Free public DefiLlama stablecoins API only, no Helius, read-only, stores no member data.
Downloads are bounded (size cap, one overall deadline, same-host redirects only, time left checked on redirects).
Missing, malformed or inconsistent data is shown as "unknown", never as a made-up number.
Moderation: this tool never exempts anything from moderation (mod_input_ok is always False).
Config: config.json -> "stablecoin_supply": {"mode": "off|admins|public", "user_cooldown_seconds": 10, "cache_seconds": 600}.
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
KEY = "stablesupply"
CFG_PATH = os.path.join(HERE, "config.json")
DEFAULTS = {"mode": "off", "user_cooldown_seconds": 10, "cache_seconds": 600}
LIMITS = {"user_cooldown_seconds": (0.0, 3600.0), "cache_seconds": (30.0, 86400.0)}
MOD_EXEMPT = False
RUN_ON_OPEN = True
COMMANDS = ("stablesupply",)
MENU_BUTTON = {"text": "\U0001F4B5 Stablecoin Supply Watch", "callback_data": "stablesupply:open"}
ICON = "\U0001F4B5"
NFA = "NFA \u00B7 DYOR \U0001F431\U0001F6E1\uFE0F"
HOST = "stablecoins.llama.fi"
URL = "https://stablecoins.llama.fi/stablecoins?includePrices=true"
MAX_BYTES = 4_000_000
MAX_SUPPLY = 1e13     # L6: $10 trillion; far above any real stablecoin supply
MAX_PRICE = 1e6
CHECK_DEADLINE = 20.0
CHUNK = 64 * 1024
TOP_N = 8
FAIL_TTL = 60.0
JOBS = GB.Jobs(max_running=2, max_waiting=6)
COOL = GB.Cooldown()
SYNC = False
FETCH_FN = None      # test hook: FETCH_FN(url) -> parsed JSON

USAGE = (ICON + " Stablecoin Supply Watch\n\nSend /stablesupply to see the biggest dollar stablecoins, or add a "
         "ticker, like:\n\n/stablesupply USDC")
UNKNOWN = ICON + " I couldn't check stablecoin supply right now, so this is unknown. Please try again in a few minutes.\n\n" + NFA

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
        section = top.get("stablecoin_supply") if isinstance(top, dict) else None
        if isinstance(section, dict):
            c.update(section)
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("stablecoin_supply config read failed: %s\n" % type(e).__name__)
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
            raise urllib.error.HTTPError(newurl, code, "redirect outside stablecoins.llama.fi refused", headers, fp)
        new = super().redirect_request(req, fp, code, msg, headers, newurl)
        left = _remaining()
        if left <= 0:
            raise TimeoutError("stablecoin check deadline")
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
    req = urllib.request.Request(url, headers={"User-Agent": "CostcoCat-stablecoin-supply/1.0", "Accept": "application/json"})
    deadline = time.monotonic() + max(0.0, min(CHECK_DEADLINE, _remaining()))
    left = deadline - time.monotonic()
    if left <= 0:
        raise TimeoutError("stablecoin check deadline")
    buf = bytearray()
    with _OPENER.open(req, timeout=min(10.0, left)) as r:  # noqa: S310 - fixed https host, redirects checked first
        if not _ok_url(r.geturl()):
            raise ValueError("redirected")
        while True:
            if time.monotonic() > deadline:
                raise TimeoutError("stablecoin download deadline")
            chunk = r.read1(CHUNK) if hasattr(r, "read1") else r.read(CHUNK)
            if not chunk:
                break
            buf += chunk
            if len(buf) > MAX_BYTES:
                raise ValueError("too big")
        if time.monotonic() > deadline:
            raise TimeoutError("stablecoin download deadline")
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


def validate(data):
    if not isinstance(data, dict) or not isinstance(data.get("peggedAssets"), list) or not data["peggedAssets"]:
        raise InvalidData("bad list")
    rows = []
    skipped = []   # L3: dollar stablecoins whose current supply is missing or invalid
    for a in data["peggedAssets"]:
        if not isinstance(a, dict):
            skipped.append("")
            continue
        peg = a.get("pegType")
        if isinstance(peg, str) and peg != "peggedUSD":
            continue
        sym = a.get("symbol")
        sym = sym.strip().upper() if isinstance(sym, str) and sym.strip() and len(sym) <= 20 else ""
        cur = _amount(a.get("circulating"))
        # L6: implausibly large values are invalid, not displayed.
        if not isinstance(peg, str) or not sym or cur is None or cur > MAX_SUPPLY:
            skipped.append(sym)
            continue
        price = _num(a.get("price"))
        rows.append({"symbol": sym, "name": a.get("name") if isinstance(a.get("name"), str) else sym,
                     "now": cur, "prev_day": _amount(a.get("circulatingPrevDay")),
                     "prev_week": _amount(a.get("circulatingPrevWeek")), "prev_month": _amount(a.get("circulatingPrevMonth")),
                     "price": price if price is not None and 0 < price <= MAX_PRICE else None})
    if not rows:
        raise InvalidData("no usable rows")
    return {"rows": rows, "skipped": skipped}


def _load():
    ttl = float(cfg().get("cache_seconds", 600))
    with _lock:
        hit = _cache.get("list")
        if hit and time.time() - hit[0] < ttl:
            return hit[1]
        failed = _fail.get("list")
        if failed and time.time() - failed < FAIL_TTL:
            raise FetchFailed("list")
    wait = _remaining()
    if wait <= 0 or not _fetch_lock.acquire(timeout=wait):
        raise TimeoutError("stablecoin check deadline")
    try:
        with _lock:
            hit = _cache.get("list")
            if hit and time.time() - hit[0] < ttl:
                return hit[1]
            # L4: a request that waited behind a failed download uses the failure cache too.
            failed = _fail.get("list")
            if failed and time.time() - failed < FAIL_TTL:
                raise FetchFailed("list")
        try:
            rows = validate(_fetch(URL))
        except Exception:
            with _lock:
                _fail["list"] = time.time()
            raise
        with _lock:
            _fail.pop("list", None)
            _cache["list"] = (time.time(), rows, ttl)
        return rows
    finally:
        _fetch_lock.release()


def clear_cache():
    with _lock:
        _cache.clear()
        _fail.clear()


def _money(v):
    if v >= 1e9:
        return "$%.2fB" % (v / 1e9)
    if v >= 1e6:
        return "$%.1fM" % (v / 1e6)
    if v >= 1e3:
        return "$%.1fK" % (v / 1e3)
    return "$%.0f" % v


def _change(now, prev):
    if prev is None or prev > MAX_SUPPLY:
        return "unknown"
    diff = now - prev
    if not math.isfinite(diff):
        return "unknown"
    if prev == 0:
        return "unknown" if diff == 0 else "new"
    pct = diff / prev * 100.0
    if not math.isfinite(pct):
        return "unknown"
    if abs(diff) < 0.5e6 and abs(pct) < 0.05:
        return "about the same"
    sign = "+" if diff > 0 else "-"
    pct_txt = "%.1f%%" % abs(pct) if abs(pct) >= 0.05 else "under 0.1%"
    if pct_txt == "under 0.1%":
        return "%s%s (%s)" % (sign, _money(abs(diff)), pct_txt)
    return "%s%s (%s%s)" % (sign, _money(abs(diff)), sign, pct_txt)


def _safe(s):
    return re.sub(r"[<>&\n\r]", "", str(s))[:40]


def _cache_note():
    mins = float(cfg().get("cache_seconds", 600)) / 60.0
    if mins >= 1:
        txt = "%d minute%s" % (round(mins), "" if round(mins) == 1 else "s")
    else:
        txt = "%d seconds" % round(mins * 60)
    return "This result can be up to %s old." % txt


def _line(r, with_name=False):
    if r["price"] is None:
        price = "price unknown"
    elif r["price"] < 0.001:
        price = "price under $0.001"
    else:
        price = "price $%.3f" % r["price"]
    label = _safe(r["symbol"])
    if with_name and _safe(r["name"]) and _safe(r["name"]).upper() != label:
        label += " (%s)" % _safe(r["name"])
    return ("%s: %s in circulation (%s)\n  1 day: %s · 7 days: %s · 30 days: %s"
            % (label, _money(r["now"]), price, _change(r["now"], r["prev_day"]),
               _change(r["now"], r["prev_week"]), _change(r["now"], r["prev_month"])))


_TICKER_RE = re.compile(r"^\$?[A-Za-z0-9.\-]{1,20}$")


def answer(rest):
    arg = str(rest or "").strip()
    if arg and not _TICKER_RE.match(arg):
        return ICON + " Send a stablecoin ticker, like /stablesupply USDC, or just /stablesupply.\n\n" + NFA
    _deadline.at = time.monotonic() + CHECK_DEADLINE
    try:
        loaded = _load()
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("stablecoin_supply failed: %s\n" % type(e).__name__)
        return UNKNOWN
    finally:
        _deadline.at = None
    rows, skipped = loaded["rows"], loaded["skipped"]
    lines = [ICON + " Stablecoin Supply Watch"]
    if arg:
        want = arg.lstrip("$").upper()
        match = [r for r in rows if r["symbol"] == want]
        if not match:
            if want in skipped:
                return (ICON + " The supply data for %s is missing or invalid right now, so this is unknown. " % _safe(want)
                        + "Please try again in a few minutes.\n\n" + NFA)
            return (ICON + " I couldn't find a dollar stablecoin called %s in the DefiLlama list.\n\n" % _safe(want)
                    + "Try /stablesupply to see the biggest ones.\n\n" + NFA)
        match.sort(key=lambda r: r["now"], reverse=True)
        lines.append("")
        lines.append(_line(match[0], with_name=True))
        # L5: say when other coins share this ticker.
        if len(match) > 1:
            others = [_safe(r["name"]) for r in match[1:4]]
            more = "" if len(match) - 1 <= 3 else " and %d more" % (len(match) - 1 - 3)
            lines.append("%d other coin%s also use%s the ticker %s: %s%s. Showing the largest."
                         % (len(match) - 1, "" if len(match) == 2 else "s", "s" if len(match) == 2 else "",
                            _safe(want), ", ".join(others), more))
        if want in skipped:
            lines.append("Another coin with this ticker has missing or invalid supply data, so it is not shown.")
    else:
        top = sorted(rows, key=lambda r: r["now"], reverse=True)[:TOP_N]
        total = sum(r["now"] for r in rows)
        known = [r for r in rows if r["prev_week"] is not None]
        if not math.isfinite(total):
            return UNKNOWN
        lines.append("%s dollar stablecoins: %s in circulation" % ("Some" if skipped else "All", _money(total)))
        if skipped:
            lines.append("Partial result: %d coin%s had missing or invalid supply data and %s not counted."
                         % (len(skipped), "" if len(skipped) == 1 else "s", "is" if len(skipped) == 1 else "are"))
        if known:
            note = "" if len(known) == len(rows) else " (coins with 7-day data only)"
            lines.append("7-day change: %s%s" % (_change(sum(r["now"] for r in known), sum(r["prev_week"] for r in known)), note))
        else:
            lines.append("7-day change: unknown")
        lines.append("")
        for r in top:
            lines.append(_line(r))
        lines.append("")
        lines.append("Add a ticker to check one coin, like /stablesupply USDC.")
    lines.append("")
    lines.append("Supply going up means there are more of these stablecoins. Supply going down means there are fewer. "
                 "This alone does not show where the money came from or went. This is not a price prediction.")
    lines.append(_cache_note())
    lines.append("Source: DefiLlama")
    lines.append("")
    lines.append(NFA)
    return "\n".join(lines)


def _work(B, msg, rest, private):
    try:
        text = answer(rest)
    except Exception as e:  # noqa: BLE001
        B.log("stablecoin_supply_error", error=type(e).__name__)
        text = UNKNOWN
    GB.send(B, msg, text, private, "command:/stablesupply")


def _pasted_secret(rest):
    s = str(rest or "").strip()
    if not s:
        return False
    try:
        import dm_secret_guard
        if dm_secret_guard._strict_secret(s):
            return True
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("stablecoin_supply strict secret check failed: %s\n" % type(e).__name__)
    try:
        return bool(GB.is_secret(s))
    except Exception:  # noqa: BLE001
        return len(s.split()) >= 12


def run_secret_refusal(B, msg, private):
    GB.delete(B, msg, private, "stablecoin_supply_secret_paste")
    B.log("stablecoin_supply_secret_refused", private=private)
    GB.send(B, msg, "STOP. That looks like a seed phrase or private key. I deleted it if I could. "
            "Never share it with anyone, not even a bot. If you pasted it anywhere online, move your funds to a new wallet.",
            private, "stablecoin_supply_secret_warning")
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
            GB.send(B, msg, "One moment, please. Try again in a few seconds.", private, "stablecoin_supply_cooldown")
        return True
    if not JOBS.try_start(_work, (B, msg, rest, private), sync=SYNC):
        GB.send(B, msg, ICON + " Stablecoin Supply Watch is busy right now. Please try again in a minute.", private,
                "stablecoin_supply_busy")
    return True
