#!/usr/bin/env python3
"""/realyield Real Yield Check for the Costco Cat group (Dec 29 2026).

Splits the yield DefiLlama lists for a pool into base yield (from the pool itself) and token rewards, and flags
small pools, pools DefiLlama marks as outliers, and yields that are mostly rewards or far above their 30-day average.
/realyield                      -> largest Solana stablecoin pools
/realyield <symbol, project, chain, or DefiLlama pool id>
The /tools button shows the default list straight away.
Free public DefiLlama Yields data only (yields.llama.fi/pools), no Helius, read-only, stores no member data.
The ~13 MB yields response is slimmed to the fields used here and cached in memory.
Missing or failed data is shown as "unknown" or "couldn't check", never as safe.
Moderation: this tool never exempts anything from moderation (mod_input_ok is always False), so putting /realyield in
front of a message never protects scam phrases or links.
Config: config.json -> "real_yield": {"mode": "off|admins|public", "user_cooldown_seconds": 10, "cache_seconds": 1800}.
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
KEY = "realyield"
CFG_PATH = os.path.join(HERE, "config.json")
DEFAULTS = {"mode": "off", "user_cooldown_seconds": 10, "cache_seconds": 1800}
MOD_EXEMPT = False
RUN_ON_OPEN = True          # the /tools button shows the largest Solana stablecoin pools straight away
COMMANDS = ("realyield",)
MENU_BUTTON = {"text": "\U0001F4B9 Real Yield Check", "callback_data": "realyield:open"}
ICON = "\U0001F4B9"
NFA = "NFA \u00B7 DYOR \U0001F431\U0001F6E1\uFE0F"
YIELDS_URL = "https://yields.llama.fi/pools"
MAX_BYTES = 80_000_000
JOBS = GB.Jobs(max_running=2, max_waiting=6)
COOL = GB.Cooldown()
SYNC = False
FETCH_FN = None      # test hook: FETCH_FN(url) -> parsed JSON

TOP_N = 8            # pools on the default list
MATCH_N = 6          # pools shown for a search
SMALL_TVL = 1_000_000
HIGH_APY = 50.0
REWARD_HEAVY = 0.5
SPIKE_RATIO = 2.0

UNKNOWN = ICON + " I couldn't check yields right now, so this is unknown, not a clean result. " \
          "Please try again in a few minutes.\n\n" + NFA


LIMITS = {"user_cooldown_seconds": (0.0, 3600.0), "cache_seconds": (30.0, 86400.0)}


def cfg():
    """L5: cooldown and cache settings must be finite numbers within sensible limits; anything else falls back to
    DEFAULTS, so a malformed config value can never raise inside run()."""
    c = dict(DEFAULTS)
    try:
        with open(CFG_PATH, encoding="utf-8") as f:
            section = json.load(f).get("real_yield") or {}
        if isinstance(section, dict):
            c.update(section)
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("real_yield config read failed: %s\n" % type(e).__name__)
    for key, (lo, hi) in LIMITS.items():
        v = c.get(key)
        ok = isinstance(v, (int, float)) and not isinstance(v, bool)
        if ok:
            try:
                ok = math.isfinite(v) and lo <= v <= hi
            except OverflowError:
                ok = False
        if not ok:
            c[key] = DEFAULTS[key]
        else:
            c[key] = float(v)
    if str(c.get("mode", "off")).lower() not in ("off", "admins", "public"):
        c["mode"] = "off"
    return c


def mode():
    return str(cfg().get("mode", "off")).lower()


def is_on():
    return mode() == "public"


def handles(cmd):
    return cmd in COMMANDS and mode() in ("admins", "public")


def prompt_text():
    return (ICON + " Real Yield Check\n\nSend a token symbol, project or chain, like USDC, Jupiter Lend or Solana. "
            "Or send nothing and type /realyield to see the largest Solana stablecoin pools.")


def redact_for_log(text):
    return None


def mod_input_ok(rest):
    """Never exempt. /realyield messages always go through normal moderation, in every mode."""
    return False


# ---------- fetching ----------
_cache = {}
_lock = threading.Lock()
_key_locks = {}
_fail = {}
FAIL_TTL = 60.0


class FetchFailed(Exception):
    """A recent failure is cached; don't download again yet."""


FETCH_DEADLINE = 45.0     # L4: overall deadline for the whole download, not just one socket operation
CHUNK = 256 * 1024
ALLOWED_HOST = "yields.llama.fi"


class _NoOffsiteRedirect(urllib.request.HTTPRedirectHandler):
    """L4: refuse any redirect that does not stay on https://yields.llama.fi, before following it."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        parts = urllib.parse.urlsplit(newurl)
        if parts.scheme != "https" or (parts.hostname or "").lower() != ALLOWED_HOST:
            raise urllib.error.HTTPError(newurl, code, "redirect outside yields.llama.fi refused", headers, fp)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_OPENER = urllib.request.build_opener(_NoOffsiteRedirect)


def _fetch(url):
    if FETCH_FN is not None:
        return FETCH_FN(url)
    req = urllib.request.Request(url, headers={"User-Agent": "CostcoCat-real-yield/1.0", "Accept": "application/json"})
    deadline = time.monotonic() + FETCH_DEADLINE
    buf = bytearray()
    with _OPENER.open(req, timeout=20) as r:  # noqa: S310 - fixed https host, redirects checked before following
        if urllib.parse.urlsplit(r.geturl()).hostname != ALLOWED_HOST:
            raise ValueError("redirected")
        while True:
            if time.monotonic() > deadline:
                raise TimeoutError("yields download deadline")
            chunk = r.read1(CHUNK) if hasattr(r, "read1") else r.read(CHUNK)
            if not chunk:
                break
            buf += chunk
            if len(buf) > MAX_BYTES:
                raise ValueError("too big")
    return json.loads(bytes(buf))


def _num(v):
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    try:
        if not math.isfinite(v):
            return None
    except OverflowError:
        return None
    return float(v)


def _str(v, n=60):
    return v.strip()[:n] if isinstance(v, str) else ""


KEEP = ("pool", "chain", "project", "symbol", "poolMeta", "tvlUsd", "apy", "apyBase", "apyReward", "apyMean30d",
        "stablecoin", "outlier", "exposure", "ilRisk")


def _slim(data):
    """Keep only the fields used here, so the cached copy is a fraction of the ~13 MB response."""
    if not isinstance(data, dict) or str(data.get("status", "success")).lower() != "success":
        raise ValueError("bad yields response")
    rows = data.get("data")
    if not isinstance(rows, list) or not rows:
        raise ValueError("empty yields list")
    out = []
    for r in rows:
        if not isinstance(r, dict) or not _str(r.get("pool"), 80):
            continue
        s = {k: r.get(k) for k in KEEP}
        for k in ("pool", "chain", "project", "symbol", "poolMeta", "exposure", "ilRisk"):
            s[k] = _str(s[k], 80)
        for k in ("tvlUsd", "apy", "apyBase", "apyReward", "apyMean30d"):
            s[k] = _num(s[k])
        s["stablecoin"] = s["stablecoin"] if isinstance(s["stablecoin"], bool) else None
        s["outlier"] = s["outlier"] if isinstance(s["outlier"], bool) else None
        out.append(s)
    if not out:
        raise ValueError("no usable pools")
    return out


def pools():
    """(slim pool list, fetched_at). Cached for cache_seconds; failures cached for FAIL_TTL; one download at a time."""
    key = "pools"
    ttl = float(cfg().get("cache_seconds", 1800))
    now = time.time()
    with _lock:
        hit = _cache.get(key)
        if hit and now - hit[0] < ttl:
            return hit[1], hit[0]
        kl = _key_locks.setdefault(key, threading.Lock())
    with kl:
        now = time.time()
        with _lock:
            hit = _cache.get(key)
            if hit and now - hit[0] < ttl:
                return hit[1], hit[0]
            failed_at = _fail.get(key)
            if failed_at and now - failed_at < FAIL_TTL:
                raise FetchFailed(key)
        try:
            data = _slim(_fetch(YIELDS_URL))
        except Exception:
            with _lock:
                _fail[key] = time.time()
            raise
        with _lock:
            _fail.pop(key, None)
            _cache[key] = (now, data)
        return data, now


def clear_cache():
    with _lock:
        _cache.clear()
        _fail.clear()


# ---------- formatting ----------
def _clean(s, n=40):
    """Display text from DefiLlama: drop control / format characters, and break dots so a pool name can never
    turn into a clickable link in the group."""
    raw = str(s or "")
    # L3: URL syntax in a display field (scheme, encoded dots, www.) is not shown at all.
    if _URLISH_RE.search(raw):
        return "unknown"
    s = "".join(ch for ch in raw if ch.isprintable() and ch not in "\u200b\u200c\u200d\u2060\ufeff\u200e\u200f")
    s = s.replace(".", "\u2024").replace("\u3002", "\u2024").replace("\uff0e", "\u2024").replace("\uff61", "\u2024")
    # L3: break mentions so "@name" never becomes a clickable Telegram mention.
    s = s.replace("@", "\uff20")
    s = re.sub(r"\s+", " ", s).strip()
    return s[:n] if s else "?"


_URLISH_RE = re.compile(r"(?i)://|%2e|%e3%80%82|%ef%bc%8e|%ef%bd%a1|\bwww\d*\.|\bt\.me/|\bhref\b")


def pct(v):
    return "unknown" if v is None else "%.2f%%" % v


def money(v):
    if v is None:
        return "unknown"
    a = abs(v)
    if a >= 1e9:
        return "$%.2fB" % (v / 1e9)
    if a >= 1e6:
        return "$%.2fM" % (v / 1e6)
    if a >= 1e3:
        return "$%.1fK" % (v / 1e3)
    return "$%.0f" % v


def reward_of(p):
    """Reward APY. DefiLlama leaves apyReward empty when a pool pays no rewards; if total and base are listed and
    equal, that means 0. Otherwise an empty reward is unknown."""
    if p["apyReward"] is not None:
        return p["apyReward"]
    if p["apy"] is not None and p["apyBase"] is not None and abs(p["apy"] - p["apyBase"]) <= 0.01:
        return 0.0
    return None


def flags_for(p):
    flags = []
    tvl = p["tvlUsd"]
    if tvl is None:
        flags.append("pool size unknown")
    elif tvl < SMALL_TVL:
        flags.append("small pool (under $1M), yields can swing and exits can be harder")
    if p["outlier"] is True:
        flags.append("DefiLlama marks this yield as unusual (outlier)")
    elif p["outlier"] is None:
        flags.append("unusual-yield check unknown")
    apy, rew = p["apy"], reward_of(p)
    if apy is not None and apy >= HIGH_APY:
        flags.append("very high advertised yield (50%+)")
    if apy is not None and apy > 0 and rew is not None and rew / apy >= REWARD_HEAVY:
        flags.append("half or more of this yield is token rewards, which can be cut or lose value")
    m30 = p["apyMean30d"]
    if apy is not None and m30 is not None and m30 > 0 and apy >= SPIKE_RATIO * m30 and apy - m30 >= 1:
        flags.append("well above its 30-day average right now")
    if p["ilRisk"] == "yes":
        flags.append("impermanent loss risk listed")
    return flags


def pool_lines(p, idx=None):
    name = "%s \u00B7 %s" % (_clean(p["project"]), _clean(p["symbol"]))
    if p["poolMeta"]:
        name += " (%s)" % _clean(p["poolMeta"], 40)
    head = ("%d. %s" % (idx, name)) if idx else name
    lines = [head, "   Chain: %s" % _clean(p["chain"], 30),
             "   Total APY: %s" % pct(p["apy"]),
             "   Base APY (from the pool): %s" % pct(p["apyBase"]),
             "   Reward APY (paid in tokens): %s" % pct(reward_of(p)),
             "   TVL: %s" % money(p["tvlUsd"]),
             "   30-day average APY: %s" % pct(p["apyMean30d"])]
    fl = flags_for(p)
    if fl:
        lines.append("   \u26A0\uFE0F " + "; ".join(fl))
    return lines


def _when(ts):
    return time.strftime("%b %d, %I:%M %p PT", time.localtime(ts))


FOOTER = ("Base APY comes from the pool itself (fees, lending interest). Reward APY is paid in tokens and can be cut "
          "or lose value. Yields change, and a high yield is not a sign a pool is safe.")


# ---------- lookup ----------
POOL_ID_RE = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")
INPUT_RE = re.compile(r"^[A-Za-z0-9 $#+\-_/]{1,60}$")
LINK_HINT = ICON + " Send a token symbol, project or chain, like /realyield USDC, not a link. Links are not checked here."


def _norm(s):
    return re.sub(r"[^a-z0-9]+", " ", str(s or "").lower()).strip()


def _short_name(val):
    v = str(val or "").strip()
    if len(v) > 40 or len(v.split()) > 4 or not re.match(r"^[\w $#+\-/]+$", v):
        return None
    return _clean(v, 40)


def _matches(p, words):
    hay = " ".join(_norm(p[k]) for k in ("symbol", "project", "chain", "poolMeta"))
    toks = set(hay.split())
    sym_parts = set(_norm(p["symbol"]).split())
    for w in words:
        if w in toks or w in sym_parts:
            continue
        if len(w) >= 3 and w in hay.replace(" ", ""):
            continue
        return False
    return True


def default_pools(rows):
    sol = [p for p in rows if p["chain"].lower() == "solana" and p["stablecoin"] is True]
    sol.sort(key=lambda p: -(p["tvlUsd"] or 0))
    return sol[:TOP_N]


def render_list(title, items, fetched, note=None):
    lines = [ICON + " " + title, "DefiLlama data from %s" % _when(fetched), ""]
    for i, p in enumerate(items, 1):
        lines += pool_lines(p, i)
        lines.append("")
    if note:
        lines += [note, ""]
    lines += [FOOTER, "", "Search: /realyield USDC, /realyield jupiter lend, /realyield ethereum", "", NFA]
    def build(keep, omitted_extra):
        out = [ICON + " " + title, "DefiLlama data from %s" % _when(fetched), ""]
        for i, p in enumerate(items[:keep], 1):
            out += pool_lines(p, i)
            out.append("")
        omitted = len(items) - keep + omitted_extra
        if note:
            out += [note, ""]
        if omitted > 0:
            out += ["%d more pool%s left out so this reply fits in one message." % (omitted, "" if omitted == 1 else "s"), ""]
        out += [FOOTER, "", "Search: /realyield USDC, /realyield jupiter lend, /realyield ethereum", "", NFA]
        return "\n".join(out)

    # L2: if the reply is too long, drop whole pools from the end, say how many were left out, and keep the footer.
    keep = len(items)
    text = build(keep, 0)
    while _u16(text) > 4000 and keep > 1:
        keep -= 1
        text = build(keep, 0)
    if _u16(text) > 4000:
        text = UNKNOWN
    return text


def _u16(text):
    return len(text.encode("utf-16-le")) // 2


def answer(rest):
    rest = str(rest or "").strip()
    try:
        rows, fetched = pools()
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("real_yield pools failed: %s\n" % type(e).__name__)
        return UNKNOWN
    if not rest:
        top = default_pools(rows)
        if not top:
            return (ICON + " I couldn't find the Solana stablecoin pools in DefiLlama's list right now, so this is "
                    "unknown, not a clean result.\n\n" + NFA)
        return render_list("Real Yield Check: largest Solana stablecoin pools", top, fetched)
    if POOL_ID_RE.match(rest):
        hit = [p for p in rows if p["pool"].lower() == rest.lower()]
        if not hit:
            return ICON + " I couldn't find that pool id on DefiLlama. Unknown, not a clean result.\n\n" + NFA
        return render_list("Real Yield Check", hit[:1], fetched)
    if "://" in rest or "." in rest or not INPUT_RE.match(rest):
        return LINK_HINT + "\n\n" + NFA
    words = _norm(rest).split()
    if not words:
        return LINK_HINT + "\n\n" + NFA
    hits = [p for p in rows if _matches(p, words)]
    # Prefer pools whose own symbol contains a searched word, so "jupiter lend usdc" lists USDC pools first.
    sym_hits = [p for p in hits if any(w in set(_norm(p["symbol"]).split()) for w in words)]
    if sym_hits and len(words) > 1:
        hits = sym_hits
    if not hits:
        shown = _short_name(rest)
        what = ('"%s"' % shown) if shown else "that"
        return (ICON + " I couldn't find a yield pool matching %s on DefiLlama. Try a token symbol or project, "
                "like /realyield USDC. Not finding it does not mean it is safe.\n\n" % what + NFA)
    hits.sort(key=lambda p: -(p["tvlUsd"] or 0))
    note = None
    if len(hits) > MATCH_N:
        note = "%d pools match; showing the %d largest by TVL." % (len(hits), MATCH_N)
    return render_list("Real Yield Check: %s" % (_short_name(rest) or "results"), hits[:MATCH_N], fetched, note)


def _work(B, msg, rest, private):
    try:
        text = answer(rest)
    except Exception as e:  # noqa: BLE001
        B.log("real_yield_error", error=type(e).__name__)
        text = UNKNOWN
    GB.send(B, msg, text, private, "command:/realyield")


def _pasted_secret(rest):
    try:
        import dm_secret_guard
        if dm_secret_guard._strict_secret(str(rest)):
            return True
    except Exception as e:  # noqa: BLE001 - fall through to the shared secret check
        sys.stderr.write("real_yield strict secret check failed: %s\n" % type(e).__name__)
    try:
        return bool(GB.is_secret(str(rest)))
    except Exception:  # noqa: BLE001
        return len(str(rest).split()) >= 12


def run_secret_refusal(B, msg, private):
    GB.delete(B, msg, private, "real_yield_secret_paste")
    B.log("real_yield_secret_refused", private=private)
    GB.send(B, msg, "STOP. That looks like a seed phrase or private key. I deleted it if I could. "
            "Never share it with anyone, not even a bot. Real Yield Check only needs a token, project or chain name.",
            private, "command:/realyield", reply=False)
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
            GB.send(B, msg, "One moment, please. Try again in a few seconds.", private, "real_yield_cooldown")
        return True
    if not JOBS.try_start(_work, (B, msg, rest, private), sync=SYNC):
        GB.send(B, msg, ICON + " Real Yield Check is busy right now. Please try again in a minute.", private, "real_yield_busy")
    return True
