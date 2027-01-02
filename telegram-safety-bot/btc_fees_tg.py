#!/usr/bin/env python3
"""/btcfees Bitcoin Network Fees & Difficulty for the Costco Cat group (Dec 29 2026).

Shows the recommended Bitcoin network fees in sat/vB (fastest, about 30 minutes, about 1 hour, economy, minimum)
and the next difficulty adjustment estimate (progress, expected change, blocks and time left).
/btcfees
The /tools button shows the result straight away.
Free public mempool.space API only, no Helius, read-only, stores no member data.
Downloads are bounded (size cap, one overall deadline, same-host redirects only, time left checked on redirects).
Missing, malformed or implausible data is shown as "unknown", never as a made-up number.
Moderation: this tool never exempts anything from moderation (mod_input_ok is always False).
Config: config.json -> "btc_fees": {"mode": "off|admins|public", "user_cooldown_seconds": 10, "cache_seconds": 120}.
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
KEY = "btcfees"
CFG_PATH = os.path.join(HERE, "config.json")
DEFAULTS = {"mode": "off", "user_cooldown_seconds": 10, "cache_seconds": 120}
LIMITS = {"user_cooldown_seconds": (0.0, 3600.0), "cache_seconds": (30.0, 86400.0)}
MOD_EXEMPT = False
RUN_ON_OPEN = True
COMMANDS = ("btcfees",)
MENU_BUTTON = {"text": "\u26CF\uFE0F Bitcoin Fees & Difficulty", "callback_data": "btcfees:open"}
ICON = "\u26CF\uFE0F"
NFA = "NFA \u00B7 DYOR \U0001F431\U0001F6E1\uFE0F"
HOST = "mempool.space"
FEES_URL = "https://mempool.space/api/v1/fees/recommended"
DIFF_URL = "https://mempool.space/api/v1/difficulty-adjustment"
MAX_BYTES = 50_000
CHECK_DEADLINE = 20.0
CHUNK = 64 * 1024
JOBS = GB.Jobs(max_running=2, max_waiting=6)
COOL = GB.Cooldown()
SYNC = False
FETCH_FN = None      # test hook: FETCH_FN(url) -> parsed JSON

USAGE = ICON + " Bitcoin Fees & Difficulty\n\nSend /btcfees to see recommended Bitcoin network fees and the next difficulty adjustment."
UNKNOWN = ICON + " I couldn't check Bitcoin fees or difficulty right now, so this is unknown. Please try again in a few minutes.\n\n" + NFA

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
        section = top.get("btc_fees") if isinstance(top, dict) else None
        if isinstance(section, dict):
            c.update(section)
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("btc_fees config read failed: %s\n" % type(e).__name__)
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
            raise urllib.error.HTTPError(newurl, code, "redirect outside mempool.space refused", headers, fp)
        new = super().redirect_request(req, fp, code, msg, headers, newurl)
        left = _remaining()
        if left <= 0:
            raise TimeoutError("bitcoin fees check deadline")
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
    req = urllib.request.Request(url, headers={"User-Agent": "CostcoCat-btc-fees/1.0", "Accept": "application/json"})
    deadline = time.monotonic() + max(0.0, min(CHECK_DEADLINE, _remaining()))
    left = deadline - time.monotonic()
    if left <= 0:
        raise TimeoutError("bitcoin fees check deadline")
    buf = bytearray()
    with _OPENER.open(req, timeout=min(10.0, left)) as r:  # noqa: S310 - fixed https host, redirects checked first
        if not _ok_url(r.geturl()):
            raise ValueError("redirected")
        while True:
            if time.monotonic() > deadline:
                raise TimeoutError("bitcoin fees download deadline")
            chunk = r.read1(CHUNK) if hasattr(r, "read1") else r.read(CHUNK)
            if not chunk:
                break
            buf += chunk
            if len(buf) > MAX_BYTES:
                raise ValueError("too big")
        if time.monotonic() > deadline:
            raise TimeoutError("bitcoin fees download deadline")
    return json.loads(bytes(buf))



def _num(v):
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    try:
        f = float(v)
    except OverflowError:
        return None
    return f if math.isfinite(f) else None


MAX_FEE = 10000.0  # sat/vB; far above any real recommended fee


def validate_fees(data):
    if not isinstance(data, dict):
        raise InvalidData("bad fees")
    out = {}
    for k in ("fastestFee", "halfHourFee", "hourFee", "economyFee", "minimumFee"):
        v = _num(data.get(k))
        if v is None or v < 0 or v > MAX_FEE:
            raise InvalidData("bad fee " + k)
        out[k] = v
    order = [out[k] for k in ("fastestFee", "halfHourFee", "hourFee", "economyFee", "minimumFee")]
    if order != sorted(order, reverse=True):
        raise InvalidData("fees out of order")
    return out


def validate_diff(data):
    if not isinstance(data, dict):
        raise InvalidData("bad difficulty")
    prog = _num(data.get("progressPercent"))
    change = _num(data.get("difficultyChange"))
    blocks = data.get("remainingBlocks")
    left = _num(data.get("remainingTime"))
    eta = _num(data.get("estimatedRetargetDate"))
    if prog is None or not 0 <= prog <= 100.0001:
        raise InvalidData("bad progress")
    if change is None or not -100 < change < 400:
        raise InvalidData("bad change")  # difficulty can fall at most 75% and rise at most 300% per adjustment
    if isinstance(blocks, bool) or not isinstance(blocks, int) or not 0 <= blocks <= 2016:
        raise InvalidData("bad blocks")
    if left is None or not 0 <= left <= 60 * 86400 * 1000:
        raise InvalidData("bad remaining time")
    if eta is None or eta <= 0:
        raise InvalidData("bad eta")
    eta_s = eta / 1000.0
    now = time.time()
    if eta_s < now - 2 * 86400 or eta_s > now + 60 * 86400:
        raise InvalidData("eta out of range")
    return {"progress": min(prog, 100.0), "change": change, "blocks": blocks, "left_ms": left, "eta": eta_s}


PART_FAIL_TTL = 60.0  # L1: a failed part is not retried for 60 seconds; the other part keeps its own cache


def _load():
    """Return {"fees": dict or None, "diff": dict or None}. Each part is cached on its own.

    A successful part is kept for its normal cache time. A failed part is remembered for PART_FAIL_TTL
    so it is not downloaded again on every request, and the successful part is not re-downloaded either.
    Unknown parts are None. Both missing raises.
    """
    ttl = float(cfg().get("cache_seconds", 120))
    parts = (("fees", FEES_URL, validate_fees), ("diff", DIFF_URL, validate_diff))

    def snapshot():
        now = time.time()
        result, need = {}, []
        for key, _url, _check in parts:
            hit = _cache.get(key)
            if hit and now - hit[0] < min(hit[2], ttl):  # L3: a lowered cache_seconds applies to cached entries too
                result[key] = hit[1]
                continue
            failed = _fail.get(key)
            if failed and now - failed < PART_FAIL_TTL:
                result[key] = None
                continue
            need.append(key)
        return result, need

    with _lock:
        result, need = snapshot()
        if not need:
            if result["fees"] is None and result["diff"] is None:
                raise FetchFailed("btc")
            return result
    wait = _remaining()
    if wait <= 0 or not _fetch_lock.acquire(timeout=wait):
        raise TimeoutError("bitcoin fees check deadline")
    try:
        with _lock:
            result, need = snapshot()
        for key, url, check in parts:
            if key not in need:
                continue
            try:
                value = check(_fetch(url))
            except Exception as e:  # noqa: BLE001
                sys.stderr.write("btc_fees %s failed: %s\n" % (key, type(e).__name__))
                with _lock:
                    _fail[key] = time.time()
                result[key] = None
                continue
            with _lock:
                _fail.pop(key, None)
                _cache[key] = (time.time(), value, ttl)
            result[key] = value
        if result["fees"] is None and result["diff"] is None:
            raise FetchFailed("btc")
        return result
    finally:
        _fetch_lock.release()


def clear_cache():
    with _lock:
        _cache.clear()
        _fail.clear()


def _fee(v):
    if v == int(v):
        return "%d" % int(v)
    text = ("%.2f" % v).rstrip("0").rstrip(".")
    if v > 0 and text in ("0", ""):
        return "<0.01"  # L3: a very small positive fee must not show as 0
    return text


def _dur(ms):
    mins = int(round(ms / 60000.0))
    days, rem = divmod(mins, 1440)
    hours, minutes = divmod(rem, 60)
    parts = []
    if days:
        parts.append("%d day%s" % (days, "" if days == 1 else "s"))
    if hours:
        parts.append("%d hour%s" % (hours, "" if hours == 1 else "s"))
    if not days and minutes:
        parts.append("%d minute%s" % (minutes, "" if minutes == 1 else "s"))
    return " ".join(parts) if parts else "less than a minute"


def _cache_note():
    secs = float(cfg().get("cache_seconds", 120))
    if secs >= 60 and secs % 60 == 0:
        m = int(secs // 60)
        return "This result can be up to %d minute%s old." % (m, "" if m == 1 else "s")
    return "This result can be up to %d seconds old." % round(secs)


def answer(rest):
    if str(rest or "").strip():
        return ICON + " Send just /btcfees, with nothing after it.\n\n" + NFA
    _deadline.at = time.monotonic() + CHECK_DEADLINE
    try:
        res = _load()
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("btc_fees failed: %s\n" % type(e).__name__)
        return UNKNOWN
    finally:
        _deadline.at = None
    lines = [ICON + " Bitcoin Fees & Difficulty", ""]
    f = res["fees"]
    if f is None:
        lines.append("Recommended fees: unknown")
    else:
        lines.append("Recommended fees (sat per vByte):")
        lines.append("Fastest (next block): %s" % _fee(f["fastestFee"]))
        lines.append("About 30 minutes: %s" % _fee(f["halfHourFee"]))
        lines.append("About 1 hour: %s" % _fee(f["hourFee"]))
        lines.append("Economy: %s" % _fee(f["economyFee"]))
        lines.append("Minimum: %s" % _fee(f["minimumFee"]))
    lines.append("")
    d = res["diff"]
    if d is None:
        lines.append("Next difficulty adjustment: unknown")
    else:
        ch = d["change"]
        if abs(ch) < 0.005:
            change = "about the same"
        elif ch > 0:
            change = "up about %.2f%%" % ch
        else:
            change = "down about %.2f%%" % -ch
        lines.append("Next difficulty adjustment:")
        lines.append("Progress: %.1f%% of the way there" % d["progress"])
        lines.append("Expected change: %s" % change)
        lines.append("Blocks left: %d, about %s" % (d["blocks"], _dur(d["left_ms"])))
        lines.append("Estimated date: %s UTC" % time.strftime("%b %d, %Y", time.gmtime(d["eta"])))
    lines.append("")
    lines.append("Fees are what you pay the Bitcoin network to send a transaction, in satoshis per vByte. "
                 "A higher fee usually gets confirmed sooner. Wallets often pick a fee for you. "
                 "Difficulty is how hard it is to mine a Bitcoin block. It changes about every 2,016 blocks.")
    lines.append("This is not advice.")
    if f is not None or d is not None:
        lines.append(_cache_note())  # L1: shown whenever at least one part is shown
    lines.append("Source: mempool.space")
    lines.append("")
    lines.append(NFA)
    return "\n".join(lines)


def _work(B, msg, rest, private):
    try:
        text = answer(rest)
    except Exception as e:  # noqa: BLE001
        B.log("btc_fees_error", error=type(e).__name__)
        text = UNKNOWN
    GB.send(B, msg, text, private, "command:/btcfees")


def _pasted_secret(rest):
    s = str(rest or "").strip()
    if not s:
        return False
    try:
        import dm_secret_guard
        if dm_secret_guard._strict_secret(s):
            return True
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("btc_fees strict secret check failed: %s\n" % type(e).__name__)
    try:
        return bool(GB.is_secret(s))
    except Exception:  # noqa: BLE001
        return len(s.split()) >= 12


def run_secret_refusal(B, msg, private):
    GB.delete(B, msg, private, "btc_fees_secret_paste")
    B.log("btc_fees_secret_refused", private=private)
    GB.send(B, msg, "STOP. That looks like a seed phrase or private key. I deleted it if I could. "
            "Never share it with anyone, not even a bot. If you pasted it anywhere online, move your funds to a new wallet.",
            private, "btc_fees_secret_warning")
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
            GB.send(B, msg, "One moment, please. Try again in a few seconds.", private, "btc_fees_cooldown")
        return True
    if not JOBS.try_start(_work, (B, msg, rest, private), sync=SYNC):
        GB.send(B, msg, ICON + " Bitcoin Fees & Difficulty is busy right now. Please try again in a minute.", private,
                "btc_fees_busy")
    return True
