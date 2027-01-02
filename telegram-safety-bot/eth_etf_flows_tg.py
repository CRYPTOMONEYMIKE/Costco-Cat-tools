#!/usr/bin/env python3
"""/etheflows Ethereum ETF Flow Watch for the Costco Cat group (Dec 30 2026).

Shows daily net flows into US spot Ether ETFs, in millions of US dollars, for the latest trading day
and the days before it, plus the total over those days.
/etheflows
The /tools button shows the result straight away.
Free public Farside Investors Ethereum ETF flow page only, no Helius, read-only, stores no member data.
Downloads are bounded (size cap, one overall deadline, same-host redirects only, time left checked on redirects).
Missing, malformed or implausible data is shown as "unknown", never as a made-up number.
Moderation: this tool never exempts anything from moderation (mod_input_ok is always False).
Config: config.json -> "eth_etf_flows": {"mode": "off|admins|public", "user_cooldown_seconds": 10, "cache_seconds": 1800}.
"""
import datetime
import html as html_lib
import json
import math
import re
import os
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

import guided_base as GB

HERE = os.path.dirname(os.path.abspath(__file__))
KEY = "etheflows"
CFG_PATH = os.path.join(HERE, "config.json")
DEFAULTS = {"mode": "off", "user_cooldown_seconds": 10, "cache_seconds": 1800}
LIMITS = {"user_cooldown_seconds": (0.0, 3600.0), "cache_seconds": (300.0, 86400.0)}
MOD_EXEMPT = False
RUN_ON_OPEN = True
COMMANDS = ("etheflows",)
MENU_BUTTON = {"text": "\U0001F537 Ethereum ETF Flows", "callback_data": "etheflows:open"}
ICON = "\U0001F537"
NFA = "NFA \u00B7 DYOR \U0001F431\U0001F6E1\uFE0F"
HOST = "farside.co.uk"
URL = "https://farside.co.uk/eth/"
MAX_BYTES = 2_000_000
CHECK_DEADLINE = 20.0
CHUNK = 64 * 1024
JOBS = GB.Jobs(max_running=2, max_waiting=6)
COOL = GB.Cooldown()
SYNC = False
FETCH_FN = None      # test hook: FETCH_FN(url) -> HTML text

USAGE = ICON + " Ethereum ETF Flows\n\nSend /etheflows to see daily net flows into US spot Ether ETFs."
UNKNOWN = ICON + " I couldn't check Ethereum ETF flows right now, so this is unknown. Please try again in a few minutes.\n\n" + NFA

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
        section = top.get("eth_etf_flows") if isinstance(top, dict) else None
        if isinstance(section, dict):
            c.update(section)
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("eth_etf_flows config read failed: %s\n" % type(e).__name__)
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
            raise urllib.error.HTTPError(newurl, code, "redirect outside farside.co.uk refused", headers, fp)
        new = super().redirect_request(req, fp, code, msg, headers, newurl)
        left = _remaining()
        if left <= 0:
            raise DeadlineHit("ethereum ETF flows check deadline")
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
    req = urllib.request.Request(url, headers={"User-Agent": "CostcoCat-eth-etf-flows/1.0", "Accept": "text/html"})
    deadline = time.monotonic() + max(0.0, min(CHECK_DEADLINE, _remaining()))
    left = deadline - time.monotonic()
    if left <= 0:
        raise DeadlineHit("ethereum ETF flows check deadline")
    buf = bytearray()
    with _OPENER.open(req, timeout=min(10.0, left)) as r:  # noqa: S310 - fixed https host, redirects checked first
        if not _ok_url(r.geturl()):
            raise ValueError("redirected")
        while True:
            if time.monotonic() > deadline:
                raise DeadlineHit("ethereum ETF flows download deadline")
            chunk = r.read1(CHUNK) if hasattr(r, "read1") else r.read(CHUNK)
            if not chunk:
                break
            buf += chunk
            if len(buf) > MAX_BYTES:
                raise ValueError("too big")
        if time.monotonic() > deadline:
            raise DeadlineHit("ethereum ETF flows download deadline")
    return bytes(buf).decode("utf-8", errors="replace")




DAYS_SHOWN = 5
MAX_ABS_FLOW = 20000.0  # US$ millions in one day; far above any real daily ETF flow
DATE_RE = re.compile(r"(\d{1,2}) ([A-Z][a-z]{2}) (\d{4})")
MONTHS = {m: i for i, m in enumerate(("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"), 1)}
PART_FAIL_TTL = 60.0


def _cell_text(c):
    return html_lib.unescape(re.sub(r"<[^>]+>", "", c)).replace("\xa0", " ").strip()


def _flow(text):
    """US$ millions from a cell. '(12.1)' is -12.1. '-' or '' is None (not reported). Raises on garbage."""
    t = text.replace(",", "").strip()
    if t in ("", "-", "\u2013"):
        return None
    neg = t.startswith("(") and t.endswith(")")
    if neg:
        t = t[1:-1].strip()
    if not re.fullmatch(r"-?\d+(\.\d+)?", t):
        raise InvalidData("bad flow cell")
    v = float(t)
    if neg:
        v = -abs(v)
    if not math.isfinite(v) or abs(v) > MAX_ABS_FLOW:
        raise InvalidData("flow out of range")
    return v


def _date(text):
    m = DATE_RE.fullmatch(text.strip())
    if not m or m.group(2) not in MONTHS:
        return None
    try:
        return datetime.date(int(m.group(3)), MONTHS[m.group(2)], int(m.group(1)))
    except ValueError:
        return None


TICKER_RE = re.compile(r"[A-Z]{2,6}")


def _raw_cells(row_html):
    return re.findall(r"<t[dh]([^>]*)>(.*?)</t[dh]>", row_html, re.S)


def parse_flows(page):
    """Return newest-last list of dicts {date, total, partial, funds:{ticker: value}}.

    M1: columns are mapped by header name, and every dated row must have exactly the header's cell count.
    L3: a malformed dated row older than the last DAYS_SHOWN dated rows is skipped; a bad row among those is an error.
    Note 1: an all-blank newest dated row (no fund reported yet) is skipped. Note 2: an old sum mismatch is skipped too.
    """
    if not isinstance(page, str) or "<table" not in page:
        raise InvalidData("no table")
    best = None
    for table in re.findall(r"<table.*?</table>", page, re.S):
        rows = re.findall(r"<tr.*?</tr>", table, re.S)
        raw = [_raw_cells(r) for r in rows]
        cells = [[_cell_text(c) for _attrs, c in r] for r in raw]
        dated = [c for c in cells if c and _date(c[0])]
        if len(dated) >= 1 and (best is None or len(dated) > best[0]):
            best = (len(dated), cells, raw)
    if best is None:
        raise InvalidData("no flow table")
    cells, raw = best[1], best[2]

    ticker_row = None
    for i, c in enumerate(cells[:4]):
        if "ETHA" in c:
            ticker_row = i
            break
    if ticker_row is None:
        raise InvalidData("no ticker header")
    tickers = cells[ticker_row]
    width = len(tickers)
    if width < 3 or tickers[0] != "":
        raise InvalidData("bad ticker header")
    # Map the Total column by its header name, which sits in a header row above the tickers.
    total_cols = set()
    for c in cells[:ticker_row + 1]:
        total_cols.update(j for j, t in enumerate(c) if t == "Total")
    if total_cols != {width - 1} or tickers[width - 1] != "":
        raise InvalidData("no total column")
    total_idx = width - 1
    fund_cols = {}
    for j in range(1, total_idx):
        name = tickers[j]
        if not TICKER_RE.fullmatch(name) or name in fund_cols:
            raise InvalidData("bad ticker name")  # L5: whitelist ticker names shown in the reply
        fund_cols[name] = j
    for r in raw[:ticker_row + 1]:
        for attrs, _c in r:
            if "colspan" in attrs.lower() or "rowspan" in attrs.lower():
                raise InvalidData("spanned header cell")

    dated_idx = [i for i, c in enumerate(cells) if c and _date(c[0])]
    out = []
    results = []
    for i in dated_idx:
        c = cells[i]
        d = _date(c[0])
        spanned = any("colspan" in attrs.lower() for attrs, _c in raw[i])
        problem = None
        row = None
        if spanned or len(c) != width:
            problem = "cell count"
        else:
            try:
                funds = {}
                missing = False
                numeric = 0
                for name, j in fund_cols.items():
                    v = _flow(c[j])
                    if v is None:
                        missing = True
                    else:
                        numeric += 1
                    funds[name] = v
                total = _flow(c[total_idx])
                if total is not None:
                    numeric += 1
                # HIGH 1: on the live Farside page an unreported day shows "-" in every fund column but "0.0" in Total.
                unreported = all(v is None for v in funds.values()) and (total is None or total == 0.0)
                if numeric == 0 or unreported:
                    problem = "no trading"
                elif not missing and total is not None:
                    if abs(sum(funds.values()) - total) > 0.2 + 0.001 * abs(total):
                        problem = "fund sum does not match total"
                elif missing and all(v is None for v in funds.values()) and total is not None and total != 0.0:
                    # E2 (Kepler #2, Dec 30 2026): a nonzero Total with no fund figure behind it is not trusted
                    problem = "total with no fund data"
                row = {"date": d, "total": total, "partial": missing or total is None, "funds": funds}
            except InvalidData as e:
                problem = str(e)
        results.append((i, problem, row))
    # note 1: newest row added before any fund reported; drop it before choosing the shown days
    if results and results[-1][1] == "no trading":
        # E1 (Kepler #2, Dec 30 2026): only drop it if it really is a newer row: dated after the row before it
        # and not in the future. Otherwise the page is not trusted.
        dropped = results[-1][2]
        prev = results[-2][2] if len(results) > 1 else None
        if not isinstance(dropped, dict) or not isinstance(prev, dict):
            raise InvalidData("unreported newest row out of order")
        if dropped["date"] <= prev["date"]:
            raise InvalidData("unreported newest row out of order")
        if dropped["date"] > datetime.datetime.now(datetime.timezone.utc).date() + datetime.timedelta(days=1):
            raise InvalidData("future date")
        results = results[:-1]
    # MEDIUM 1: the strict window is the last DAYS_SHOWN dated rows that are actually considered
    recent = set(i for i, _p, _r in results[-DAYS_SHOWN:])
    for i, problem, row in results:
        if problem is not None:
            if i not in recent:
                continue  # L3 + note 2: old malformed, no-trading or sum-mismatch row nobody sees
            raise InvalidData(problem)
        out.append(row)
    if not out:
        raise InvalidData("no dated rows")
    dates = [r["date"] for r in out]
    if dates != sorted(dates) or len(set(dates)) != len(dates):
        raise InvalidData("dates not in order")
    today = datetime.datetime.now(datetime.timezone.utc).date()
    if out[-1]["date"] > today + datetime.timedelta(days=1):
        raise InvalidData("future date")
    if (today - out[-1]["date"]).days > 7:
        raise InvalidData("stale")
    return out


def _load():
    ttl = float(cfg().get("cache_seconds", 1800))

    def cached():
        hit = _cache.get("ethe")
        if hit and time.time() - hit[0] < min(hit[2], ttl):
            return hit[1]
        return None

    with _lock:
        hit = cached()
        if hit is not None:
            return hit
        failed = _fail.get("ethe")
        if failed and time.time() - failed < PART_FAIL_TTL:
            raise FetchFailed("ethe")
    wait = _remaining()
    if wait <= 0 or not _fetch_lock.acquire(timeout=wait):
        raise DeadlineHit("ethereum ETF flows check deadline")
    try:
        with _lock:
            hit = cached()
            if hit is not None:
                return hit
            failed = _fail.get("ethe")
            if failed and time.time() - failed < PART_FAIL_TTL:
                raise FetchFailed("ethe")
        try:
            rows = parse_flows(_fetch(URL))
        except Exception as e:
            if not isinstance(e, DeadlineHit):  # L2: source read timeouts are still fail-marked
                with _lock:
                    _fail["ethe"] = time.time()
            raise
        with _lock:
            _fail.pop("ethe", None)
            _cache["ethe"] = (time.time(), rows, ttl)
        return rows
    finally:
        _fetch_lock.release()


def clear_cache():
    with _lock:
        _cache.clear()
        _fail.clear()


def _money(v):
    if v is None:
        return "unknown"
    sign = "-" if v < 0 else "+" if v > 0 else ""
    a = abs(v)
    if a >= 1000:
        return "%s$%sM" % (sign, format(a, ",.1f"))
    return "%s$%.1fM" % (sign, a)


def _day(d):
    return d.strftime("%d %b %Y").lstrip("0")


def _cache_note():
    secs = float(cfg().get("cache_seconds", 1800))
    if secs >= 60 and secs % 60 == 0:
        m = int(secs // 60)
        return "This result can be up to %d minute%s old." % (m, "" if m == 1 else "s")
    return "This result can be up to %d seconds old." % round(secs)


def answer(rest):
    if str(rest or "").strip():
        return ICON + " Send just /etheflows, with nothing after it.\n\n" + NFA
    _deadline.at = time.monotonic() + CHECK_DEADLINE
    try:
        rows = _load()
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("eth_etf_flows failed: %s\n" % type(e).__name__)
        return UNKNOWN
    finally:
        _deadline.at = None
    shown = rows[-DAYS_SHOWN:]
    latest = shown[-1]
    lines = [ICON + " Ethereum ETF Flows", "",
             "Latest trading day (%s): %s net%s" % (_day(latest["date"]), _money(latest["total"]),
                                                    " (partial, some funds not reported yet)" if latest["partial"] else "")]
    funds = [(k, v) for k, v in latest["funds"].items() if v]
    if funds:
        funds.sort(key=lambda kv: -abs(kv[1]))
        lines.append("Biggest moves that day: " + ", ".join("%s %s" % (k, _money(v)) for k, v in funds[:3]))
    lines.append("")
    lines.append("Last %d trading days:" % len(shown))
    for r in reversed(shown):
        lines.append("%s: %s%s" % (_day(r["date"]), _money(r["total"]), " (partial)" if r["partial"] else ""))
    known = [r["total"] for r in shown if r["total"] is not None]
    if len(known) == len(shown):
        partial_note = " (includes partial days)" if any(r["partial"] for r in shown) else ""
        lines.append("Total over these %d days: %s%s" % (len(shown), _money(sum(known)), partial_note))
    else:
        lines.append("Total over these %d days: unknown" % len(shown))
    lines.append("")
    lines.append("Net flow is money going into the ETFs minus money coming out, in millions of US dollars. "
                 "A plus means more money went in than came out. A minus means more came out. "
                 "Flows do not say where the Ether price will go.")
    lines.append("This is not advice.")
    lines.append(_cache_note())
    lines.append("Source: Farside Investors")
    lines.append("")
    lines.append(NFA)
    return "\n".join(lines)


def _work(B, msg, rest, private):
    try:
        text = answer(rest)
    except Exception as e:  # noqa: BLE001
        B.log("eth_etf_flows_error", error=type(e).__name__)
        text = UNKNOWN
    GB.send(B, msg, text, private, "command:/etheflows")


def _pasted_secret(rest):
    s = str(rest or "").strip()
    if not s:
        return False
    try:
        import dm_secret_guard
        if dm_secret_guard._strict_secret(s):
            return True
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("eth_etf_flows strict secret check failed: %s\n" % type(e).__name__)
    try:
        return bool(GB.is_secret(s))
    except Exception:  # noqa: BLE001
        return len(s.split()) >= 12


def run_secret_refusal(B, msg, private):
    GB.delete(B, msg, private, "eth_etf_flows_secret_paste")
    B.log("eth_etf_flows_secret_refused", private=private)
    GB.send(B, msg, "STOP. That looks like a seed phrase or private key. I deleted it if I could. "
            "Never share it with anyone, not even a bot. If you pasted it anywhere online, move your funds to a new wallet.",
            private, "eth_etf_flows_secret_warning")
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
            GB.send(B, msg, "One moment, please. Try again in a few seconds.", private, "eth_etf_flows_cooldown")
        return True
    if not JOBS.try_start(_work, (B, msg, rest, private), sync=SYNC):
        GB.send(B, msg, ICON + " Ethereum ETF Flows is busy right now. Please try again in a minute.", private,
                "eth_etf_flows_busy")
    return True
