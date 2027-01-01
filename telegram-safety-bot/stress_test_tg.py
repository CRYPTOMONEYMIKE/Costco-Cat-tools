#!/usr/bin/env python3
"""/stresstest (alias /whatif) Portfolio Stress Test for the Costco Cat ($CCAT) group bot (Dec 30 2026).

A beginner risk coach in a private chat with the bot, one-tap buttons. The member uses the coins saved with
/myholdings, or types a list like "2 SOL, 0.1 BTC, 5000000 CCAT". The tool prices them live and shows:

  Overview        live value of each coin and its share, the biggest share, and a simple spread label
                  (spread out / somewhat concentrated / very concentrated).
  What if?        every coin falls 20%, 30% or 50%: the dollar loss, what is left, and how big a rise is needed
                  just to get back to today's value (+25%, +43%, +100%).
  One coin to 0   each coin goes to zero (a rug or collapse): how much of the portfolio disappears.
  Past 90 days    replays the last 90 days of daily prices with today's amounts: the worst peak-to-bottom fall,
                  the worst single day, and the biggest coin's own worst fall. Coins with no price history are
                  left out and named.
  Risk check      5 quick questions (emergency fund, borrowed money, share in one coin, time horizon, reaction to a
                  50% fall) with a plain-English summary and habits that lower risk.

$CCAT is priced from its official Meteora pool through GeckoTerminal (it is not on CoinGecko). Other coins use
CoinGecko through the shared coingecko_cache (cached, paced). No Helius. Missing data is shown as "unavailable",
never as a made-up number. Nothing new is stored on disk: the typed list lives in memory for a short time only, and
saved holdings are only read, never changed.

Private chat only. In a group, /stresstest only replies with one button that opens the private chat, so holdings
never appear in the group. Seed phrases, private keys, JSON keypairs and secrets inside links are refused before any
network call (dm_secret_guard + BIP39 wordlist ratio), the pasted message is deleted when possible, and pasted input
is never written to the log.
Hooks into guided_tools.py (KEY, COMMANDS, MENU_BUTTON, mode(), run(), RUN_ON_OPEN) plus CALLBACK_PREFIX/on_callback.
v2 (Dec 30 2026), Kepler #2 review fixes: H1 numbered seed phrases always checked; H2 $CCAT live price from the
GeckoTerminal pool price, stale fallback dated; M1 replay dollar figure uses only replayed coins; M2 failed history
fetches retried; M3 coins with short history left out and named, replay start date shown; M4 thousands commas like
1,000,000; M5 names with stray numbers or k/m suffixes rejected or expanded, resolved coin name shown; L1 GT candle
day alignment; L2 unused "del" callback removed; L3 no test buttons when no price; L4 histories reloaded after the
cache TTL.
Config: config.json -> "stress_test": {"mode": "off|admins|public", "user_cooldown_seconds": 10, "cache_seconds": 600}.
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
KEY = "stresstest"
CFG_PATH = os.path.join(HERE, "config.json")
DEFAULTS = {"mode": "off", "user_cooldown_seconds": 10, "cache_seconds": 600}
MOD_EXEMPT = False
RUN_ON_OPEN = True
SYNC = False
COMMANDS = ("stresstest", "whatif")
CALLBACK_PREFIX = "strs:"
ICON = "\U0001F32A\uFE0F"
NAME = "Portfolio Stress Test"
MENU_BUTTON = {"text": ICON + " Portfolio Stress Test", "callback_data": "stresstest:open"}
BOT_USERNAME = "CostcopussycatCCAT_bot"
FOOTER = "Education only, not financial advice. Past moves do not predict future ones. NFA, DYOR. Not affiliated with Costco Wholesale."
FALLBACK_CCAT = "EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH"

CG_CHART = "https://api.coingecko.com/api/v3/coins/%s/market_chart?vs_currency=usd&days=90&interval=daily"
GT_POOLS = "https://api.geckoterminal.com/api/v2/networks/solana/tokens/%s/pools?page=1"
GT_OHLCV = "https://api.geckoterminal.com/api/v2/networks/solana/pools/%s/ohlcv/day?limit=100&currency=usd"
ALLOWED_HOSTS = ("api.coingecko.com", "api.geckoterminal.com")
MAX_BYTES = 4_000_000
UA = {"User-Agent": "CostcoCatBot/stress-test (+https://costcocat.com)", "Accept": "application/json"}
HISTORY_DAYS = 90
STALE_DAYS = 3
MAX_COINS = 15
MAX_AMOUNT = 1e15
DROPS = (20, 30, 50)

GET_IMPL = None    # tests: (url) -> parsed JSON or None
CLOCK = time.time
JOBS = GB.Jobs(max_running=2, max_waiting=4)
COOL = GB.Cooldown()
STATE_TTL = 1800

_CB_RE = re.compile(r"^strs:(home|saved|type|how|menu|drop|d20|d30|d50|zero|hist|quiz|again|"
                    r"q[1-5][a-d]|qback)$")
_NUM = r"\$?\d[\d,_]*(?:\.\d+)?|\.\d+"
_SUFFIX = {"k": 1e3, "m": 1e6, "b": 1e9}
_PAIR_SUFFIX_RE = re.compile(
    r"^\s*(?:(%s)\s*([kKmMbB])\s+([A-Za-z$][A-Za-z0-9 .\-]{0,39})|([A-Za-z$][A-Za-z0-9 .\-]{0,39}?)\s*[:=]?\s*(%s)\s*([kKmMbB]))\s*$"
    % (_NUM, _NUM))
_PAIR_RE = re.compile(r"^\s*(?:(%s)\s*(?:x\s*)?([A-Za-z$][A-Za-z0-9 .\-]{0,39})|([A-Za-z$][A-Za-z0-9 .\-]{0,39}?)\s*[:=]?\s*(%s))\s*$"
                      % (_NUM, _NUM))

_LOCK = threading.RLock()
_STATE = {}     # uid -> {"coins": [...], "source": "saved"|"typed", "quiz": [...], "t": ts}
_TAP = {}
_CACHE = {}     # key -> (t, value)


# ---------------- config ----------------
def _top_cfg():
    try:
        with open(CFG_PATH, encoding="utf-8") as f:
            top = json.load(f)
        return top if isinstance(top, dict) else {}
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("stress test config read failed: %s\n" % type(e).__name__)
        return {}


def cfg():
    c = dict(DEFAULTS)
    section = _top_cfg().get("stress_test")
    if isinstance(section, dict):
        c.update(section)
    return c


def mode():
    m = str(cfg().get("mode", "off")).lower()
    return m if m in ("off", "admins", "public") else "off"


def is_on():
    return mode() == "public"


def official_ca():
    ca = str(_top_cfg().get("contract_address") or "").strip()
    return ca or FALLBACK_CCAT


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
    return home_screen()[0]


def deep_link():
    return "https://t.me/%s?start=%s" % (BOT_USERNAME, KEY)


def redact_for_log(text):
    s = str(text or "").strip()
    m = re.match(r"(?i)^/(stresstest|whatif)(?:@\w+)?(?![A-Za-z0-9_])(.*)$", s, re.S)
    if m and m.group(2).strip():
        return "/" + m.group(1).lower() + " [input not logged]"
    return None


def mod_input_ok(rest):
    return False


# ---------------- input ----------------
def _amount(raw):
    s = str(raw or "").strip().lstrip("$").replace("_", "")
    if "," in s:
        if not re.fullmatch(r"\d{1,3}(,\d{3})+(\.\d+)?", s):
            return None
        s = s.replace(",", "")
    try:
        v = float(s)
    except ValueError:
        return None
    if not math.isfinite(v) or v <= 0 or v > MAX_AMOUNT:
        return None
    return v


def _strip_thousands(s):
    """M4: '1,000,000' -> '1000000' (only commas that sit between a digit and exactly 3 digits)."""
    prev = None
    while prev != s:
        prev = s
        s = re.sub(r"(?<=\d),(?=\d{3}(?!\d))", "", s)
    return s


def parse_list(text):
    """'2 SOL, 0.1 BTC, CCAT 5000000' -> [(amount, coin name)], or None if any part is not an amount + coin."""
    s = str(text or "").strip()
    if not s or len(s) > 600:
        return None
    s = _strip_thousands(s)
    parts = [p for p in re.split(r"[,;\n]+|\s+(?:and|&)\s+", s) if p.strip()]
    out = []
    for p in parts:
        p = p.strip()
        mult = 1.0
        m = _PAIR_SUFFIX_RE.match(p)
        if m:
            if m.group(1) is not None:
                amt, suf, name = _amount(m.group(1)), m.group(2), m.group(3)
            else:
                amt, suf, name = _amount(m.group(5)), m.group(6), m.group(4)
            mult = _SUFFIX[suf.lower()]
        else:
            m = _PAIR_RE.match(p)
            if not m:
                return None
            if m.group(1) is not None:
                amt, name = _amount(m.group(1)), m.group(2)
            else:
                amt, name = _amount(m.group(4)), m.group(3)
        name = re.sub(r"\s+", " ", str(name or "")).strip().lstrip("$").strip()
        if amt is None or not name or not re.search(r"[A-Za-z]", name):
            return None
        # M5: a name with a standalone number ("SOL 2 BTC", "SOL 3") or a stray k/m suffix is not a coin name.
        if any(re.fullmatch(r"[\d.,$]+", tok) for tok in name.split()):
            return None
        if len(name) == 1 and name.lower() in _SUFFIX:
            return None
        amt = amt * mult
        if not math.isfinite(amt) or amt > MAX_AMOUNT:
            return None
        out.append((amt, name))
    if not out or len(out) > MAX_COINS:
        return None
    if re.search(r"(?i)\d\s*e\s*\d", s):   # scientific notation like 1e20 is not a supported amount
        return None
    return out


def _numbered_names_seed(s):
    """H1: a numbered seed phrase ('1 abandon\n2 ability ...', 'abandon 1, ability 2 ...') parses as a coin list.
    Check the coin names alone (numbers removed) with the BIP39 wordlist ratio once there are 8 or more names."""
    pairs = parse_list(s)
    if not pairs or len(pairs) < 8:
        return False
    names = [str(n).strip().lower() for _a, n in pairs]
    try:
        import bip39_ratio
        if bip39_ratio.bip39_ratio_secret(" ".join(names)):
            return True
        # The ratio check needs 12 words. A shorter numbered list (8 to 11 entries) whose every name is a single
        # BIP39 word is refused too. Real coin lists do not look like that.
        wl = bip39_ratio.bip39_words()
        return bool(wl) and all(n in wl for n in names)
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("stress test bip39 names check failed: %s\n" % type(e).__name__)
        return False


def _pasted_secret(rest):
    """H1 (Kepler #2 v1 review): the secret checks ALWAYS run on the raw text, even when it parses as a coin list."""
    s = str(rest or "").strip()
    if not s:
        return False
    try:
        import dm_secret_guard
        if dm_secret_guard._strict_secret(s):
            return True
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("stress test strict secret check failed: %s\n" % type(e).__name__)
    try:
        import bip39_ratio
        if bip39_ratio.bip39_ratio_secret(s):
            return True
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("stress test bip39 check failed: %s\n" % type(e).__name__)
    try:
        import dm_secret_guard
        if dm_secret_guard._last_resort(s):
            return True
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("stress test last-resort secret check failed: %s\n" % type(e).__name__)
    return _numbered_names_seed(s)


def run_secret_refusal(B, msg, private):
    GB.delete(B, msg, private, "stress_test_secret_paste")
    B.log("stress_test_secret_refused", private=private)
    GB.send(B, msg, "\U0001F6D1 STOP. That looks like a seed phrase or private key. I deleted it if I could. "
            "Never share it with anyone, not even a bot. If you pasted it anywhere online, move your funds to a new "
            "wallet. The Portfolio Stress Test never needs it: just coin names and amounts.",
            private, "stress_test_secret_warning")
    return True


# ---------------- network ----------------
class _SameHostRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        new = urllib.parse.urlparse(newurl)
        if new.scheme != "https" or new.hostname not in ALLOWED_HOSTS:
            raise urllib.error.URLError("redirect to another host refused")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_OPENER = urllib.request.build_opener(_SameHostRedirects)


def get_json(url):
    p = urllib.parse.urlparse(url)
    if p.scheme != "https" or p.hostname not in ALLOWED_HOSTS:
        return None
    if GET_IMPL is not None:
        try:
            return GET_IMPL(url)
        except Exception:  # noqa: BLE001
            return None
    try:
        import coingecko_cache as CGC
    except Exception:  # noqa: BLE001
        CGC = None

    def fetch(u):
        for i in range(2):
            try:
                req = urllib.request.Request(u, headers=UA)  # noqa: S310  # nosec B310 - host checked above
                with _OPENER.open(req, timeout=15) as r:  # noqa: S310  # nosec B310 - fixed https API hosts
                    return json.loads(r.read(MAX_BYTES))
            except urllib.error.HTTPError as e:
                if e.code == 429:
                    time.sleep(1.5 * (i + 1))
                    continue
                return None
            except Exception:  # noqa: BLE001
                time.sleep(0.8)
        return None
    if CGC is not None and p.hostname == "api.coingecko.com":
        try:
            return CGC.cached(url, fetch)
        except Exception:  # noqa: BLE001
            return None
    return fetch(url)


def _cache_ttl():
    try:
        return max(0.0, min(86400.0, float(cfg().get("cache_seconds", 600))))
    except (TypeError, ValueError):
        return 600.0


def _cached(key, fn):
    with _LOCK:
        hit = _CACHE.get(key)
        if hit is not None and CLOCK() - hit[0] < _cache_ttl():
            return hit[1]
    val = fn()
    if val:   # never cache a failure
        with _LOCK:
            _CACHE[key] = (CLOCK(), val)
            if len(_CACHE) > 1000:
                for k in sorted(_CACHE, key=lambda k: _CACHE[k][0])[:500]:
                    _CACHE.pop(k, None)
    return val


def _num(x):
    try:
        v = float(x)
        return v if math.isfinite(v) else None
    except (TypeError, ValueError):
        return None


def _day(ts_seconds):
    return int(ts_seconds) // 86400


def history_cg(cid):
    """{day: close usd} for a CoinGecko coin id, last ~90 days. {} if unavailable."""
    if not re.fullmatch(r"[a-z0-9-]{1,80}", cid or ""):
        return {}

    def fetch():
        d = get_json(CG_CHART % cid)
        out = {}
        for row in (d or {}).get("prices") or [] if isinstance(d, dict) else []:
            if not isinstance(row, (list, tuple)) or len(row) < 2:
                continue
            v, ts = _num(row[1]), _num(row[0])
            if v is not None and v > 0 and ts is not None and ts > 0:
                out[_day(int(ts) // 1000)] = v
        return out
    return dict(_cached("cg:" + cid, fetch) or {})


def history_ccat():
    """{day: close usd} for official $CCAT from its most liquid GeckoTerminal pool. {} if unavailable."""
    def fetch():
        ca = official_ca()
        pools = get_json(GT_POOLS % ca)
        best, best_liq = None, -1.0
        for p in ((pools or {}).get("data") or []) if isinstance(pools, dict) else []:
            a = p.get("attributes") or {}
            base = (((p.get("relationships") or {}).get("base_token") or {}).get("data") or {}).get("id") or ""
            if not base.endswith(ca) or not a.get("address"):
                continue
            liq = _num(a.get("reserve_in_usd")) or 0.0
            if liq > best_liq:
                best, best_liq = a["address"], liq
        if not best or not re.fullmatch(r"[1-9A-HJ-NP-Za-km-z]{32,44}", best):
            return {}
        d = get_json(GT_OHLCV % best)
        out = {}
        rows = (((d or {}).get("data") or {}).get("attributes") or {}).get("ohlcv_list") or [] if isinstance(d, dict) else []
        for row in rows:
            if not isinstance(row, (list, tuple)) or len(row) < 5:
                continue
            v, ts = _num(row[4]), _num(row[0])
            if v is not None and v > 0 and ts is not None and ts > 0:
                # L1: the candle starts at 00:00 UTC and its close is the end of that day, the same moment as
                # CoinGecko's next daily point (00:00 UTC at the start of the next day).
                out[_day(int(ts)) + 1] = v
        return out
    return dict(_cached("ccat", fetch) or {})


def ccat_pool_price():
    """H2: live $CCAT price from its most liquid GeckoTerminal pool (base_token_price_usd). None if unavailable."""
    def fetch():
        ca = official_ca()
        pools = get_json(GT_POOLS % ca)
        best, best_liq = None, -1.0
        for p in ((pools or {}).get("data") or []) if isinstance(pools, dict) else []:
            a = p.get("attributes") or {}
            base = (((p.get("relationships") or {}).get("base_token") or {}).get("data") or {}).get("id") or ""
            if not base.endswith(ca):
                continue
            price = _num(a.get("base_token_price_usd"))
            liq = _num(a.get("reserve_in_usd")) or 0.0
            if price is not None and price > 0 and liq > best_liq:
                best, best_liq = price, liq
        return {"price": best} if best else {}
    got = _cached("ccat_price", fetch) or {}
    return got.get("price")


# ---------------- portfolio ----------------
def _is_ccat(name):
    key = re.sub(r"[^a-z0-9]", "", str(name or "").lower())
    return key in ("ccat", "costcocat", "costcopussycat")


def saved_holdings(uid):
    """Read-only copy of the coins saved with /myholdings. Returns list of dicts, or raises on a store error."""
    import my_holdings_tg as MH
    rows = MH._user_rows(uid)
    out = []
    for r in rows if isinstance(rows, list) else []:
        if not isinstance(r, dict):
            continue
        amt = _num(r.get("amount"))
        if amt is None or amt <= 0:
            continue
        out.append({"id": str(r.get("id") or ""), "symbol": str(r.get("symbol") or r.get("id") or "coin").upper()[:12],
                    "amount": amt, "ccat": False, "name": str(r.get("name") or "")[:40]})
    return out[:MAX_COINS]


def resolve_typed(pairs):
    """[(amount, name)] -> (coins, unknown names)."""
    import my_holdings_tg as MH
    coins, unknown = [], []
    for amt, name in pairs:
        if _is_ccat(name):
            coins.append({"id": "ccat", "symbol": "CCAT", "amount": amt, "ccat": True})
            continue
        c = MH.resolve_coin(name)
        if not c:
            unknown.append(name[:20])
            continue
        coins.append({"id": c["id"], "symbol": str(c.get("symbol") or name).upper()[:12], "amount": amt, "ccat": False,
                      "name": str(c.get("name") or "")[:40]})
    merged = []
    for c in coins:   # same coin typed twice: add the amounts
        for m in merged:
            if m["id"] == c["id"]:
                m["amount"] += c["amount"]
                break
        else:
            merged.append(c)
    return merged, unknown


def price_portfolio(coins):
    """Adds live price, value and history to each coin. Returns dict with rows, total, missing."""
    import my_holdings_tg as MH
    ids = [c["id"] for c in coins if not c.get("ccat")]
    try:
        prices = MH.fetch_prices(ids) if ids else {}
    except Exception:  # noqa: BLE001
        prices = {}
    rows, missing = [], []
    ccat_hist = None
    for c in coins:
        row = dict(c)
        row["price_note"] = None
        if c.get("ccat"):
            row["name"] = "Costco Pussy Cat"
            live = ccat_pool_price()
            if live:
                row["price"] = live
            else:
                if ccat_hist is None:
                    ccat_hist = history_ccat()
                if ccat_hist:
                    last = max(ccat_hist)
                    row["price"] = ccat_hist[last]
                    if _day(CLOCK()) - last > STALE_DAYS:
                        row["price_note"] = "last trade price from %s" % fmt_day(last)
                    else:
                        row["price_note"] = "latest daily price, %s" % fmt_day(last)
                else:
                    row["price"] = None
            row["history"] = None   # loaded on demand for the replay (M2/L4)
        else:
            p = prices.get(c["id"]) if isinstance(prices, dict) else None
            row["price"] = _num(p) if p is not None else None
            row["history"] = None
        if row["price"] is None or row["price"] <= 0:
            missing.append(row["symbol"])
            row["value"] = None
        else:
            row["value"] = row["amount"] * row["price"]
        rows.append(row)
    total = sum(r["value"] for r in rows if r["value"] is not None)
    return {"rows": rows, "total": total, "missing": missing}


def load_histories(pf):
    """M2: retry coins whose history is missing or empty (a failed fetch is stored as {}).
    L4: reload every history when the last load is older than the cache TTL."""
    now = CLOCK()
    stale = pf.get("hist_t") is None or now - pf["hist_t"] >= _cache_ttl()
    for r in pf["rows"]:
        if r["value"] is None:
            continue
        if stale or not r.get("history"):
            got = history_ccat() if r.get("ccat") else history_cg(r["id"])
            if got or not r.get("history"):
                r["history"] = got   # a failed reload keeps the history already loaded
    pf["hist_t"] = now
    return pf


def allocation(pf):
    rows = [r for r in pf["rows"] if r["value"] is not None]
    total = pf["total"]
    out = []
    for r in sorted(rows, key=lambda r: -r["value"]):
        out.append((r["symbol"], r["value"], (r["value"] / total * 100.0) if total > 0 else 0.0))
    return out


def spread_label(alloc):
    if not alloc:
        return "unavailable"
    top = alloc[0][2]
    if len(alloc) == 1:
        return "one coin only: everything depends on %s" % alloc[0][0]
    if top >= 70:
        return "very concentrated: %s is %.0f%% of the value" % (alloc[0][0], top)
    if top >= 40:
        return "somewhat concentrated: %s is %.0f%% of the value" % (alloc[0][0], top)
    return "spread out: the biggest coin, %s, is %.0f%% of the value" % (alloc[0][0], top)


def drop_scenario(total, pct):
    loss = total * pct / 100.0
    left = total - loss
    need = (pct / (100.0 - pct) * 100.0) if pct < 100 else None
    return {"pct": pct, "loss": loss, "left": left, "need_pct": need}


def zero_scenarios(pf):
    total = pf["total"]
    out = []
    for sym, val, share in allocation(pf):
        out.append((sym, val, share, total - val))
    return out


def history_replay(pf):
    """Replay the last HISTORY_DAYS days with today's amounts. Returns dict or None when not enough data."""
    rows = [r for r in pf["rows"] if r["value"] is not None]
    cands = [r for r in rows if r.get("history") and len(r["history"]) >= 8]
    newest = max((max(r["history"]) for r in cands), default=None)
    # A coin whose prices stopped more than STALE_DAYS ago (for example a pool with no recent trades) would cut the
    # replay short for every coin, so it is left out and named instead.
    if newest is None:
        return None
    fresh = [r for r in cands if newest - max(r["history"]) <= STALE_DAYS]
    last_day = newest
    first_day = last_day - HISTORY_DAYS
    # M3: a coin whose history starts well after the window start would shorten the replay for every coin.
    full = [r for r in fresh if min(r["history"]) <= first_day + STALE_DAYS]
    used = full
    if not used and fresh:
        # Nothing covers the window (e.g. only a young coin): use what there is; the screen shows the real start date.
        used = fresh
    skipped = [r["symbol"] for r in rows if r not in used]
    days = sorted(set(d for r in used for d in r["history"] if first_day <= d <= last_day))
    if len(days) < 8:
        return None
    series = []
    filled = {id(r): None for r in used}
    for d in days:
        v = 0.0
        ok = True
        for r in used:
            p = r["history"].get(d, filled[id(r)])
            if p is None:
                ok = False
                break
            filled[id(r)] = p
            v += r["amount"] * p
        if ok and v > 0:
            series.append((d, v))
    if len(series) < 8:
        return None
    peak, peak_day = series[0][1], series[0][0]
    mdd, mdd_from, mdd_to = 0.0, series[0][0], series[0][0]
    worst_day, worst_day_pct = None, 0.0
    for i, (d, v) in enumerate(series):
        if v > peak:
            peak, peak_day = v, d
        dd = (peak - v) / peak * 100.0
        if dd > mdd:
            mdd, mdd_from, mdd_to = dd, peak_day, d
        if i > 0:
            prev = series[i - 1][1]
            ch = (v - prev) / prev * 100.0
            if ch < worst_day_pct:
                worst_day_pct, worst_day = ch, d
    biggest = max(used, key=lambda r: r["value"])
    bh = sorted((d, p) for d, p in biggest["history"].items() if first_day <= d <= last_day)
    bpeak, bdd = None, 0.0
    for _d, p in bh:
        bpeak = p if bpeak is None or p > bpeak else bpeak
        bdd = max(bdd, (bpeak - p) / bpeak * 100.0)
    start, end = series[0][1], series[-1][1]
    return {"days": len(series), "span": series[-1][0] - series[0][0], "mdd": mdd, "mdd_from": mdd_from,
            "mdd_to": mdd_to, "worst_day": worst_day, "worst_day_pct": worst_day_pct,
            "biggest": biggest["symbol"], "biggest_dd": bdd, "change_pct": (end - start) / start * 100.0,
            "used": [r["symbol"] for r in used], "skipped": skipped,
            "covered_value": sum(r["value"] for r in used), "total": pf["total"],
            "end_day": series[-1][0], "start_day": series[0][0]}


# ---------------- quiz ----------------
QUIZ = [
    ("If crypto fell 50% tomorrow, would you still have money for rent, food and bills?",
     [("Yes, I have an emergency fund", 0), ("Some, but it would be tight", 1), ("No", 2)]),
    ("Is any of the money in crypto borrowed (credit card, loan, money from family)?",
     [("No", 0), ("A small part", 1), ("Yes, a lot of it", 2)]),
    ("How much of your crypto is in one coin?",
     [("Less than 40%", 0), ("40% to 70%", 1), ("More than 70%", 2)]),
    ("When might you need this money?",
     [("Not for years", 0), ("Within a year", 1), ("Within a few months", 2)]),
    ("If your portfolio fell 50%, what would you most likely do?",
     [("Stick to my plan", 0), ("Feel stressed but wait", 1), ("Sell everything in a panic", 2)]),
]


def quiz_result(answers, top_share=None):
    score = sum(QUIZ[i][1][a][1] for i, a in enumerate(answers) if 0 <= a < len(QUIZ[i][1]))
    tips = []
    if answers[0] >= 1:
        tips.append("Keep an emergency fund outside crypto, so a crash never forces you to sell.")
    if answers[1] >= 1:
        tips.append("Borrowed money plus crypto price swings is the riskiest mix. Paying debt down lowers the pressure.")
    if answers[2] >= 1 or (top_share is not None and top_share >= 70):
        tips.append("A big share in one coin means one bad event can hit most of your money. Spreading out lowers that.")
    if answers[3] >= 1:
        tips.append("Money you need soon is the most exposed to a sudden drop.")
    if answers[4] >= 1:
        tips.append("Decide your plan before a crash, while you are calm. Panic selling often locks in the loss.")
    if score <= 2:
        label = "Lower risk: your answers show a solid cushion and a calm plan."
    elif score <= 5:
        label = "Medium risk: a few things could hurt if prices fall hard."
    else:
        label = "Higher risk: several answers point to real pressure if prices fall."
    return score, label, tips


# ---------------- formatting ----------------
def fmt_usd(x):
    if x is None:
        return "unavailable"
    if abs(x) >= 1 or x == 0:
        return "$%s" % format(x, ",.2f")
    return "$%.6f" % x


def fmt_amt(x):
    if x is None:
        return "?"
    if x >= 1000:
        return format(x, ",.2f").rstrip("0").rstrip(".")
    return ("%.6f" % x).rstrip("0").rstrip(".")


def fmt_day(d):
    return time.strftime("%b %d", time.gmtime(d * 86400))


def _btn(text, data):
    return {"text": text, "callback_data": CALLBACK_PREFIX + data}


def _clean_sym(s):
    return re.sub(r"[^\w.$\-]", "", str(s or ""))[:12] or "coin"


# ---------------- screens ----------------
def home_screen(has_saved=None):
    lines = [ICON + " Portfolio Stress Test", "",
             "See how your coins would hold up if prices fall, before it happens.", "",
             "\u2022 What if everything drops 20%, 30% or 50%",
             "\u2022 What if one coin goes to zero",
             "\u2022 How far your mix fell in the past 90 days",
             "\u2022 A quick 5-question risk check", ""]
    if has_saved:
        lines.append("Use the coins you saved with /myholdings, or type a list.")
    else:
        lines.append("Type a list like: 2 SOL, 0.1 BTC, 5000000 CCAT")
    lines += ["", "Only coin names and amounts. Never a seed phrase or private key.", "", FOOTER]
    rows = []
    if has_saved:
        rows.append([_btn("\U0001F4E6 Use my saved holdings", "saved")])
    rows.append([_btn("\u2328\uFE0F Type a list of coins", "type")])
    rows.append([_btn("\u2753 How it works", "how")])
    return "\n".join(lines), {"inline_keyboard": rows}


def how_screen():
    text = "\n".join([
        ICON + " How it works", "",
        "\u2022 Prices are current prices from public sources. $CCAT uses its official pool price; other coins use "
        "CoinGecko. If only an older $CCAT price is available, its date is shown.",
        "\u2022 \"What if\" drops assume every coin falls by the same percent. Real crashes are uneven.",
        "\u2022 \"Past 90 days\" replays daily prices with the amounts you hold today.",
        "\u2022 Getting back: after a 50% fall you need a 100% rise to get back to where you started.",
        "", "Nothing is saved or changed. Your saved /myholdings list is only read.", "", FOOTER])
    return text, {"inline_keyboard": [[_btn("\u2B05\uFE0F Back", "home")]]}


def type_screen():
    text = "\n".join([ICON + " Type your coins", "",
                      "Send a list like:", "2 SOL, 0.1 BTC, 500 USDC, 5000000 CCAT", "",
                      "Up to %d coins. Only names and amounts, never a seed phrase." % MAX_COINS, "", FOOTER])
    return text, {"inline_keyboard": [[_btn("\u2B05\uFE0F Back", "home")]]}


def menu_kb(extra=None):
    rows = [[_btn("\U0001F4C9 What if prices drop?", "drop"), _btn("\U0001F480 One coin to zero", "zero")],
            [_btn("\U0001F4C6 Past 90 days", "hist"), _btn("\U0001F9E0 Risk check", "quiz")],
            [_btn("\U0001F501 New list", "type"), _btn("\U0001F3E0 Start", "home")]]
    return {"inline_keyboard": rows}


def no_price_kb():
    """L3: when no coin has a price, only offer a new list or start."""
    return {"inline_keyboard": [[_btn("\U0001F501 New list", "type"), _btn("\U0001F3E0 Start", "home")]]}


def _label(r):
    """M5: 'SOL (Solana)' so a wrong coin match is easy to spot."""
    sym = _clean_sym(r["symbol"])
    name = re.sub(r"[^\w .\-]", "", str(r.get("name") or "")).strip()
    if name and name.lower() != sym.lower():
        return "%s (%s)" % (sym, name[:28])
    return sym


def overview_screen(pf, source, unknown=()):
    alloc = allocation(pf)
    lines = [ICON + " Your portfolio" + (" (saved holdings)" if source == "saved" else ""), ""]
    if not alloc:
        lines += ["\u26A0\uFE0F I couldn't get live prices for these coins right now. Please try again in a few minutes."]
    else:
        stale = [r for r in pf["rows"] if r["value"] is not None and r.get("price_note")]
        lines.append(("Total value: %s" if stale else "Total live value: %s") % fmt_usd(pf["total"]))
        lines.append("")
        for r in sorted([r for r in pf["rows"] if r["value"] is not None], key=lambda r: -r["value"]):
            share = r["value"] / pf["total"] * 100.0 if pf["total"] > 0 else 0.0
            lines.append("\u2022 %s %s: %s (%.0f%%)%s" % (fmt_amt(r["amount"]), _label(r), fmt_usd(r["value"]), share,
                                                     " (%s)" % r["price_note"] if r.get("price_note") else ""))
        for r in stale:
            lines.append("\u26A0\uFE0F %s: %s, not a live price. The total uses that price." % (_clean_sym(r["symbol"]), r["price_note"]))
        lines += ["", "Spread: " + spread_label(alloc)]
    if pf["missing"]:
        lines.append("\u26A0\uFE0F Price unavailable, left out: " + ", ".join(_clean_sym(s) for s in pf["missing"]))
    if unknown:
        lines.append("\u26A0\uFE0F Not recognised, left out: " + ", ".join(re.sub(r"[^\w .\-]", "", u) for u in unknown))
    if alloc:
        lines += ["", "Pick a test below."]
    lines += ["", FOOTER]
    return "\n".join(lines), (menu_kb() if alloc else no_price_kb())


def drop_menu_screen():
    text = "\n".join([ICON + " What if prices drop?", "", "Pick how far every coin falls.", "", FOOTER])
    kb = {"inline_keyboard": [[_btn("\u221220%", "d20"), _btn("\u221230%", "d30"), _btn("\u221250%", "d50")],
                              [_btn("\u2B05\uFE0F Back", "menu")]]}
    return text, kb


def drop_screen(pf, pct):
    s = drop_scenario(pf["total"], pct)
    lines = [ICON + " What if every coin falls %d%%?" % pct, "",
             "Today: %s" % fmt_usd(pf["total"]),
             "Loss: \u2212%s" % fmt_usd(s["loss"]),
             "Left: %s" % fmt_usd(s["left"]), "",
             "To get back to today's value, what is left would need to rise about %.0f%%." % s["need_pct"], ""]
    alloc = allocation(pf)
    if alloc:
        lines.append("Biggest hit in dollars: %s, \u2212%s" % (_clean_sym(alloc[0][0]), fmt_usd(alloc[0][1] * pct / 100.0)))
    lines += ["", "Assumes every coin falls by the same percent.", "", FOOTER]
    kb = {"inline_keyboard": [[_btn("\u221220%", "d20"), _btn("\u221230%", "d30"), _btn("\u221250%", "d50")],
                              [_btn("\u2B05\uFE0F Back", "menu")]]}
    return "\n".join(lines), kb


def zero_screen(pf):
    lines = [ICON + " What if one coin goes to zero?", "", "Today: %s" % fmt_usd(pf["total"]), ""]
    for sym, val, share, left in zero_scenarios(pf):
        lines.append("\u2022 %s goes to 0: lose %s (%.0f%%), %s left" % (_clean_sym(sym), fmt_usd(val), share, fmt_usd(left)))
    alloc = allocation(pf)
    if alloc and len(alloc) > 1 and alloc[0][2] >= 50:
        lines += ["", "\u26A0\uFE0F %s is %.0f%% of your portfolio, so losing it would take most of the value."
                  % (_clean_sym(alloc[0][0]), alloc[0][2])]
    lines += ["", FOOTER]
    return "\n".join(lines), {"inline_keyboard": [[_btn("\u2B05\uFE0F Back", "menu")]]}


def hist_screen(pf, h):
    lines = [ICON + " Past %d days, with today's amounts" % HISTORY_DAYS, ""]
    if not h:
        lines += ["\u26A0\uFE0F Not enough price history is available right now for these coins."]
    else:
        lines += ["Days replayed: %d" % h["days"],
                  "\u2022 Worst fall from a high: \u2212%.1f%% (%s to %s)" % (h["mdd"], fmt_day(h["mdd_from"]), fmt_day(h["mdd_to"])),
                  "\u2022 Change over the period: %+.1f%%" % h["change_pct"]]
        if h["worst_day"] is not None:
            lines.append("\u2022 Worst single day: %+.1f%% (%s)" % (h["worst_day_pct"], fmt_day(h["worst_day"])))
        lines.append("\u2022 %s on its own: worst fall \u2212%.1f%%" % (_clean_sym(h["biggest"]), h["biggest_dd"]))
        if h.get("start_day") is not None:
            lines.insert(2, "Replayed from %s to %s" % (fmt_day(h["start_day"]), fmt_day(h["end_day"])))
        if h["mdd"] > 0 and h.get("covered_value"):
            lines += ["", "The same fall today would be about \u2212%s." % fmt_usd(h["covered_value"] * h["mdd"] / 100.0)]
            if h["skipped"]:
                lines.append("Based on %s of your %s (left out: %s)." % (
                    fmt_usd(h["covered_value"]), fmt_usd(h["total"]), ", ".join(_clean_sym(x) for x in h["skipped"])))
        if h["skipped"]:
            lines.append("\u26A0\uFE0F Price history missing, out of date or too short, left out: "
                         + ", ".join(_clean_sym(s) for s in h["skipped"]))
        end_day = h.get("end_day")
        today = _day(CLOCK())
        if end_day is not None and today - end_day > STALE_DAYS:
            lines.append("⚠️ The latest daily price available is from %s, so this replay ends there." % fmt_day(end_day))
        lines += ["", "Past moves do not predict future ones. A bigger fall is always possible."]
    lines += ["", FOOTER]
    return "\n".join(lines), {"inline_keyboard": [[_btn("\u2B05\uFE0F Back", "menu")]]}


def quiz_screen(n):
    q, opts = QUIZ[n]
    letters = "ABCD"
    lines = ["\U0001F9E0 Risk check \u00B7 question %d of %d" % (n + 1, len(QUIZ)), "", q, ""]
    rows = []
    for i, (label, _s) in enumerate(opts):
        lines.append("%s) %s" % (letters[i], label))
        rows.append([_btn("%s) %s" % (letters[i], label), "q%d%s" % (n + 1, letters[i].lower()))])
    rows.append([_btn("\u2B05\uFE0F Back", "qback" if n else "menu")])
    lines += ["", FOOTER]
    return "\n".join(lines), {"inline_keyboard": rows}


def quiz_result_screen(answers, top_share=None):
    score, label, tips = quiz_result(answers, top_share)
    lines = ["\U0001F9E0 Risk check result", "", label, "Score: %d of %d (lower is calmer)" % (score, 2 * len(QUIZ))]
    if top_share is not None:
        lines.append("Your biggest coin is %.0f%% of your portfolio." % top_share)
    if tips:
        lines += ["", "Habits that lower risk:"] + ["\u2022 " + t for t in tips]
    lines += ["", "Your answers are not saved.", "", FOOTER]
    kb = {"inline_keyboard": [[_btn("\U0001F501 Retake", "quiz")], [_btn("\u2B05\uFE0F Back", "menu")]]}
    return "\n".join(lines), kb


# ---------------- per-user state ----------------
def _sweep():
    now = CLOCK()
    with _LOCK:
        for k in [k for k, v in _STATE.items() if now - v["t"] > STATE_TTL]:
            _STATE.pop(k, None)


def state(uid):
    _sweep()
    with _LOCK:
        s = _STATE.get(int(uid))
        return {k: (list(v) if isinstance(v, list) else v) for k, v in s.items()} if s else \
            {"screen": "home", "coins": None, "source": None, "unknown": [], "quiz": [], "pf": None}


def set_state(uid, **kw):
    with _LOCK:
        s = _STATE.setdefault(int(uid), {"screen": "home", "coins": None, "source": None, "unknown": [],
                                         "quiz": [], "pf": None})
        s.update(kw)
        s["t"] = CLOCK()
        if len(_STATE) > 5000:
            for k in sorted(_STATE, key=lambda k: _STATE[k]["t"])[:2500]:
                _STATE.pop(k, None)


def _wait(uid):
    try:
        import dm_waiting
        dm_waiting.set_waiting(uid, KEY, 600)
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("stress test wait failed: %s\n" % type(e).__name__)


def _has_saved(uid):
    try:
        return bool(saved_holdings(uid))
    except Exception:  # noqa: BLE001
        return False


# ---------------- handlers ----------------
def _cooldown(B, msg, uid):
    try:
        cd = float(cfg().get("user_cooldown_seconds", 10))
    except (TypeError, ValueError):
        cd = 10.0
    try:
        if B.is_privileged(msg):
            return False
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("stress test privilege check failed: %s\n" % type(e).__name__)
    return COOL.hit("u:%s" % uid, cd)


def run(B, msg, rest, private):
    frm = msg.get("from") or {}
    if not allowed(B, frm):
        return False
    rest = (rest or "").strip()
    if rest and _pasted_secret(rest):
        return run_secret_refusal(B, msg, private)
    if not private:
        markup = {"inline_keyboard": [[{"text": ICON + " Open Portfolio Stress Test", "url": deep_link()}]]}
        GB.send(B, msg, ICON + " Tap below to open the Portfolio Stress Test in a private chat with me.",
                False, "command:/stresstest:group", markup=markup)
        return True
    uid = frm.get("id")
    if not uid:
        return False
    chat_id = (msg.get("chat") or {}).get("id") or uid
    if not rest:
        set_state(uid, screen="home")
        text, kb = home_screen(_has_saved(uid))
        B.send(text, "private:/stresstest", chat_id=chat_id, reply_markup=kb)
        _wait(uid)
        return True
    if rest.lower() in ("saved", "my holdings", "holdings"):
        return _start(B, msg, uid, chat_id, ("saved",))
    pairs = parse_list(rest)
    if pairs is None:
        B.send(ICON + " Please send a list like: 2 SOL, 0.1 BTC, 5000000 CCAT\n\nOr tap a button below. /cancel to stop.",
               "private:/stresstest:bad", chat_id=chat_id, reply_markup=home_screen(_has_saved(uid))[1])
        _wait(uid)
        return True
    return _start(B, msg, uid, chat_id, ("typed", pairs))


def _start(B, msg, uid, chat_id, job):
    if _cooldown(B, msg, uid):
        B.send("One moment, please. Try again in a few seconds.", "private:/stresstest:cooldown", chat_id=chat_id)
        _wait(uid)
        return True
    if not JOBS.try_start(_work, (B, uid, chat_id, job), sync=SYNC):
        B.send(ICON + " The stress test is busy right now. Please try again in a minute.", "private:/stresstest:busy",
               chat_id=chat_id)
        _wait(uid)
    return True


def _work(B, uid, chat_id, job):
    try:
        if job[0] == "saved":
            try:
                coins = saved_holdings(uid)
            except Exception:  # noqa: BLE001
                B.send("\u26A0\uFE0F I couldn't read your saved holdings right now. You can type a list instead.",
                       "private:/stresstest:store_error", chat_id=chat_id, reply_markup=type_screen()[1])
                _wait(uid)
                return
            if not coins:
                set_state(uid, screen="type")
                B.send(ICON + " You have no saved holdings yet. Save some with /myholdings, or type a list like: "
                       "2 SOL, 0.1 BTC", "private:/stresstest:no_saved", chat_id=chat_id, reply_markup=type_screen()[1])
                _wait(uid)
                return
            unknown = []
            source = "saved"
        else:
            coins, unknown = resolve_typed(job[1])
            source = "typed"
            if not coins:
                set_state(uid, screen="type")
                B.send(ICON + " I couldn't recognise those coin names. Try symbols like SOL, BTC, ETH, USDC or CCAT.",
                       "private:/stresstest:unknown", chat_id=chat_id, reply_markup=type_screen()[1])
                _wait(uid)
                return
        pf = price_portfolio(coins)
        set_state(uid, screen="menu", coins=coins, source=source, unknown=unknown, pf=pf, quiz=[])
        text, kb = overview_screen(pf, source, unknown)
    except Exception as e:  # noqa: BLE001
        B.log("stress_test_error", error=type(e).__name__)
        text, kb = "\u26A0\uFE0F Something went wrong running the stress test. Please try again in a minute.", home_screen()[1]
    B.send(text, "private:/stresstest:overview", chat_id=chat_id, reply_markup=kb)
    B.log("stress_test_done", kind=job[0])
    _wait(uid)


def _hist_work(B, uid, chat_id, message_id):
    st = state(uid)
    pf = st.get("pf")
    try:
        h = history_replay(load_histories(pf)) if pf else None
        text, kb = hist_screen(pf or {"total": 0}, h)
    except Exception as e:  # noqa: BLE001
        B.log("stress_test_history_error", error=type(e).__name__)
        text, kb = "\u26A0\uFE0F I couldn't load price history right now. Please try again in a few minutes.", menu_kb()
    _edit(B, chat_id, message_id, text, kb)
    _wait(uid)


def _answer_cb(B, cb, text=None):
    try:
        p = {"callback_query_id": cb.get("id")}
        if text:
            p["text"] = text
        B.act("answerCallbackQuery", "stress_test_tap", **p)
    except Exception:  # noqa: BLE001
        sys.stderr.write("stress test: could not answer tap\n")


def _edit(B, chat_id, mid, text, markup):
    if chat_id and mid:
        try:
            res = B.act("editMessageText", "stress_test_screen", chat_id=chat_id, message_id=mid, text=text,
                        reply_markup=markup)
            if res and res.get("ok"):
                return
            if "not modified" in str((res or {}).get("description") or "").lower():
                return
        except Exception as e:  # noqa: BLE001
            sys.stderr.write("stress test edit failed: %s\n" % type(e).__name__)
    B.send(text, "private:stresstest:screen", chat_id=chat_id, reply_markup=markup)


def _show(B, cb, text, markup):
    msg = cb.get("message") or {}
    _edit(B, (msg.get("chat") or {}).get("id"), msg.get("message_id"), text, markup)


def _too_fast(uid):
    now = CLOCK()
    last = _TAP.get(uid, 0)
    _TAP[uid] = now
    if len(_TAP) > 5000:
        _TAP.clear()
    return now - last < 0.6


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
        _answer_cb(B, cb, "The Portfolio Stress Test is switched off right now.")
        return True
    msg = cb.get("message") or {}
    if (msg.get("chat") or {}).get("type") != "private":
        try:
            B.act("answerCallbackQuery", "stress_test_open_private", callback_query_id=cb.get("id"), url=deep_link())
        except Exception:  # noqa: BLE001
            sys.stderr.write("stress test: could not answer tap\n")
        return True
    if _too_fast(uid):
        _answer_cb(B, cb)
        return True
    _answer_cb(B, cb)
    chat_id = (msg.get("chat") or {}).get("id") or uid
    mid = msg.get("message_id")
    action = m.group(1)
    st = state(uid)
    pf = st.get("pf")
    needs_pf = action in ("menu", "drop", "d20", "d30", "d50", "zero", "hist")
    if needs_pf and not pf:
        _show(B, cb, *home_screen(_has_saved(uid)))
        _wait(uid)
        return True
    if action in ("drop", "d20", "d30", "d50", "zero", "hist") and not allocation(pf):
        _show(B, cb, *overview_screen(pf, st.get("source"), st.get("unknown") or []))
        return True
    if action in ("home", "again"):
        _show(B, cb, *home_screen(_has_saved(uid)))
    elif action == "how":
        _show(B, cb, *how_screen())
    elif action == "type":
        set_state(uid, screen="type")
        _show(B, cb, *type_screen())
        _wait(uid)
    elif action == "saved":
        if not JOBS.try_start(_work, (B, uid, chat_id, ("saved",)), sync=SYNC):
            B.send(ICON + " The stress test is busy right now. Please try again in a minute.",
                   "private:/stresstest:busy", chat_id=chat_id)
    elif action == "menu":
        _show(B, cb, *overview_screen(pf, st.get("source"), st.get("unknown") or []))
    elif action == "drop":
        _show(B, cb, *drop_menu_screen())
    elif action in ("d20", "d30", "d50"):
        _show(B, cb, *drop_screen(pf, int(action[1:])))
    elif action == "zero":
        _show(B, cb, *zero_screen(pf))
    elif action == "hist":
        _show(B, cb, ICON + " Loading the past %d days of prices\u2026" % HISTORY_DAYS, {"inline_keyboard": []})
        if not JOBS.try_start(_hist_work, (B, uid, chat_id, mid), sync=SYNC):
            _edit(B, chat_id, mid, ICON + " The stress test is busy right now. Please try again in a minute.", menu_kb())
    elif action == "quiz":
        set_state(uid, quiz=[])
        _show(B, cb, *quiz_screen(0))
    elif action == "qback":
        q = list(st.get("quiz") or [])
        if q:
            q.pop()
        set_state(uid, quiz=q)
        _show(B, cb, *quiz_screen(len(q)))
    elif action.startswith("q") and len(action) == 3:
        n = int(action[1]) - 1
        a = "abcd".index(action[2])
        q = list(st.get("quiz") or [])
        if n != len(q) or a >= len(QUIZ[n][1]):
            _show(B, cb, *quiz_screen(min(len(q), len(QUIZ) - 1)) if len(q) < len(QUIZ) else quiz_result_screen(q))
            return True
        q.append(a)
        set_state(uid, quiz=q)
        if len(q) < len(QUIZ):
            _show(B, cb, *quiz_screen(len(q)))
        else:
            top = None
            if pf:
                alloc = allocation(pf)
                top = alloc[0][2] if alloc else None
            _show(B, cb, *quiz_result_screen(q, top))
            set_state(uid, quiz=[])
    return True
