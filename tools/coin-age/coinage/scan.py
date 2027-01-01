"""Coin Age Check scanner (read-only).

Given a Solana token mint, a pool address, a $TICKER, or a DexScreener / Solscan / pump.fun / Birdeye link,
answers "is this coin brand new, or has it been around?"

Steps:
1. Resolve the mint (Jupiter search for a $TICKER; a pool address is mapped to its coin with DexScreener).
2. Jupiter lite-api search: createdAt, firstPool (id + createdAt), graduatedAt, graduatedPool, launchpad.
3. Cross-check: RugCheck detectedAt (+ launchpad name); GeckoTerminal token pools pool_created_at (oldest pool
   and main pool); DexScreener token pairs pairCreatedAt (oldest pair and main pair).
4. Coin creation time = Jupiter createdAt, unless a pool / pair / first-pool time is more than
   INDEX_SLACK_S earlier (Jupiter's createdAt is its own listing time for older coins such as BONK, JUP and WIF,
   which were listed on Jun 7 2024). Then the earliest pool time is used and the reply says so.
   If Jupiter has no createdAt, the oldest pool time is used and the reply says it is the pool age.
5. Show creation time in PT, age in plain words, launchpad, time from creation to graduation, and whether the
   main pool is newer than the coin (the coin moved to a new pool).

Sources (free, public): Solana RPC (Pocket, PublicNode, mainnet-beta), Jupiter lite, RugCheck, GeckoTerminal,
DexScreener. Descriptive only: age is not safety. Never says old means safe or new means bad.
"""
import datetime
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from zoneinfo import ZoneInfo

from . import net
from .addresses import is_solana_address

SYSTEM = "11111111111111111111111111111111"
WSOL = "So11111111111111111111111111111111111111112"
USDC = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
USDT = "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB"
QUOTES = {WSOL, USDC, USDT}
DEX_PROGRAMS = {
    "pAMMBay6oceH9fJKBRHGP5D4bD4sWpmSwMn52FMfXEA", "6EF8rrecthR5Dkzon8Nwu78hRvfCKubJ14M5uBEwF6P",
    "675kPX9MHTjS2zt1qfr1NYHuzeLXfQM9H24wFSUt1Mp8", "CPMMoo8L3F4NbTegBCKVNunggL7H1ZpdTHKxQB5qKP1C",
    "CAMMCzo5YL8w4VFF8KVHrK22GGUsp5VTaW7grrKgrWqK", "LanMV9sAd7wArD4vJFi2qDdfnVhFxYSUg6eADduJ3uj",
    "LBUZKhRxPF3XUpBCjp4YzTKgLccjZhTSDM9YuVaPwxo", "Eo7WjKq67rjJQSZxS6z3YkapzY3eMj6Xy8X5EQVn5UaB",
    "cpamdpZCGKUy5JxQXB4dcpGPiikHawvSWAd6mEn1sGG", "dbcij3LWUppWqq96dh6gJWwBifmcGfLSB5D4DuSMaqN",
    "whirLbMiicVdio4qvUfM5KAg6Ct8VwpYzGff3uctyCc",
}
CURVE_DEXES = ("pumpfun", "pump-fun", "meteoradbc", "meteora-dbc", "launchlab", "raydium-launchlab", "bags-fm")
PT = ZoneInfo("America/Los_Angeles")

HOUR = 3600.0
DAY = 86400.0
BRAND_NEW_S = HOUR          # under 1 hour = BRAND NEW
NEW_S = DAY                 # under 1 day = NEW
RECENT_S = 30 * DAY         # under 30 days = RECENT; 30 days or more = OLDER COIN
INDEX_SLACK_S = DAY         # a pool earlier than Jupiter createdAt by more than this = createdAt is a listing time
POOL_TOLERANCE_S = 600.0    # pool times this close to creation count as "opened with the coin"
NEWER_POOL_S = 300.0        # main pool opened more than 5 minutes after creation = coin moved to a new pool
EARLIEST_OK = 1577836800.0  # Jan 1 2020: earlier timestamps are treated as bad data
FUTURE_SLACK_S = 600.0
CACHE_TTL_S = 90

LAUNCHPADS = {
    "pump.fun": "pump.fun", "pumpfun": "pump.fun", "pump_fun": "pump.fun",
    "met-dbc": "Meteora Dynamic Bonding Curve", "meteora": "Meteora", "meteora_dbc": "Meteora Dynamic Bonding Curve",
    "letsbonk.fun": "LetsBonk.fun", "letsbonk": "LetsBonk.fun", "bonk": "LetsBonk.fun",
    "raydium-launchlab": "Raydium LaunchLab", "launchlab": "Raydium LaunchLab", "raydium_launchlab": "Raydium LaunchLab",
    "stonkfun": "stonkfun", "orynth": "orynth", "swarms.world": "swarms.world", "bags": "Bags", "bags.fm": "Bags",
    "moonshot": "Moonshot", "believe": "Believe", "boop": "boop", "jup-studio": "Jupiter Studio",
}

_cache = {}
_cache_lock = threading.Lock()


class NotToken(Exception):
    def __init__(self, kind):
        super().__init__(kind)
        self.kind = kind


class TickerProblem(Exception):
    def __init__(self, kind, ticker, options=None):
        super().__init__(kind)
        self.kind = kind
        self.ticker = ticker
        self.options = options or []


def _f(v):
    try:
        if v is None or isinstance(v, bool):
            return None
        x = float(v)
        return x if x == x and x not in (float("inf"), float("-inf")) else None
    except (TypeError, ValueError):
        return None


def parse_time(v, now=None):
    """ISO-8601 string or epoch (s or ms) -> epoch seconds, or None. Bad / future / pre-2020 values -> None."""
    if v is None or v == "" or isinstance(v, bool):
        return None
    ts = None
    if isinstance(v, (int, float)):
        x = float(v)
        ts = x / 1000.0 if x > 1e11 else x
    else:
        s = str(v).strip()
        if s.isdigit():
            return parse_time(int(s), now)
        try:
            d = datetime.datetime.fromisoformat(s.replace("Z", "+00:00"))
            if d.tzinfo is None:
                d = d.replace(tzinfo=datetime.timezone.utc)
            ts = d.timestamp()
        except (ValueError, OverflowError, OSError):
            return None
    if ts != ts or ts < EARLIEST_OK:
        return None
    if now is not None and ts > now + FUTURE_SLACK_S:
        return None
    return ts


def fmt_pt(ts, with_year=True):
    if ts is None:
        return "unknown"
    d = datetime.datetime.fromtimestamp(ts, PT)
    out = d.strftime("%b ") + str(d.day)
    if with_year:
        out += d.strftime(", %Y")
    return out + d.strftime(", %I:%M %p PT").replace(", 0", ", ")


def plain_age(seconds):
    """Age in plain words: 'under 1 minute', 'about 12 minutes', 'about 3 hours', 'about 5 days',
    'about 3 weeks', 'about 7 months', 'about 2.5 years'."""
    s = max(0.0, float(seconds or 0))
    if s < 60:
        return "under 1 minute"
    if s < HOUR:
        n = int(s // 60)
        return "about %d %s" % (n, "minute" if n == 1 else "minutes")
    if s < DAY:
        n = int(s // HOUR)
        return "about %d %s" % (n, "hour" if n == 1 else "hours")
    if s < 14 * DAY:
        n = int(s // DAY)
        return "about %d %s" % (n, "day" if n == 1 else "days")
    if s < 60 * DAY:
        n = int(s // (7 * DAY))
        return "about %d weeks" % n
    if s < 365 * DAY:
        n = max(2, int(round(s / (30.44 * DAY))))
        return "about %d months" % n
    y = s / (365.25 * DAY)
    txt = ("%.1f" % y).rstrip("0").rstrip(".")
    return "about %s %s" % (txt, "year" if txt == "1" else "years")


def plain_gap(seconds):
    """A time gap in plain words (for 'graduated X after launch')."""
    s = max(0.0, float(seconds or 0))
    if s < 60:
        return "under a minute"
    return plain_age(s).replace("about ", "")


def short_addr_fallback(value):
    value = str(value or "")
    if len(value) < 12:
        return value or "unknown"
    return "%s\u2026%s" % (value[:4], value[-4:])


def clean_text(s, limit=60):
    """Sanitize hostile metadata text: drop control / invisible chars, neutralise @ and links, truncate."""
    import re
    s = str(s or "")
    s = "".join(ch for ch in s if ch.isprintable() and ch not in "\u200b\u200c\u200d\u2060\ufeff")
    s = s.replace("@", "(at)").replace("http://", "hxxp://").replace("https://", "hxxps://")
    s = re.sub(r"\s+", " ", s).strip()
    if len(s) > limit:
        s = s[:limit - 1] + "\u2026"
    return s


def launchpad_name(jup_lp, rug_lp):
    if isinstance(rug_lp, dict) and rug_lp.get("name"):
        n = clean_text(rug_lp.get("name"), 30)
        return LAUNCHPADS.get(n.lower(), n)
    for v in (jup_lp, rug_lp if isinstance(rug_lp, str) else None):
        if v and isinstance(v, str) and v.lower() not in ("unknown", "none"):
            return LAUNCHPADS.get(v.lower(), clean_text(v, 30))
    return None


# ---------------------------------------------------------------- network helpers

def _rpc_each(method, params, rpc_transport, accept):
    if rpc_transport is not None:
        return rpc_transport(method, params)
    last = None
    fallback = None
    for url in net.rpc_endpoints():
        try:
            res = net.rpc_request(url, method, params, retries=1)
        except net.RpcError as e:
            last = e
            continue
        if accept(res):
            return res
        if fallback is None:
            fallback = res
    if fallback is not None:
        return fallback
    raise last if last else net.RpcError("All RPC endpoints failed")


def accounts(addrs, rpc_transport=None, encoding="jsonParsed"):
    """getMultipleAccounts for up to 100 addresses. Returns a list aligned with addrs (None = missing)."""
    if not addrs:
        return []
    res = _rpc_each("getMultipleAccounts", [list(addrs), {"encoding": encoding}], rpc_transport, lambda r: True)
    vals = res.get("value") if isinstance(res, dict) else None
    if not isinstance(vals, list):
        raise net.RpcError("getMultipleAccounts returned no value")
    return [v if isinstance(v, dict) else None for v in vals] + [None] * (len(addrs) - len(vals))


def account_info(addr, rpc_transport=None):
    return accounts([addr], rpc_transport)[0]


def kind_of(v):
    """mint | token_account | pool | wallet | program | missing."""
    if not v:
        return "missing"
    owner = v.get("owner")
    data = v.get("data")
    if isinstance(data, dict):
        t = (data.get("parsed") or {}).get("type")
        if t == "mint":
            return "mint"
        if t == "account":
            return "token_account"
    if owner in DEX_PROGRAMS:
        return "pool"
    if v.get("executable"):
        return "program"
    if owner == SYSTEM:
        return "wallet"
    return "program"


def _get(url, transport, tries=3):
    for i in range(tries):
        try:
            return net.http_get_json(url, transport)
        except Exception:  # noqa: BLE001 - a missing optional source is handled by the caller
            if transport is not None or i == tries - 1:
                return None
            time.sleep(0.6 * (i + 1))
    return None


def fetch_sources(mint, get_transport=None):
    urls = {
        "jup": "https://lite-api.jup.ag/tokens/v2/search?query=" + mint,
        "rug": "https://api.rugcheck.xyz/v1/tokens/" + mint + "/report",
        "gecko": "https://api.geckoterminal.com/api/v2/networks/solana/tokens/" + mint + "/pools",
        "dex": "https://api.dexscreener.com/token-pairs/v1/solana/" + mint,
    }
    with ThreadPoolExecutor(4) as ex:
        futs = {k: ex.submit(_get, u, get_transport) for k, u in urls.items()}
        return {k: f.result() for k, f in futs.items()}


def lookup_pair(addr, get_transport=None):
    d = _get("https://api.dexscreener.com/latest/dex/pairs/solana/" + addr, get_transport)
    if not isinstance(d, dict):
        return None
    pairs = d.get("pairs") or ([d["pair"]] if d.get("pair") else [])
    for p in pairs:
        if isinstance(p, dict) and p.get("pairAddress") == addr:
            return p
    for p in pairs:
        if isinstance(p, dict):
            return p
    return None


def coin_from_pair(p):
    base = (p.get("baseToken") or {}).get("address")
    quote = (p.get("quoteToken") or {}).get("address")
    if base in QUOTES and quote and is_solana_address(quote) and quote not in QUOTES:
        return quote
    if base and is_solana_address(base):
        return base
    if quote and is_solana_address(quote):
        return quote
    return None


def resolve_ticker(ticker, get_transport=None):
    import urllib.parse
    j = _get("https://lite-api.jup.ag/tokens/v2/search?query=" + urllib.parse.quote(ticker), get_transport)
    if not isinstance(j, list):
        raise TickerProblem("lookup_failed", ticker)
    same = [t for t in j if isinstance(t, dict) and str(t.get("symbol") or "").lstrip("$").lower() == ticker.lower()
            and is_solana_address(str(t.get("id") or ""))]
    if not same:
        raise TickerProblem("not_found", ticker)
    same.sort(key=lambda t: _f(t.get("liquidity")) or 0.0, reverse=True)
    verified = [t for t in same if t.get("isVerified") or "verified" in (t.get("tags") or [])]
    if len(same) == 1:
        return same[0]["id"]
    if len(verified) == 1 and verified[0] is same[0]:
        return verified[0]["id"]
    second = _f(same[1].get("liquidity")) or 0.0
    top = _f(same[0].get("liquidity")) or 0.0
    if top >= 10000 and top >= 20 * max(second, 1.0):
        return same[0]["id"]
    raise TickerProblem("ambiguous", ticker, [(t["id"], str(t.get("symbol") or ""), _f(t.get("liquidity")))
                                              for t in same[:4]])


# ---------------------------------------------------------------- pool lists

def _liq(p):
    return _f((p.get("liquidity") or {}).get("usd")) or 0.0


def dex_pools(dex, mint, now):
    """DexScreener pairs that trade this mint: [{address, dex, created, liq, base}]."""
    rows = dex if isinstance(dex, list) else ((dex or {}).get("pairs") if isinstance(dex, dict) else None) or []
    out = []
    for p in rows:
        if not isinstance(p, dict) or p.get("chainId") not in (None, "solana"):
            continue
        b = (p.get("baseToken") or {}).get("address")
        q = (p.get("quoteToken") or {}).get("address")
        if mint not in (b, q):
            continue
        a = p.get("pairAddress")
        if not a or not is_solana_address(a):
            continue
        out.append({"address": a, "dex": p.get("dexId"), "created": parse_time(p.get("pairCreatedAt"), now),
                    "liq": _liq(p), "base": b == mint,
                    "symbol": (p.get("baseToken") if b == mint else p.get("quoteToken") or {}).get("symbol")})
    return out


def gecko_pools(gp, mint, now):
    """GeckoTerminal token pools: [{address, dex, created, liq, base}]."""
    out = []
    for p in (gp or {}).get("data") or [] if isinstance(gp, dict) else []:
        if not isinstance(p, dict):
            continue
        at = p.get("attributes") or {}
        a = at.get("address")
        if not a or not is_solana_address(a):
            continue
        rel = p.get("relationships") or {}
        bt = ((rel.get("base_token") or {}).get("data") or {}).get("id") or ""
        qt = ((rel.get("quote_token") or {}).get("data") or {}).get("id") or ""
        if not (bt.endswith(mint) or qt.endswith(mint)):
            continue
        out.append({"address": a, "dex": ((rel.get("dex") or {}).get("data") or {}).get("id"),
                    "created": parse_time(at.get("pool_created_at"), now),
                    "liq": _f(at.get("reserve_in_usd")) or 0.0, "base": bt.endswith(mint),
                    "symbol": None})
    return out


def pick_main(pools):
    """Main pool: pools where the coin is the base token first, most liquidity first; curve pools last."""
    if not pools:
        return None
    base = [p for p in pools if p.get("base")] or list(pools)
    amm = [p for p in base if p.get("dex") not in CURVE_DEXES]
    curve = [p for p in base if p.get("dex") in CURVE_DEXES]
    ordered = sorted(amm, key=lambda p: p["liq"], reverse=True) + sorted(curve, key=lambda p: p["liq"], reverse=True)
    return ordered[0] if ordered else None


# ---------------------------------------------------------------- analysis

def tier_for(age_s):
    if age_s < BRAND_NEW_S:
        return "brand_new"
    if age_s < NEW_S:
        return "new"
    if age_s < RECENT_S:
        return "recent"
    return "older"


def analyze(mint, src, now):
    """Build the age report from the fetched sources."""
    jlist = src.get("jup") if isinstance(src.get("jup"), list) else []
    jup = next((t for t in jlist if isinstance(t, dict) and t.get("id") == mint), None)
    rug = src.get("rug") if isinstance(src.get("rug"), dict) else {}
    dp = dex_pools(src.get("dex"), mint, now)
    gp = gecko_pools(src.get("gecko"), mint, now)
    jup = jup or {}

    jup_created = parse_time(jup.get("createdAt"), now)
    fp = jup.get("firstPool") if isinstance(jup.get("firstPool"), dict) else {}
    first_pool = parse_time(fp.get("createdAt"), now)
    graduated = parse_time(jup.get("graduatedAt"), now)
    rug_detected = parse_time(rug.get("detectedAt"), now)

    dex_dated = [p for p in dp if p["created"] is not None]
    gt_dated = [p for p in gp if p["created"] is not None]
    dex_oldest = min(dex_dated, key=lambda p: p["created"]) if dex_dated else None
    gt_oldest = min(gt_dated, key=lambda p: p["created"]) if gt_dated else None

    symbol = jup.get("symbol") or next((p.get("symbol") for p in dp if p.get("symbol")), None)
    name = jup.get("name")
    launchpad = launchpad_name(jup.get("launchpad"), rug.get("launchpad"))

    pool_times = []   # (time, label)
    if first_pool is not None:
        pool_times.append((first_pool, "Jupiter first pool"))
    if gt_oldest is not None:
        pool_times.append((gt_oldest["created"], "GeckoTerminal oldest pool"))
    if dex_oldest is not None:
        pool_times.append((dex_oldest["created"], "DexScreener oldest pair"))
    earliest_pool = min(pool_times, key=lambda x: x[0]) if pool_times else None

    created, basis, notes = None, None, []
    if jup_created is not None:
        created, basis = jup_created, "jupiter_created"
        if earliest_pool is not None and earliest_pool[0] < jup_created - INDEX_SLACK_S:
            created, basis = earliest_pool[0], "earliest_pool"
            notes.append("jupiter_created_is_listing")
    elif earliest_pool is not None:
        created, basis = earliest_pool[0], "pool_age"
    elif rug_detected is not None:
        created, basis = rug_detected, "rugcheck_detected"

    # Cross-check: sources that disagree with the chosen creation time by more than a day.
    checks = []
    for label, t in (("Jupiter createdAt", jup_created), ("Jupiter first pool", first_pool),
                     ("GeckoTerminal oldest pool", gt_oldest["created"] if gt_oldest else None),
                     ("DexScreener oldest pair", dex_oldest["created"] if dex_oldest else None),
                     ("RugCheck first detected", rug_detected)):
        if t is not None:
            checks.append({"label": label, "ts": t})
    disagree = []
    if created is not None:
        for c in checks:
            if c["ts"] < created - POOL_TOLERANCE_S:
                disagree.append(c["label"] + " is earlier")

    main = pick_main(dp) or pick_main(gp)
    main_created = main["created"] if main else None
    if main is not None and main_created is None:
        other = next((p for p in gp + dp if p["address"] == main["address"] and p["created"] is not None), None)
        main_created = other["created"] if other else None
    main_newer = None
    if created is not None and main_created is not None:
        main_newer = main_created > created + NEWER_POOL_S

    grad_after = None
    grad_note = None
    if graduated is not None and created is not None:
        if graduated + POOL_TOLERANCE_S < created:
            grad_note = "graduation_before_creation"
        else:
            grad_after = max(0.0, graduated - created)

    if created is None:
        verdict = "unknown"
    else:
        verdict = tier_for(max(0.0, now - created))

    sources = {"jupiter": bool(jup), "rugcheck": bool(rug), "geckoterminal": bool(gp), "dexscreener": bool(dp)}
    return {
        "symbol": clean_text(symbol, 16) if symbol else None, "name": clean_text(name, 40) if name else None,
        "created": created, "basis": basis, "age_s": (max(0.0, now - created) if created is not None else None),
        "jup_created": jup_created, "first_pool": first_pool, "first_pool_id": fp.get("id"),
        "gt_oldest": gt_oldest["created"] if gt_oldest else None,
        "gt_oldest_pool": gt_oldest["address"] if gt_oldest else None,
        "gt_oldest_dex": gt_oldest["dex"] if gt_oldest else None,
        "dex_oldest": dex_oldest["created"] if dex_oldest else None,
        "dex_oldest_pair": dex_oldest["address"] if dex_oldest else None,
        "rug_detected": rug_detected, "launchpad": launchpad,
        "graduated": graduated, "graduated_pool": jup.get("graduatedPool"), "grad_after_s": grad_after,
        "grad_note": grad_note,
        "main_pool": main["address"] if main else None, "main_dex": main.get("dex") if main else None,
        "main_created": main_created, "main_liq": main.get("liq") if main else None, "main_newer": main_newer,
        "main_on_curve": bool(main and main.get("dex") in CURVE_DEXES),
        "pools_seen": len({p["address"] for p in dp + gp}),
        "checks": checks, "disagree": disagree, "notes": notes, "sources": sources,
        "holders": jup.get("holderCount") if isinstance(jup.get("holderCount"), int) else None,
        "verdict": verdict,
    }


def scan_token(addr, hint=None, rpc_transport=None, get_transport=None, now=None, use_cache=True, ticker=None):
    t0 = time.time()
    now = now or t0
    if ticker:
        addr = resolve_ticker(ticker, get_transport)
    info = account_info(addr, rpc_transport)
    kind = kind_of(info)
    mint, pasted = addr, None

    def as_pool():
        nonlocal mint, pasted
        p = lookup_pair(addr, get_transport)
        coin = coin_from_pair(p) if p else None
        if not coin:
            raise NotToken("pool_unresolved")
        mint = coin
        pasted = p.get("pairAddress") or addr

    if kind in ("pool", "program"):
        try:
            as_pool()
        except NotToken:
            if kind == "program":
                raise NotToken("program") from None
            raise
    elif kind == "token_account":
        raise NotToken("token_account")
    elif kind == "wallet":
        raise NotToken("wallet")
    elif kind == "missing":
        try:
            as_pool()
        except NotToken:
            raise NotToken("missing") from None
    if mint in QUOTES and mint != WSOL:
        raise NotToken("quote")
    if mint != addr or kind != "mint":
        info = account_info(mint, rpc_transport)
        kind = kind_of(info)
        if kind != "mint":
            raise NotToken("missing" if kind == "missing" else kind)

    live = get_transport is None and rpc_transport is None
    if use_cache and live:
        with _cache_lock:
            hit = _cache.get(mint)
        if hit and time.time() - hit[0] < CACHE_TTL_S:
            rep = dict(hit[1])
            rep.update({"cached": True, "input": addr, "pasted_pair": pasted, "ticker": ticker})
            return rep

    src = fetch_sources(mint, get_transport)
    if not any(src.get(k) for k in ("gecko", "dex", "jup", "rug")):
        raise RuntimeError("all data sources failed")
    rep = analyze(mint, src, now)
    rep.update({
        "mint": mint, "input": addr, "pasted_pair": pasted, "ticker": ticker,
        "now": now, "elapsed_s": time.time() - t0, "cached": False,
    })
    if use_cache and live and rep.get("verdict") != "unknown":
        with _cache_lock:
            _cache[mint] = (time.time(), dict(rep))
            if len(_cache) > 500:
                for k in sorted(_cache, key=lambda k: _cache[k][0])[:250]:
                    _cache.pop(k, None)
    return rep
