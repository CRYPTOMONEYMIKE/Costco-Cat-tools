#!/usr/bin/env python3
"""/hackradar (alias /hacks) Recent Crypto Hacks Radar for the Costco Cat group (Dec 29 2026). Free for everyone.

Shows the latest hacks of exchanges, bridges and DeFi protocols from the free DefiLlama hacks list: who, when, how much,
and whether funds were returned. /hackradar with no words (or the /tools button) shows the last 7 days.
/hackradar <protocol, exchange or chain> looks that name up. Read-only, no Helius, stores no member data.
Missing or failed data is shown as unknown, never as safe. The feed can lag behind the news, so every reply shows
when the list was fetched.
Config: config.json -> "hack_radar": {"mode": "off|admins|public", "user_cooldown_seconds": 10}.
"""
import json
import os
import re
import sys
import math
import threading
from datetime import datetime
from zoneinfo import ZoneInfo
import time
import urllib.request

import guided_base as GB

HERE = os.path.dirname(os.path.abspath(__file__))
KEY = "hackradar"
CFG_PATH = os.path.join(HERE, "config.json")
DEFAULTS = {"mode": "off", "user_cooldown_seconds": 10, "cache_seconds": 1800}
MOD_EXEMPT = False
RUN_ON_OPEN = True          # the /tools button shows the last 7 days straight away
COMMANDS = ("hackradar", "hacks")
MENU_BUTTON = {"text": "\U0001F6A8 Recent Crypto Hacks Radar", "callback_data": "hackradar:open"}
ICON = "\U0001F6A8"
NFA = "NFA \u00B7 DYOR \U0001F431\U0001F6E1\uFE0F"
FEED_URL = "https://api.llama.fi/hacks"
MAX_BYTES = 8_000_000
DAYS = 7
MAX_ROWS = 10
JOBS = GB.Jobs(max_running=2, max_waiting=6)
COOL = GB.Cooldown()
LOG_CMD_RE = GB.cmd_re(COMMANDS)
FETCH_FN = None      # test hook
SYNC = False
_cache = {"at": 0.0, "rows": None, "skipped": 0}
_lock = threading.Lock()
QUERY_RE = re.compile(r"^[A-Za-z0-9 ._\-]{1,40}$")


def cfg():
    c = dict(DEFAULTS)
    try:
        with open(CFG_PATH, encoding="utf-8") as f:
            c.update(json.load(f).get("hack_radar") or {})
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("hack_radar config read failed: %s\n" % type(e).__name__)
    return c


def mode():
    return str(cfg().get("mode", "off")).lower()


def is_on():
    return mode() == "public"


def handles(cmd):
    return cmd in COMMANDS and mode() in ("admins", "public")


def prompt_text():
    return ICON + " Recent Crypto Hacks Radar\n\nSend a protocol, exchange or chain name to look it up, or send \"week\" for the last 7 days."


def redact_for_log(text):
    return None


def _fetch():
    if FETCH_FN is not None:
        return FETCH_FN()
    req = urllib.request.Request(FEED_URL, headers={"User-Agent": "CostcoCat-hack-radar/1.0", "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:  # noqa: S310 - fixed https host
        if r.geturl().split("/")[2] != "api.llama.fi":
            raise ValueError("redirected")
        raw = r.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("feed too big")
    return json.loads(raw)


def _clean(s, n=60):
    s = re.sub(r"\s+", " ", str(s or "")).strip()
    s = "".join(ch for ch in s if ch.isprintable() and ch not in "<>")
    # P3-N6: feed text must not become links or mentions
    s = re.sub(r"(?i)(?:https?://|hxxps?://|www\.)", "", s)
    s = s.replace("](", "] (")
    s = re.sub(r"(?i)\b([a-z0-9-]+)\.([a-z]{2,24})\b", lambda m: m.group(1) + ".\u200b" + m.group(2), s)
    s = s.replace("@", "@\u200b")
    return s[:n]


MAX_AMOUNT = 1e13
MIN_DATE = 1262304000   # P5-L4: 2010-01-01 UTC   # P4-N7: bigger than any real hack; also keeps totals finite


def _num(v):
    """P3-N4: finite, non-negative, not bool; otherwise unknown. P4-N7: huge ints and unrealistic amounts rejected."""
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    try:
        if not math.isfinite(v) or v < 0 or v > MAX_AMOUNT:
            return None
    except OverflowError:
        return None
    return v


def _search_text(s, n=60):
    """P4-N6: normalized text kept for searching (no zero-width defanging)."""
    s = re.sub(r"\s+", " ", str(s or "")).strip()
    s = "".join(ch for ch in s if ch.isprintable() and ch not in "<>")
    return s[:n].lower()


def _u16(text):
    return len(text.encode("utf-16-le")) // 2


def rows():
    """(list of hack dicts, fetched_at). Raises if the feed can't be read (never guesses)."""
    ttl = float(cfg().get("cache_seconds", 1800))
    with _lock:
        if _cache["rows"] is not None and time.time() - _cache["at"] < ttl:
            return _cache["rows"], _cache["at"]
        data = _fetch()
        if not isinstance(data, list) or not data:
            raise ValueError("bad feed")
        out = []
        skipped = 0
        for h in data:
            if not isinstance(h, dict):
                skipped += 1
                continue
            try:
                if isinstance(h.get("date"), bool):
                    raise ValueError("bad date")
                d = int(h.get("date"))
                if d <= 0:
                    raise ValueError("bad date")
                time.gmtime(d)   # P4-N7: a date the clock can't show is a bad row
                if d < MIN_DATE or d > time.time() + 86400:   # P5-L4: before 2010 or more than a day ahead (e.g. ms timestamps)
                    raise ValueError("unrealistic date")
            except Exception:  # noqa: BLE001
                skipped += 1
                continue
            chains = h.get("chain") if isinstance(h.get("chain"), list) else []
            out.append({"date": d, "name": _clean(h.get("name")) or "unknown",
                        "amount": _num(h.get("amount")),
                        "chains": [_clean(c, 24) for c in chains if c],
                        "qname": _search_text(h.get("name")) or "unknown",   # P4-N6
                        "qchains": [_search_text(c, 24) for c in chains if c],
                        "returned": _num(h.get("returnedFunds")),
                        "kind": _clean(h.get("classification") or h.get("technique"), 40),
                        "target": _clean(h.get("targetType"), 30)})
        if not out:
            raise ValueError("no usable rows")
        _cache.update(at=time.time(), rows=out, skipped=skipped)
        return out, _cache["at"]


def money(v):
    if v is None:
        return "amount unknown"
    v = float(v)
    if v >= 1e9:
        return "$%.2fB" % (v / 1e9)
    if v >= 1e6:
        return "$%.2fM" % (v / 1e6)
    if v >= 1e3:
        return "$%.1fK" % (v / 1e3)
    return "$%.0f" % v


def returned_text(h):
    r = h["returned"]
    if r is None or r == 0:
        return "funds returned: none reported"
    if h["amount"] and r >= h["amount"] * 0.99:
        return "funds returned: all (%s)" % money(r)
    return "funds returned: %s" % money(r)


def line(h):
    day = time.strftime("%b %-d, %Y", time.gmtime(h["date"]))
    chains = ", ".join(h["chains"][:6]) if h["chains"] else "chain unknown"
    extra = " \u00B7 " + h["kind"] if h["kind"] else ""
    return "\u2022 %s \u00B7 %s \u00B7 %s \u00B7 %s\n   %s%s" % (day, h["name"], money(h["amount"]), chains,
                                                             returned_text(h), extra)


def updated_line(fetched):
    return "List fetched %s PT. Source: DefiLlama. It can lag behind the news, so a missing hack does not mean nothing happened." % (
        datetime.fromtimestamp(fetched, ZoneInfo("America/Vancouver")).strftime("%b %-d, %-I:%M %p"))


def report(query, data, fetched, now=None):
    now = time.time() if now is None else now
    data = sorted(data, key=lambda h: h["date"], reverse=True)
    if not query or query.lower() in ("week", "7d", "latest", "recent"):
        recent = [h for h in data if h["date"] >= now - DAYS * 86400 and h["date"] <= now + 86400]
        head = ICON + " Recent Crypto Hacks Radar: last %d days\n\n" % DAYS
        if not recent:
            body = "No hacks are listed for the last %d days. That can mean the list has not caught up yet.\n" % DAYS
        else:
            total = sum(h["amount"] or 0 for h in recent)
            known = sum(1 for h in recent if h["amount"] is not None)
            total_txt = money(total) if known and math.isfinite(total) else "an unknown amount"   # P4-N7
            body = "%d listed, about %s in total (%d with a known amount).\n\n" % (len(recent), total_txt, known)
            body += "\n".join(line(h) for h in recent[:MAX_ROWS])
            if len(recent) > MAX_ROWS:
                body += "\n\n...and %d more." % (len(recent) - MAX_ROWS)
            body += "\n"
        tip = "\nLook up one name: /hackradar solana  or  /hackradar curve"
    else:
        q = query.lower()
        hits = [h for h in data if q in h.get("qname", h["name"].replace("\u200b", "")).lower()
                or any(q in c.lower() for c in h.get("qchains", [c.replace("\u200b", "") for c in h["chains"]]))
                or (q == "bridge" and "bridge" in (h["target"] + " " + h["name"]).lower())]
        head = ICON + " Recent Crypto Hacks Radar: \"%s\"\n\n" % _clean(query, 40)
        if not hits:
            body = "No hacks listed for that name. That does not prove it was never hacked; the list may not include it.\n"
        else:
            body = "%d listed. Newest first:\n\n" % len(hits) + "\n".join(line(h) for h in hits[:MAX_ROWS])
            if len(hits) > MAX_ROWS:
                body += "\n\n...and %d older." % (len(hits) - MAX_ROWS)
            body += "\n"
        tip = "\nSee the last 7 days: /hackradar"
    skipped = int(_cache.get("skipped") or 0)
    note = ("\nNote: %d list entries could not be read and were left out." % skipped) if skipped else ""
    footer = note + "\n" + updated_line(fetched) + tip + "\n\n" + NFA
    text = head + body + footer
    if _u16(text) > 4000:   # P3-N6: Telegram counts UTF-16 units; keep the footer. P4-N7: drop whole entries
        lines_ = body.split("\n")
        entries, cur = [], []
        for ln in lines_:
            if ln.startswith("\u2022 ") and cur:
                entries.append(cur)
                cur = [ln]
            else:
                cur.append(ln)
        if cur:
            entries.append(cur)
        while entries and _u16(head + "\n".join(x for e in entries for x in e) + "\n..." + footer) > 4000:
            entries.pop()
        text = head + "\n".join(x for e in entries for x in e) + "\n..." + footer
    return text


def _work(B, msg, query, private):
    try:
        data, fetched = rows()
        text = report(query, data, fetched)
    except Exception as e:  # noqa: BLE001
        B.log("hack_radar_error", error=type(e).__name__)
        text = ICON + " I couldn't read the hacks list right now, so this is unknown, not \"no hacks\". " \
               "Please try again in a few minutes.\n\n" + NFA
    GB.send(B, msg, text, private, "command:/hackradar")


def run(B, msg, rest, private):
    m = mode()
    if m not in ("admins", "public") or (m == "admins" and not B.is_privileged(msg)):
        return False
    q = (rest or "").strip()
    if q and not QUERY_RE.match(q):
        GB.send(B, msg, ICON + " Send just a protocol, exchange or chain name, like /hackradar solana.",
                private, "command:/hackradar")
        return True
    uid = (msg.get("from") or {}).get("id")
    if COOL.hit("u:%s" % uid, float(cfg().get("user_cooldown_seconds", 10))) and not B.is_privileged(msg):
        GB.send(B, msg, "\u23F3 One moment, please. Try again in a few seconds.", private, "hack_radar_cooldown")
        return True
    if not JOBS.try_start(_work, (B, msg, q, private), sync=SYNC):
        GB.send(B, msg, ICON + " Hacks Radar is busy right now. Please try again in a minute.", private, "hack_radar_busy")
    return True
