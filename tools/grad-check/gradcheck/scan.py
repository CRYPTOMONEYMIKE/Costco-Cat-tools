"""Graduation Health Check scanner (read-only).

Given a Solana token mint (or a pool address / link), works out where a launchpad coin is in its life:

- STILL ON THE CURVE: not graduated yet, and how far along the bonding curve it is.
- GRADUATED: how long the curve took to fill (under 90 seconds = "bundle-style" on pump.fun), how long ago it
  graduated, and how the price and liquidity look now compared with the coin's OWN price right after graduation
  (GeckoTerminal OHLCV of the migrated pool), not a fixed dollar value.

Sources (free, public): Solana RPC (is this a mint?), GeckoTerminal token info (launchpad_details) and pool
OHLCV, Jupiter lite token search (launchpad, graduatedAt, createdAt, holders), DexScreener (pairs, liquidity,
market cap), RugCheck (launchpad, LP locked, creator balance). Helius and Birdeye are not used.
"""
import datetime
import threading
import time
from concurrent.futures import ThreadPoolExecutor

from . import net
from .addresses import is_solana_address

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

LAUNCHPAD_NAMES = {
    "pump.fun": "pump.fun", "pump_fun": "pump.fun", "pumpfun": "pump.fun", "pump": "pump.fun",
    "met-dbc": "Meteora Dynamic Bonding Curve", "meteora-dbc": "Meteora Dynamic Bonding Curve",
    "meteoradbc": "Meteora Dynamic Bonding Curve", "dynamic_bonding_curve": "Meteora Dynamic Bonding Curve",
    "letsbonk.fun": "LetsBonk.fun", "bonk": "LetsBonk.fun", "raydium_launchlab": "Raydium LaunchLab",
    "launchlab": "Raydium LaunchLab", "believe": "Believe", "moonshot": "Moonshot", "boop": "boop.fun",
    "bags": "Bags", "heaven": "Heaven", "sugar": "Sugar", "jup-studio": "Jupiter Studio",
}
PUMP = "pump.fun"

# Thresholds
BUNDLE_S = 90                 # pump.fun curve filled in under 90 s = bundle-style graduation
JUST_GRAD_S = 30 * 60         # graduated within the last 30 minutes
OLD_S = 7 * 86400             # graduated more than 7 days ago: judge on liquidity now, not "since graduation"
DUMP_PCT = -80.0              # down 80% or more from the graduation price = dumped
COOL_PCT = -50.0              # down 50% or more = cooling off
BUNDLE_DUMP_PCT = -50.0       # bundle-style graduation followed by a 50%+ drop = dumped
DEAD_LIQ_USD = 1000.0         # main pool liquidity under $1,000 = liquidity nearly gone
THIN_LIQ_USD = 5000.0         # under $5,000 = liquidity thinning
OLD_OK_LIQ_USD = 10000.0      # older graduated coin with at least $10,000 liquidity = holding up
CACHE_TTL_S = 180
TIME_BUDGET_S = 40

_cache = {}
_cache_lock = threading.Lock()


class NotToken(Exception):
    def __init__(self, kind):
        super().__init__(kind)
        self.kind = kind


def _f(v):
    try:
        if v is None or isinstance(v, bool):
            return None
        x = float(v)
        return x if x == x and x not in (float("inf"), float("-inf")) else None
    except (TypeError, ValueError):
        return None


def parse_time(v):
    """ISO-8601 string or epoch (s or ms) -> epoch seconds, or None."""
    if v is None or v == "":
        return None
    if isinstance(v, (int, float)):
        x = float(v)
        return x / 1000.0 if x > 1e11 else x
    s = str(v).strip()
    if s.isdigit():
        return parse_time(int(s))
    try:
        s2 = s.replace("Z", "+00:00")
        if "." in s2:
            head, rest = s2.split(".", 1)
            frac = ""
            i = 0
            while i < len(rest) and rest[i].isdigit():
                frac += rest[i]
                i += 1
            s2 = head + "." + (frac[:6] or "0") + rest[i:]
        d = datetime.datetime.fromisoformat(s2)
        if d.tzinfo is None:
            d = d.replace(tzinfo=datetime.timezone.utc)
        return d.timestamp()
    except ValueError:
        return None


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
        "gecko": "https://api.geckoterminal.com/api/v2/networks/solana/tokens/" + mint + "/info",
        "dex": "https://api.dexscreener.com/latest/dex/tokens/" + mint,
        "jup": "https://lite-api.jup.ag/tokens/v2/search?query=" + mint,
        "rug": "https://api.rugcheck.xyz/v1/tokens/" + mint + "/report",
    }
    with ThreadPoolExecutor(4) as ex:
        futs = {k: ex.submit(_get, u, get_transport) for k, u in urls.items()}
        return {k: f.result() for k, f in futs.items()}


def account_kind(addr, rpc_transport=None):
    res = net.try_endpoints("getAccountInfo", [addr, {"encoding": "jsonParsed"}], rpc_transport)
    v = (res or {}).get("value")
    if not v:
        return "missing", None
    owner = v.get("owner")
    data = v.get("data")
    if isinstance(data, dict):
        t = (data.get("parsed") or {}).get("type")
        if t == "mint":
            return "mint", owner
        if t == "account":
            return "token_account", owner
    if owner in DEX_PROGRAMS:
        return "pool", owner
    if owner == "11111111111111111111111111111111":
        return "wallet", owner
    return "program", owner


def resolve_pair(addr, get_transport=None):
    d = _get("https://api.dexscreener.com/latest/dex/pairs/solana/" + addr, get_transport)
    pairs = (d or {}).get("pairs") or ([d["pair"]] if isinstance(d, dict) and d.get("pair") else [])
    for p in pairs:
        base = (p.get("baseToken") or {}).get("address")
        quote = (p.get("quoteToken") or {}).get("address")
        if base in QUOTES and quote and is_solana_address(quote) and quote not in QUOTES:
            return quote, p.get("pairAddress")
        if base and is_solana_address(base):
            return base, p.get("pairAddress")
    return None, None


def _lp_name(raw):
    if not raw:
        return None
    k = str(raw).strip().lower()
    return LAUNCHPAD_NAMES.get(k, str(raw).strip()[:32].replace("@", ""))


def _pairs_for(dex, mint):
    out = []
    for p in (dex or {}).get("pairs") or []:
        if not isinstance(p, dict) or p.get("chainId") not in (None, "solana"):
            continue
        b = (p.get("baseToken") or {}).get("address")
        q = (p.get("quoteToken") or {}).get("address")
        if b == mint or q == mint:
            out.append(p)
    return out


def _liq(p):
    return _f((p.get("liquidity") or {}).get("usd")) or 0.0


def main_pool(pairs, mint, migrated=None):
    """The coin's real trading pool: the non-curve pool with the most liquidity (the migrated pool can be drained
    or a thin side pool, so it is only used for the graduation price history)."""
    real = [p for p in pairs if p.get("dexId") not in ("pumpfun", "meteoradbc", "launchlab")
            and (p.get("baseToken") or {}).get("address") == mint]
    if not real:
        real = [p for p in pairs if p.get("dexId") not in ("pumpfun", "meteoradbc", "launchlab")]
    return max(real, key=_liq) if real else None


def curve_pool(pairs):
    for p in pairs:
        if p.get("dexId") in ("pumpfun", "meteoradbc", "launchlab"):
            return p
    return None


def extract(mint, src, now):
    """Pull the facts we need out of the four sources."""
    gecko = ((src.get("gecko") or {}).get("data") or {}).get("attributes") if isinstance(src.get("gecko"), dict) else None
    gecko = gecko if isinstance(gecko, dict) else {}
    lp = gecko.get("launchpad_details") if isinstance(gecko.get("launchpad_details"), dict) else None
    jlist = src.get("jup") if isinstance(src.get("jup"), list) else []
    jup = next((t for t in jlist if isinstance(t, dict) and t.get("id") == mint), None) or {}
    rug = src.get("rug") if isinstance(src.get("rug"), dict) else {}
    pairs = _pairs_for(src.get("dex") if isinstance(src.get("dex"), dict) else {}, mint)

    launchpad = _lp_name(jup.get("launchpad"))
    if not launchpad and isinstance(rug.get("launchpad"), dict):
        launchpad = _lp_name(rug["launchpad"].get("platform") or rug["launchpad"].get("name"))
    dexids = {p.get("dexId") for p in pairs}
    if not launchpad and lp is not None:
        launchpad = PUMP if ("pumpfun" in dexids or "pumpswap" in dexids or mint.endswith("pump")) else "a launchpad"
    named_launchpad = bool(launchpad)
    if not launchpad and ("pumpfun" in dexids or mint.endswith("pump")):
        launchpad = PUMP
    if not launchpad and "meteoradbc" in dexids:
        launchpad = LAUNCHPAD_NAMES["met-dbc"]
    if not launchpad and mint.endswith("bonk"):
        launchpad = LAUNCHPAD_NAMES["bonk"]

    completed_at = parse_time((lp or {}).get("completed_at")) or parse_time(jup.get("graduatedAt"))
    migrated = (lp or {}).get("migrated_destination_pool_address") or jup.get("graduatedPool")
    if migrated and not is_solana_address(str(migrated)):
        migrated = None
    gecko_done = (lp or {}).get("completed")
    has_amm = any(d not in ("pumpfun", "meteoradbc", "launchlab", None) for d in dexids)
    on_curve_dex = bool(dexids & {"pumpfun", "meteoradbc", "launchlab"})

    graduated = None
    if completed_at or migrated or gecko_done is True:
        graduated = True
    elif gecko_done is False:
        # GeckoTerminal sometimes says completed=false for older coins that did graduate (seen Dec 25 2026).
        graduated = bool(launchpad and has_amm and not on_curve_dex and jup.get("launchpad"))
        if not graduated and launchpad and has_amm and not on_curve_dex:
            graduated = True
    elif launchpad:
        if on_curve_dex and not has_amm:
            graduated = False
        elif has_amm and not on_curve_dex:
            graduated = True
        elif on_curve_dex and has_amm:
            graduated = True

    created = parse_time(jup.get("createdAt")) or parse_time((jup.get("firstPool") or {}).get("createdAt"))
    cp = curve_pool(pairs)
    if created is None and cp is not None:
        created = parse_time(cp.get("pairCreatedAt"))
    if created is None:
        created = parse_time(rug.get("detectedAt"))

    pct = _f((lp or {}).get("graduation_percentage"))
    if pct is not None:
        pct = max(0.0, min(100.0, pct))

    mp = main_pool(pairs, mint, migrated)
    price_now = _f((mp or {}).get("priceUsd"))
    mcap = _f((mp or {}).get("marketCap")) or _f((mp or {}).get("fdv")) or _f(jup.get("mcap"))
    liq = _liq(mp) if mp else None
    if liq is None and graduated is False and cp is not None:
        liq = _liq(cp) or None
    if graduated is False and cp is not None:
        price_now = _f(cp.get("priceUsd")) or price_now
        mcap = _f(cp.get("marketCap")) or _f(jup.get("mcap")) or mcap
    holders = jup.get("holderCount") or ((gecko.get("holders") or {}).get("count")) or rug.get("totalHolders")
    dev_pct = _f(gecko.get("developer_holding_percentage"))
    if dev_pct is None:
        dev_pct = _f((jup.get("audit") or {}).get("devBalancePercentage"))
    lp_locked = None
    if mp is not None:
        for m in rug.get("markets") or []:
            if m.get("pubkey") == mp.get("pairAddress"):
                lp_locked = _f((m.get("lp") or {}).get("lpLockedPct"))
                break
    symbol = (gecko.get("symbol") or jup.get("symbol") or ((rug.get("tokenMeta") or {}).get("symbol"))
              or (((mp or cp or {}).get("baseToken") or {}).get("symbol")) or "?")
    return {
        "launchpad": launchpad, "graduated": graduated, "completed_at": completed_at, "migrated": migrated,
        "created": created, "curve_pct": pct, "pairs": pairs, "main": mp, "curve_pair": cp,
        "price_now": price_now, "mcap": mcap, "liquidity_usd": liq, "holders": holders, "dev_pct": dev_pct,
        "lp_locked_pct": lp_locked, "symbol": str(symbol)[:16].replace("@", ""),
        "price_change": (mp or cp or {}).get("priceChange") or {},
        "sources": {"geckoterminal": bool(gecko), "dexscreener": bool(pairs), "jupiter": bool(jup),
                    "rugcheck": bool(rug)},
        "gecko_completed": gecko_done, "named_launchpad": named_launchpad,
    }


def graduation_price(pool, grad_ts, now, get_transport=None):
    """Price of the migrated pool right after graduation, plus the highest price since. Returns dict or None."""
    if not pool or not grad_ts:
        return None
    age = now - grad_ts
    if age <= 15 * 3600:
        tf, agg, step = "minute", 1, 60
    elif age <= 40 * 86400:
        tf, agg, step = "hour", 1, 3600
    else:
        tf, agg, step = "day", 1, 86400
    url = ("https://api.geckoterminal.com/api/v2/networks/solana/pools/%s/ohlcv/%s?aggregate=%d&limit=1000"
           "&currency=usd" % (pool, tf, agg))
    d = _get(url, get_transport, tries=2)
    rows = (((d or {}).get("data") or {}).get("attributes") or {}).get("ohlcv_list") or []
    candles = sorted([r for r in rows if isinstance(r, list) and len(r) >= 5 and _f(r[0]) is not None],
                     key=lambda r: r[0])
    if not candles:
        return None
    start = grad_ts - (grad_ts % step)
    at = [c for c in candles if c[0] >= start]
    if not at or candles[0][0] > start + step:
        # The candle list does not reach back to graduation.
        return {"covered": False, "timeframe": tf}
    first = at[0]
    grad_price = _f(first[1]) or _f(first[4])
    # The opening print of the graduation candle can be a stray tiny trade (seen Dec 25 2026: open 50x below
    # the close). If the open is far below the candle's close, use the close as the graduation price.
    fc = _f(first[4])
    if grad_price and fc and grad_price < fc / 3:
        grad_price = fc
    after = [c for c in candles if c[0] >= first[0]]
    peak = max((_f(c[2]) or 0) for c in after) if after else None
    # Price about 30 minutes after graduation (only meaningful with minute candles).
    p30 = None
    if tf == "minute":
        c30 = [c for c in after if c[0] <= grad_ts + 1800]
        if c30 and now - grad_ts >= 1800:
            p30 = _f(c30[-1][4])
    return {"covered": True, "timeframe": tf, "grad_price": grad_price, "peak": peak or None,
            "price_30m": p30, "last_close": _f(candles[-1][4]), "candles": len(candles),
            "first_candle": candles[0][0]}


def judge(f, gp, now):
    """Decide the verdict from the extracted facts. Returns dict with verdict and reasons."""
    out = {"bundle_style": False, "fill_s": None, "since_grad_s": None, "change_pct": None,
           "peak_change_pct": None, "change_30m_pct": None, "old": False, "reasons": []}
    if not f["launchpad"] and f["graduated"] is None:
        out["verdict"] = "not_launchpad"
        return out
    if f["graduated"] and not f["completed_at"] and not f.get("named_launchpad") and f["gecko_completed"] is not True:
        # Only the mint suffix / a PumpSwap pool suggests pump.fun, and no source records a graduation.
        # Seen Dec 25 2026: brand-new fake PumpSwap pools holding the dev's tokens and no liquidity.
        out["verdict"] = "unknown"
        out["reasons"].append("unconfirmed_graduation")
        return out
    if f["graduated"] is None and not f["sources"]["geckoterminal"] and not f["sources"]["jupiter"]:
        out["verdict"] = "unknown"
        return out
    if f["graduated"] is False or (f["graduated"] is None and f["launchpad"]):
        out["verdict"] = "curve"
        if f["created"]:
            out["age_s"] = max(0, now - f["created"])
        return out
    if f["graduated"] is None:
        out["verdict"] = "not_launchpad"
        return out

    g = f["completed_at"]
    if g:
        out["since_grad_s"] = max(0, now - g)
        if f["created"] and g >= f["created"]:
            out["fill_s"] = g - f["created"]
    if out["fill_s"] is not None and f["launchpad"] == PUMP and out["fill_s"] < BUNDLE_S:
        out["bundle_style"] = True
    price_now = f["price_now"]
    if gp and gp.get("covered") and gp.get("grad_price") and price_now:
        base = gp["grad_price"]
        out["change_pct"] = (price_now / base - 1) * 100
        if gp.get("peak"):
            out["peak_change_pct"] = (gp["peak"] / base - 1) * 100
        if gp.get("price_30m"):
            out["change_30m_pct"] = (gp["price_30m"] / base - 1) * 100
    since = out["since_grad_s"]
    liq = f["liquidity_usd"]
    ch = out["change_pct"]
    old = since is not None and since > OLD_S
    out["old"] = old
    dead = liq is not None and liq < DEAD_LIQ_USD
    if dead or (ch is not None and abs(ch) > 100000):
        # A drained pool's price is not meaningful (tiny trades can print absurd prices).
        ch = None
        out["change_pct"] = None
        out["peak_change_pct"] = None
        out["change_30m_pct"] = None
    thin = liq is not None and liq < THIN_LIQ_USD

    if old:
        if dead:
            out["verdict"] = "dumped"
            out["reasons"].append("old_dead")
        elif liq is not None and liq >= OLD_OK_LIQ_USD:
            out["verdict"] = "holding"
        elif liq is None and ch is not None and ch <= DUMP_PCT:
            out["verdict"] = "dumped"
        else:
            out["verdict"] = "cooling"
        return out
    if dead:
        out["verdict"] = "dumped"
        out["reasons"].append("dead")
        return out
    if ch is not None and ch <= DUMP_PCT:
        out["verdict"] = "dumped"
        out["reasons"].append("price")
        return out
    if out["bundle_style"] and ch is not None and ch <= BUNDLE_DUMP_PCT:
        out["verdict"] = "dumped"
        out["reasons"].append("bundle")
        return out
    if (ch is not None and ch <= COOL_PCT) or thin:
        out["verdict"] = "cooling"
        return out
    if since is not None and since <= JUST_GRAD_S:
        out["verdict"] = "just_graduated"
        return out
    if ch is None and liq is None:
        out["verdict"] = "unknown"
        return out
    out["verdict"] = "holding"
    return out


def scan_token(addr, hint=None, rpc_transport=None, get_transport=None, now=None, use_cache=True):
    t0 = time.time()
    now = now or t0
    kind, _owner = account_kind(addr, rpc_transport)
    mint = addr
    if kind in ("pool",) or (kind == "program" and hint == "dexpair"):
        base, _pair = resolve_pair(addr, get_transport)
        if not base:
            raise NotToken("pool_unresolved")
        mint = base
    elif kind == "token_account":
        raise NotToken("token_account")
    elif kind == "wallet":
        raise NotToken("wallet")
    elif kind == "missing":
        raise NotToken("missing")
    elif kind == "program":
        raise NotToken("program")
    if use_cache and get_transport is None:
        with _cache_lock:
            hit = _cache.get(mint)
        if hit and time.time() - hit[0] < CACHE_TTL_S:
            rep = dict(hit[1])
            rep["cached"] = True
            return rep
    src = fetch_sources(mint, get_transport)
    if not any(src.get(k) for k in ("gecko", "dex", "jup", "rug")):
        raise RuntimeError("all data sources failed")
    f = extract(mint, src, now)
    if kind != "mint" and not f["pairs"] and not f["sources"]["jupiter"]:
        base, _pair = resolve_pair(addr, get_transport)
        if base and base != mint:
            mint = base
            src = fetch_sources(mint, get_transport)
            f = extract(mint, src, now)
    gp = None
    if f["graduated"] and f["completed_at"]:
        pool = ((f["main"] or {}).get("pairAddress")) or f["migrated"]
        if pool and now - f["completed_at"] <= OLD_S:
            gp = graduation_price(pool, f["completed_at"], now, get_transport)
        elif pool and f["main"] is None:
            pass
    j = judge(f, gp, now)
    rep = dict(f)
    rep.pop("pairs", None)
    rep.update(j)
    rep.update({"mint": mint, "input": addr, "grad_ohlcv": gp, "now": now, "elapsed_s": time.time() - t0,
                "other_pools": max(0, len(f["pairs"]) - 1), "cached": False})
    if use_cache and get_transport is None:
        with _cache_lock:
            _cache[mint] = (time.time(), dict(rep))
            if len(_cache) > 500:
                for k in sorted(_cache, key=lambda k: _cache[k][0])[:250]:
                    _cache.pop(k, None)
    return rep
