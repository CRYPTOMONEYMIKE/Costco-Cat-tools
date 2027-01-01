#!/usr/bin/env python3
"""/delistboard (alias /delistings) Exchange Delisting Board for the Costco Cat group (Dec 29 2026). Free for everyone.

Lists recent official delisting notices from Binance, OKX and Bybit, with a link to each notice.
/delistboard shows the latest notices; /delistboard <coin> filters by coin. Spot delistings are labelled separately
from futures, margin, collateral and other removals. Each exchange is fetched on its own, so one failure does not
hide the others; a failed exchange is shown as "couldn't check", never as "no delistings".
Read-only, no keys, stores no member data.
Config: config.json -> "delist_board": {"mode": "off|admins|public", "user_cooldown_seconds": 15}.
"""
import json
import os
import re
import sys
import threading
import time
import urllib.request
from datetime import datetime
from zoneinfo import ZoneInfo

import guided_base as GB

HERE = os.path.dirname(os.path.abspath(__file__))
KEY = "delistboard"
CFG_PATH = os.path.join(HERE, "config.json")
DEFAULTS = {"mode": "off", "user_cooldown_seconds": 15, "cache_seconds": 900}
MOD_EXEMPT = False
RUN_ON_OPEN = True
COMMANDS = ("delistboard", "delistings")
MENU_BUTTON = {"text": "\U0001F4CB Exchange Delisting Board", "callback_data": "delistboard:open"}
ICON = "\U0001F4CB"
NFA = "NFA \u00B7 DYOR \U0001F431\U0001F6E1\uFE0F"
PT = ZoneInfo("America/Vancouver")
MAX_BYTES = 3_000_000
MAX_ROWS = 6
FEEDS = {
    "Binance": "https://www.binance.com/bapi/composite/v1/public/cms/article/list/query?type=1&catalogId=161&pageNo=1&pageSize=20",
    "OKX": "https://www.okx.com/api/v5/support/announcements?annType=announcements-delistings",
    "Bybit": "https://api.bybit.com/v5/announcements/index?locale=en-US&type=delistings&limit=20",
}
HOSTS = {"Binance": "www.binance.com", "OKX": "www.okx.com", "Bybit": "api.bybit.com"}
FETCH_FN = None   # test hook: (exchange) -> parsed json
SYNC = False
JOBS = GB.Jobs(max_running=2, max_waiting=6)
COOL = GB.Cooldown()
LOG_CMD_RE = GB.cmd_re(COMMANDS)
_cache = {}
_lock = threading.Lock()
_fail = {}            # M4: exchange -> time of last failure (negative cache)
_flight = {}          # M4: exchange -> lock, one fetch at a time per exchange
FAIL_TTL = 120
TOTAL_DEADLINE = 12   # P5-L2
QUERY_RE = re.compile(r"^[A-Za-z0-9]{1,15}$")


def cfg():
    c = dict(DEFAULTS)
    try:
        with open(CFG_PATH, encoding="utf-8") as f:
            c.update(json.load(f).get("delist_board") or {})
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("delist_board config read failed: %s\n" % type(e).__name__)
    return c


def mode():
    return str(cfg().get("mode", "off")).lower()


def is_on():
    return mode() == "public"


def handles(cmd):
    return cmd in COMMANDS and mode() in ("admins", "public")


def prompt_text():
    return ICON + " Exchange Delisting Board\n\nSend a coin ticker to filter, or send \"latest\"."


def redact_for_log(text):
    return None


def _clean(s, n=160):
    s = re.sub(r"\s+", " ", str(s or "")).strip()
    s = "".join(ch for ch in s if ch.isprintable() and ch not in "<>")
    s = s.replace("@", "@\u200b")
    return s[:n]


def _u16(t):
    return len(t.encode("utf-16-le")) // 2


KEEP_RE = re.compile(r"delist|remov|discontinu", re.I)   # M1: migrations / repurchase plans are not delistings


def is_delisting(title):
    return bool(KEEP_RE.search(title or ""))


def _pair_removal(t):
    """H2: only some trading pairs are removed; the coins themselves can stay listed."""
    if "trading pair" not in t:
        return False
    if re.search(r"removal of\b.*\btrading pairs?", t):
        return True
    if re.search(r"\b(?:several|selected|multiple|some)\b.*\btrading pairs?", t):
        return True
    if re.search(r"\b\d+\s+trading\s+pair", t):
        return True
    return False


def kind_of(title):
    t = title.lower()
    base = None
    if _pair_removal(t):
        base = "pair removal (coins can stay listed)"
    elif "collateral" in t or "lending" in t or "loan" in t:
        base = "collateral / lending"
    elif "future" in t or "perpetual" in t or "contract" in t or "swap" in t:
        base = "futures"
    elif "margin" in t:
        base = "margin"
    elif "spot" in t or "will delist" in t or "delist" in t:
        base = "spot"
    elif "alpha" in t or "remove" in t:
        base = "other removal"
    else:
        base = "other"
    if re.search(r"\bpostpon", t):   # M2
        return "update: postponed, was " + base
    if re.search(r"\bcancel", t):
        return "update: cancelled, was " + base
    return base


def _ms(v):
    try:
        v = int(v)
    except Exception:  # noqa: BLE001
        return None
    if v > 10**12:
        v //= 1000
    return v if 1_500_000_000 < v < 4_000_000_000 else None


def _fetch(exchange):
    if FETCH_FN is not None:
        return FETCH_FN(exchange)
    req = urllib.request.Request(FEEDS[exchange], headers={"User-Agent": "Mozilla/5.0 CostcoCat-delist-board/1.0",
                                                           "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=9) as r:   # M4  # noqa: S310 - fixed https hosts
        if r.geturl().split("/")[2] != HOSTS[exchange]:
            raise ValueError("redirected")
        raw = r.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("too big")
    return json.loads(raw)


MAX_URL = 300   # P5-L3


def _safe_url(u, hosts):
    u = "".join(ch for ch in str(u or "") if ch.isprintable() and not ch.isspace())   # L2
    try:
        host = u.split("/")[2]
    except IndexError:
        return None
    if len(u) > MAX_URL:   # P5-L3: an over-long link is left out so the reply stays within Telegram's limit
        return None
    return u if u.startswith("https://") and host in hosts else None


def parse(exchange, d):
    out = []
    if exchange == "Binance":
        cats = (d or {}).get("data", {}).get("catalogs") or []
        for c in cats:
            for a in c.get("articles") or []:
                full = _clean(a.get("title"), 2000)   # M3: match coins on the untrimmed title
                code = str(a.get("code") or "")
                url = "https://www.binance.com/en/support/announcement/%s" % code if re.fullmatch(r"[0-9a-f]{16,64}", code) else None
                out.append({"ex": exchange, "title": full[:160], "full": full, "ts": _ms(a.get("releaseDate")), "url": url})
    elif exchange == "OKX":
        for block in (d or {}).get("data") or []:
            for a in block.get("details") or []:
                full = _clean(a.get("title"), 2000)
                out.append({"ex": exchange, "title": full[:160], "full": full, "ts": _ms(a.get("pTime")),
                            "url": _safe_url(a.get("url"), {"www.okx.com", "okx.com"})})
    elif exchange == "Bybit":
        for a in ((d or {}).get("result") or {}).get("list") or []:
            full = _clean(a.get("title"), 2000)
            out.append({"ex": exchange, "title": full[:160], "full": full,
                        "ts": _ms(a.get("publishTime") or a.get("dateTimestamp")),
                        "url": _safe_url(a.get("url"), {"announcements.bybit.com"})})
    raw_count = len([o for o in out if o["title"]])
    out = [o for o in out if o["title"] and is_delisting(o["full"])]   # M1
    for o in out:
        o["kind"] = kind_of(o["full"])
    if raw_count and not out:
        return [{"ex": exchange, "title": "", "full": "", "ts": None, "url": None, "kind": "", "none": True}]
    return out


def _cached(exchange, ttl):
    c = _cache.get(exchange)
    if c and time.time() - c["at"] < ttl:
        return c["rows"], c["at"]
    f = _fail.get(exchange)
    if f and time.time() - f < FAIL_TTL:
        raise RuntimeError("recent failure cached")
    return None


def exchange_rows(exchange):
    ttl = float(cfg().get("cache_seconds", 900))
    with _lock:
        hit = _cached(exchange, ttl)
        fl = _flight.setdefault(exchange, threading.Lock())
    if hit:
        return hit
    with fl:   # M4: single flight
        with _lock:
            hit = _cached(exchange, ttl)
        if hit:
            return hit
        try:
            rows = parse(exchange, _fetch(exchange))
            if not rows:
                raise ValueError("no notices")
        except Exception:
            with _lock:
                _fail[exchange] = time.time()
            raise
        with _lock:
            _fail.pop(exchange, None)
            _cache[exchange] = {"at": time.time(), "rows": rows}
        return rows, time.time()


def _day(ts):
    return datetime.fromtimestamp(ts, PT).strftime("%b %-d") if ts else "date unknown"


def _coin_match(title, coin):
    c = re.escape(coin.upper())
    return re.search(r"(?<![A-Za-z0-9])%s(?:USDT|USDC|USD|XP)?(?![A-Za-z0-9])" % c, title.upper()) is not None


def report(query, results, per_exchange=MAX_ROWS):
    """results: {exchange: (rows, fetched) or None if failed}"""
    coin = (query or "").strip()
    if coin.lower() in ("latest", "all", "recent"):
        coin = ""
    lines = [ICON + " Exchange Delisting Board" + (" : %s" % coin.upper() if coin else ""), ""]
    any_ok = False
    for ex in ("Binance", "OKX", "Bybit"):
        res = results.get(ex)
        lines.append("%s" % ex)
        if res is None:
            lines.append("  \u2753 couldn't check %s right now" % ex)
            lines.append("")
            continue
        any_ok = True
        rows = [r for r in res[0] if not r.get("none")]
        rows = sorted(rows, key=lambda r: r["ts"] or 0, reverse=True)
        if coin:
            rows = [r for r in rows if _coin_match(r.get("full") or r["title"], coin)]
        if not rows:
            if coin:   # M3: headlines only
                lines.append("  No %s headline mentions %s. Some notices list coins only inside the notice. "
                             "Not a safety all-clear." % (ex, coin.upper()))
            else:
                lines.append("  No recent %s delisting notice in the latest list." % ex)
        shown = rows[:per_exchange]
        for r in shown:
            lines.append("  \u2022 %s \u00B7 %s \u00B7 %s" % (_day(r["ts"]), r["kind"], r["title"]))
            if r["url"]:
                lines.append("    %s" % r["url"])
        if len(rows) > len(shown):
            lines.append("  ...and %d more %s notices." % (len(rows) - len(shown), ex))
        lines.append("")
    if not any_ok:
        return (ICON + " I couldn't read the delisting notices right now, so this is unknown, not \"no delistings\". "
                "Please try again in a few minutes.\n\n" + NFA)
    lines.append("Spot = the coin itself is being removed from spot trading. Pair removal = only some trading pairs "
                 "are removed, and the coins can stay listed. Futures, margin and collateral notices only affect those "
                 "products. Check the linked notice for dates.")
    fetched = [res[1] for res in results.values() if res]
    if fetched:
        lines.append("Checked %s PT. Notices can change, so open the link before acting." %
                     datetime.fromtimestamp(max(fetched), PT).strftime("%b %-d, %-I:%M %p"))
    if not coin:
        lines.append("Filter by coin: /delistboard INIT")
    lines.append("")
    lines.append(NFA)
    text = "\n".join(lines)
    n = per_exchange
    while _u16(text) > 4000 and n > 1:   # L1: shrink every exchange evenly, never drop one
        n -= 1
        text = report(query, results, n)
    if _u16(text) > 4000:   # P5-L3: final guard, drop whole lines from the bottom but always keep the NFA line
        keep = text.split("\n")
        while len(keep) > 2 and _u16("\n".join(keep[:-2] + ["..."] + keep[-1:])) > 4000:
            del keep[-3]
        text = "\n".join(keep[:-2] + ["..."] + keep[-1:])
        while _u16(text) > 4000:
            text = text[:len(text) // 2]
    return text


def _work(B, msg, query, private):
    results = {}

    def one(ex):
        try:
            results[ex] = exchange_rows(ex)
        except Exception as e:  # noqa: BLE001
            B.log("delist_board_error", exchange=ex, error=type(e).__name__)
            results[ex] = None
    ths = [threading.Thread(target=one, args=(ex,), daemon=True) for ex in FEEDS]   # M4: parallel
    for t in ths:
        t.start()
    deadline = time.monotonic() + TOTAL_DEADLINE   # P5-L2: one shared deadline, not 25 s per exchange
    for t in ths:
        t.join(max(0.0, deadline - time.monotonic()))
    for ex in FEEDS:
        results.setdefault(ex, None)
    GB.send(B, msg, report(query, results), private, "command:/delistboard")


def run(B, msg, rest, private):
    m = mode()
    if m not in ("admins", "public") or (m == "admins" and not B.is_privileged(msg)):
        return False
    q = (rest or "").strip()
    if q and not QUERY_RE.match(q):
        GB.send(B, msg, ICON + " Send just a coin ticker, like /delistboard INIT.", private, "command:/delistboard")
        return True
    uid = (msg.get("from") or {}).get("id")
    if COOL.hit("u:%s" % uid, float(cfg().get("user_cooldown_seconds", 15))) and not B.is_privileged(msg):
        GB.send(B, msg, "\u23F3 One moment, please. Try again in a few seconds.", private, "delist_board_cooldown")
        return True
    if not JOBS.try_start(_work, (B, msg, q, private), sync=SYNC):
        GB.send(B, msg, ICON + " Delisting Board is busy right now. Please try again in a minute.",
                private, "delist_board_busy")
    return True
