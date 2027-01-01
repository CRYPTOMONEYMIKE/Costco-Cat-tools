"""Pool Cash Check scanner (read-only).

Given a Solana token mint, a pool address, a $TICKER, or a DexScreener / Solscan / pump.fun link, answers
"how much real cash (SOL, USDC or the other quote token) is actually sitting in this coin's pool?"

A chart's "Liquidity $89,000" counts both sides of the pool: the coin itself plus the money. The money a seller
can actually get out is the quote side (SOL / USDC / other quote token) in the pool vaults.

Data (free, public only):
1. Pools: DexScreener token pairs (main pool = largest liquidity.usd where this mint is the base token, the same
   rule as /paircheck). If DexScreener has no pairs yet, GeckoTerminal token pools. RugCheck markets as a last
   resort (and for bonding-curve coins).
2. Vaults: token accounts owned by the pool (PumpSwap, Raydium CLMM, Meteora DLMM / DAMM, Orca) via
   getTokenAccountsByOwner for SPL Token and Token-2022, mainnet-beta first. Raydium AMM v4 / CPMM vaults are owned
   by a pool authority, so fall back to RugCheck markets[].liquidityA / liquidityB read with getMultipleAccounts.
3. Prices: Jupiter price/v3 for SOL and other quote tokens, USDC / USDT = $1, coin price from DexScreener /
   Jupiter / RugCheck.
4. Displayed liquidity: DexScreener main pool, DexScreener all pools, RugCheck totalMarketLiquidity, Jupiter
   liquidity, compared with the on-chain vault value. Vault balances win over any site.
5. Bonding curve: pump.fun curve accounts (owner 6EF8...) hold the SOL; the lamports above rent are the real SOL.

Helius and Birdeye are not needed. Information only.
"""
import re
import threading
import time
import urllib.parse
from concurrent.futures import ThreadPoolExecutor

from . import net
from .addresses import is_solana_address
from .ata import SPL_TOKEN_PROGRAM, TOKEN_2022_PROGRAM

SYSTEM = "11111111111111111111111111111111"
TOKEN_PROGRAMS = (SPL_TOKEN_PROGRAM, TOKEN_2022_PROGRAM)
WSOL = "So11111111111111111111111111111111111111112"
USDC = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
USDT = "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB"
STABLES = {USDC, USDT}
PUMP_CURVE_PROGRAM = "6EF8rrecthR5Dkzon8Nwu78hRvfCKubJ14M5uBEwF6P"
DEX_PROGRAMS = {
    "pAMMBay6oceH9fJKBRHGP5D4bD4sWpmSwMn52FMfXEA", PUMP_CURVE_PROGRAM,
    "675kPX9MHTjS2zt1qfr1NYHuzeLXfQM9H24wFSUt1Mp8", "CPMMoo8L3F4NbTegBCKVNunggL7H1ZpdTHKxQB5qKP1C",
    "CAMMCzo5YL8w4VFF8KVHrK22GGUsp5VTaW7grrKgrWqK", "LanMV9sAd7wArD4vJFi2qDdfnVhFxYSUg6eADduJ3uj",
    "LBUZKhRxPF3XUpBCjp4YzTKgLccjZhTSDM9YuVaPwxo", "Eo7WjKq67rjJQSZxS6z3YkapzY3eMj6Xy8X5EQVn5UaB",
    "cpamdpZCGKUy5JxQXB4dcpGPiikHawvSWAd6mEn1sGG", "dbcij3LWUppWqq96dh6gJWwBifmcGfLSB5D4DuSMaqN",
    "whirLbMiicVdio4qvUfM5KAg6Ct8VwpYzGff3uctyCc", "dPro1D5wiqnGMH8vMDG23jh35btTHoWdyqXjqkqxe8n",
}
CURVE_DEXES = {"pumpfun", "pump-fun", "pump_fun", "meteoradbc", "meteora-dbc", "launchlab", "raydium-launchlab",
               "meteora_dbc", "boop-fun", "moonshot"}
CURVE_MARKET_TYPES = {"pump_fun", "meteora_dbc", "launchlab", "raydium_launchlab"}
CACHE_TTL_S = 90

NONE_USD = 1000.0        # quote side under $1,000 = almost no cash
THIN_USD = 10000.0       # quote side under $10,000 = thin cash
LOW_SHARE = 0.30         # constant-product pool whose cash share is under 30% = most "liquidity" is the coin
SITE_OFF_RATIO = 5.0     # a displayed number 5x away from the vault value = that site is off
MAX_SIDE_POOLS = 4

KNOWN_QUOTES = {WSOL: "SOL", USDC: "USDC", USDT: "USDT"}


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


_cache = {}
_cache_lock = threading.Lock()


def _f(v):
    try:
        if v is None or isinstance(v, bool):
            return None
        x = float(v)
        return x if x == x and x not in (float("inf"), float("-inf")) else None
    except (TypeError, ValueError):
        return None


def short_addr_fallback(value):
    value = str(value or "")
    if len(value) < 12:
        return value or "unknown"
    return "%s\u2026%s" % (value[:4], value[-4:])


def clean_text(s, limit=60):
    """Sanitize hostile text: drop control / invisible chars, neutralise @ and links, truncate."""
    s = str(s or "")
    s = "".join(ch for ch in s if ch.isprintable() and ch not in "\u200b\u200c\u200d\u2060\ufeff")
    s = s.replace("@", "(at)").replace("http://", "hxxp://").replace("https://", "hxxps://")
    s = re.sub(r"\s+", " ", s).strip()
    if len(s) > limit:
        s = s[:limit - 1] + "\u2026"
    return s


# ---------------------------------------------------------------- RPC helpers

MAINNET = net.MAINNET_RPC


def _rpc_order(prefer_mainnet):
    eps = net.rpc_endpoints()
    if prefer_mainnet:
        return eps
    # account reads: Pocket first, then publicnode, then mainnet-beta (Batch 4 rule)
    pub = [u for u in eps if u != MAINNET and "helius" not in u]
    rest = [u for u in eps if u not in pub]
    return pub + rest


def rpc_call(method, params, rpc_transport=None, prefer_mainnet=False, accept=None):
    if rpc_transport is not None:
        return rpc_transport(method, params)
    last = None
    fallback = None
    for url in _rpc_order(prefer_mainnet):
        try:
            res = net.rpc_request(url, method, params, retries=1)
        except net.RpcError as e:
            last = e
            continue
        if accept is None or accept(res):
            return res
        if fallback is None:
            fallback = res
    if fallback is not None:
        return fallback
    raise last if last else net.RpcError("All RPC endpoints failed")


def account_info(addr, rpc_transport=None, encoding="jsonParsed"):
    res = rpc_call("getAccountInfo", [addr, {"encoding": encoding}], rpc_transport)
    v = res.get("value") if isinstance(res, dict) else None
    return v if isinstance(v, dict) else None


def account_kind(addr, rpc_transport=None):
    """Return (kind, info). kind: mint | token_account | pool | wallet | program | missing | rpc_failed."""
    try:
        v = account_info(addr, rpc_transport)
    except net.RpcError:
        return "rpc_failed", None
    if not v:
        return "missing", None
    owner = v.get("owner")
    data = v.get("data")
    if isinstance(data, dict):
        t = (data.get("parsed") or {}).get("type")
        if t == "mint":
            return "mint", v
        if t == "account":
            return "token_account", v
    if owner in DEX_PROGRAMS:
        return "pool", v
    if v.get("executable"):
        return "program", v
    if owner == SYSTEM:
        return "wallet", v
    return "program", v


def _parsed_token_account(v):
    """(mint, ui amount, owner) from a jsonParsed token account, or None."""
    if not isinstance(v, dict):
        return None
    data = v.get("data")
    if not isinstance(data, dict):
        return None
    parsed = data.get("parsed") or {}
    if parsed.get("type") != "account":
        return None
    info = parsed.get("info") or {}
    amt = _f((info.get("tokenAmount") or {}).get("uiAmountString"))
    if amt is None:
        amt = _f((info.get("tokenAmount") or {}).get("uiAmount")) or 0.0
    return info.get("mint"), amt, info.get("owner")


def pool_owned_vaults(pool, rpc_transport=None):
    """Token accounts owned by the pool address (SPL Token + Token-2022). Returns list or None if RPC failed."""
    out = []
    ok = False
    for prog in TOKEN_PROGRAMS:
        try:
            res = rpc_call("getTokenAccountsByOwner", [pool, {"programId": prog}, {"encoding": "jsonParsed"}],
                           rpc_transport, prefer_mainnet=True)
        except net.RpcError:
            continue
        ok = True
        for a in (res or {}).get("value") or []:
            p = _parsed_token_account((a or {}).get("account"))
            if p and p[0]:
                out.append({"address": a.get("pubkey"), "mint": p[0], "amount": p[1], "owner": p[2]})
    return out if ok else None


def read_vault_accounts(addrs, rpc_transport=None):
    addrs = [a for a in addrs if a and is_solana_address(a)]
    if not addrs:
        return []
    try:
        res = rpc_call("getMultipleAccounts", [addrs, {"encoding": "jsonParsed"}], rpc_transport)
    except net.RpcError:
        return None
    vals = (res or {}).get("value") or []
    out = []
    for addr, v in zip(addrs, vals, strict=False):
        p = _parsed_token_account(v)
        if p and p[0]:
            out.append({"address": addr, "mint": p[0], "amount": p[1], "owner": p[2]})
    return out


# ---------------------------------------------------------------- HTTP sources

def _get(url, transport, tries=2):
    for i in range(tries):
        try:
            return net.http_get_json(url, transport)
        except Exception:  # noqa: BLE001 - a missing optional source is handled by the caller
            if transport is not None or i == tries - 1:
                return None
            time.sleep(0.5 * (i + 1))
    return None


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
    if base in STABLES | {WSOL} and quote and is_solana_address(quote) and quote not in STABLES | {WSOL}:
        return quote
    if base and is_solana_address(base):
        return base
    if quote and is_solana_address(quote):
        return quote
    return None


def resolve_ticker(ticker, get_transport=None):
    j = _get("https://lite-api.jup.ag/tokens/v2/search?query=" + urllib.parse.quote(ticker), get_transport)
    if not isinstance(j, list):
        raise TickerProblem("lookup_failed", ticker)
    same = [t for t in j if isinstance(t, dict) and str(t.get("symbol") or "").lstrip("$").lower() == ticker.lower()
            and is_solana_address(str(t.get("id") or ""))]
    if not same:
        raise TickerProblem("not_found", ticker)
    same.sort(key=lambda t: _f(t.get("liquidity")) or 0.0, reverse=True)
    top = _f(same[0].get("liquidity")) or 0.0
    verified = [t for t in same if t.get("isVerified") or "verified" in (t.get("tags") or [])]
    if len(same) == 1:
        return same[0]["id"]
    if len(verified) == 1 and verified[0] is same[0]:
        return verified[0]["id"]
    second = _f(same[1].get("liquidity")) or 0.0
    if top >= 10000 and top >= 20 * max(second, 1.0):
        return same[0]["id"]
    raise TickerProblem("ambiguous", ticker, [(t["id"], str(t.get("symbol") or ""), _f(t.get("liquidity")))
                                              for t in same[:4]])


def fetch_sources(mint, get_transport=None):
    urls = {
        "rugcheck": "https://api.rugcheck.xyz/v1/tokens/" + mint + "/report",
        "jupiter": "https://lite-api.jup.ag/tokens/v2/search?query=" + mint,
        "dex": "https://api.dexscreener.com/latest/dex/tokens/" + mint,
        "gecko": "https://api.geckoterminal.com/api/v2/networks/solana/tokens/" + mint + "/pools?page=1",
        "sol": "https://lite-api.jup.ag/price/v3?ids=" + WSOL,
    }
    out = {}
    with ThreadPoolExecutor(max_workers=5) as ex:
        futs = {k: ex.submit(_get, u, get_transport) for k, u in urls.items()}
        for k, f in futs.items():
            try:
                out[k] = f.result()
            except Exception:  # noqa: BLE001
                out[k] = None
    return out


def jup_prices(mints, get_transport=None):
    mints = [m for m in dict.fromkeys(mints) if m and is_solana_address(m)]
    if not mints:
        return {}
    j = _get("https://lite-api.jup.ag/price/v3?ids=" + ",".join(mints[:20]), get_transport)
    out = {}
    if isinstance(j, dict):
        for m in mints:
            v = j.get(m)
            if isinstance(v, dict) and _f(v.get("usdPrice")):
                out[m] = _f(v.get("usdPrice"))
    return out


# ---------------------------------------------------------------- pool list

def _dex_name(dex_id, labels):
    d = str(dex_id or "").lower()
    labs = [str(x).upper() for x in (labels or [])]
    names = {"pumpswap": "PumpSwap", "pumpfun": "pump.fun bonding curve", "pump-fun": "pump.fun bonding curve",
             "raydium": "Raydium", "meteora": "Meteora", "orca": "Orca", "meteoradbc": "Meteora bonding curve",
             "launchlab": "LaunchLab bonding curve"}
    name = names.get(d, clean_text(dex_id or "unknown", 20) or "unknown")
    if labs:
        name += " " + "/".join(clean_text(x, 10) for x in labs[:2])
    return name


def is_concentrated(dex_id, labels):
    labs = {str(x).upper() for x in (labels or [])}
    d = str(dex_id or "").lower()
    if any(k in lab for lab in labs for k in ("CLMM", "DLMM", "WHIRLPOOL")) or "WP" in labs:
        return True
    return any(k in d for k in ("dlmm", "clmm", "whirlpool"))


def is_curve(dex_id, market_type=None):
    return str(dex_id or "").lower() in CURVE_DEXES or str(market_type or "").lower() in CURVE_MARKET_TYPES


def collect_pools(mint, src):
    """Normalised pool list. Each: address, dex, labels, liq_usd, base, quote, quote_symbol, price_usd, source."""
    pools = []
    seen = set()
    dex = src.get("dex")
    pairs = (dex or {}).get("pairs") if isinstance(dex, dict) else None
    for p in pairs or []:
        if not isinstance(p, dict) or p.get("chainId") not in (None, "solana"):
            continue
        addr = p.get("pairAddress")
        base = (p.get("baseToken") or {}).get("address")
        quote = (p.get("quoteToken") or {}).get("address")
        if not addr or mint not in (base, quote) or addr in seen:
            continue
        seen.add(addr)
        coin_is_base = base == mint
        other = quote if coin_is_base else base
        other_sym = ((p.get("quoteToken") if coin_is_base else p.get("baseToken")) or {}).get("symbol")
        px = _f(p.get("priceUsd")) if coin_is_base else None
        pools.append({"address": addr, "dex": p.get("dexId"), "labels": p.get("labels") or [],
                      "liq_usd": _f((p.get("liquidity") or {}).get("usd")), "base": base, "quote": other,
                      "quote_symbol": other_sym, "coin_is_base": coin_is_base, "price_usd": px,
                      "mcap": _f(p.get("marketCap")) or _f(p.get("fdv")),
                      "name": ((p.get("baseToken") if coin_is_base else p.get("quoteToken")) or {}).get("name"),
                      "symbol": ((p.get("baseToken") if coin_is_base else p.get("quoteToken")) or {}).get("symbol"),
                      "source": "DexScreener"})
    if not pools:
        g = src.get("gecko")
        for p in (g or {}).get("data") or [] if isinstance(g, dict) else []:
            if not isinstance(p, dict):
                continue
            a = p.get("attributes") or {}
            rel = p.get("relationships") or {}
            addr = a.get("address")
            base = str(((rel.get("base_token") or {}).get("data") or {}).get("id") or "").split("_", 1)[-1]
            quote = str(((rel.get("quote_token") or {}).get("data") or {}).get("id") or "").split("_", 1)[-1]
            if not addr or mint not in (base, quote) or addr in seen:
                continue
            seen.add(addr)
            coin_is_base = base == mint
            other = quote if coin_is_base else base
            pools.append({"address": addr, "dex": ((rel.get("dex") or {}).get("data") or {}).get("id"), "labels": [],
                          "liq_usd": _f(a.get("reserve_in_usd")), "base": base, "quote": other,
                          "quote_symbol": None, "coin_is_base": coin_is_base,
                          "price_usd": _f(a.get("base_token_price_usd")) if coin_is_base else None,
                          "mcap": _f(a.get("market_cap_usd")) or _f(a.get("fdv_usd")), "name": None,
                          "symbol": None, "source": "GeckoTerminal"})
    rc = src.get("rugcheck")
    # RugCheck markets are only a last resort when neither DexScreener nor GeckoTerminal lists a pool: RugCheck's
    # lp USD figures are not comparable with DexScreener liquidity and can pick the wrong "main" pool (seen on BONK).
    if isinstance(rc, dict) and not pools:
        for mk in rc.get("markets") or []:
            if not isinstance(mk, dict):
                continue
            addr = mk.get("pubkey")
            if not addr or addr in seen or mint not in (mk.get("mintA"), mk.get("mintB")):
                continue
            seen.add(addr)
            lp = mk.get("lp") or {}
            liq = None
            if _f(lp.get("quoteUSD")) is not None or _f(lp.get("baseUSD")) is not None:
                liq = (_f(lp.get("quoteUSD")) or 0.0) + (_f(lp.get("baseUSD")) or 0.0)
            other = mk.get("mintB") if mk.get("mintA") == mint else mk.get("mintA")
            pools.append({"address": addr, "dex": mk.get("marketType"), "labels": [], "liq_usd": liq,
                          "base": mk.get("mintA"), "quote": other, "quote_symbol": KNOWN_QUOTES.get(other),
                          "coin_is_base": mk.get("mintA") == mint, "price_usd": None, "mcap": None, "name": None,
                          "symbol": None, "source": "RugCheck", "market_type": mk.get("marketType")})
    return pools


def pick_main(pools, pasted_pool=None):
    if pasted_pool:
        for p in pools:
            if p["address"] == pasted_pool:
                return p
    amm = [p for p in pools if not is_curve(p.get("dex"), p.get("market_type"))]
    base_side = [p for p in amm if p.get("coin_is_base")]
    cands = base_side or amm
    if not cands:
        cands = pools
    if not cands:
        return None
    return max(cands, key=lambda p: p.get("liq_usd") or 0.0)




# ---------------------------------------------------------------- price history (GeckoTerminal OHLCV)

HOUR = 3600
DAY = 86400
HOURLY_PAGES = 3          # up to 3 x 1000 hourly candles (~125 days)
DAILY_PAGES = 2           # older coins: daily candles back to the pool start (up to ~5.5 years)
MINUTE_AGG = 5
YOUNG_S = 2 * DAY         # coins younger than 2 days also get 5-minute candles
SPIKE_RATIO = 5.0         # candle_spike.py rule: a high > 5x both neighbours is a single-candle spike
MIN_CANDLES = 3
NEAR_DD = 0.30
COLLAPSE_DD = 0.80
DEAD_VOL_USD = 1000.0     # 24h volume under $1,000 = almost no trading
DEAD_TRADE_AGE_S = 24 * HOUR
DEAD_LIQ_USD = 1000.0
PRICE_MISMATCH = 0.25     # latest close vs DexScreener price more than 25% apart = mention it
GT = "https://api.geckoterminal.com/api/v2/networks/solana/pools/"


def _iso_ts(s):
    if not isinstance(s, str) or not s:
        return None
    try:
        from datetime import datetime
        return datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def parse_ohlcv(payload):
    """GeckoTerminal OHLCV payload -> list of [ts, open, high, low, close, volume] sorted oldest first."""
    if not isinstance(payload, dict):
        return None
    data = payload.get("data")
    attrs = data.get("attributes") if isinstance(data, dict) else None
    rows = attrs.get("ohlcv_list") if isinstance(attrs, dict) else None
    if not isinstance(rows, list):
        return None
    out = {}
    for r in rows:
        if not isinstance(r, (list, tuple)) or len(r) < 5:
            continue
        ts = _f(r[0])
        o, h, lo, c = _f(r[1]), _f(r[2]), _f(r[3]), _f(r[4])
        v = _f(r[5]) if len(r) > 5 else None
        if ts is None or h is None or c is None or h <= 0 or c <= 0:
            continue
        out[int(ts)] = [int(ts), o, h, lo, c, v or 0.0]
    return [out[k] for k in sorted(out)]


def fetch_ohlcv(pool, timeframe, aggregate, token_side, get_transport=None, pages=1, stop_before=None):
    """Fetch candles, paging back with before_timestamp. Returns (candles oldest first, ok, pages_used)."""
    merged = {}
    ok = False
    before = None
    used = 0
    for _ in range(max(1, pages)):
        url = (GT + pool + "/ohlcv/" + timeframe + "?aggregate=%d&limit=1000&currency=usd&token=%s"
               % (aggregate, token_side))
        if before is not None:
            url += "&before_timestamp=%d" % before
        rows = parse_ohlcv(_get(url, get_transport))
        used += 1
        if rows is None:
            break
        ok = True
        new = 0
        for r in rows:
            if r[0] not in merged:
                merged[r[0]] = r
                new += 1
        # GeckoTerminal caps daily candles at ~180 per call, so a short page is not the end of history.
        if not rows or new == 0:
            break
        before = rows[0][0]
        if stop_before is not None and before <= stop_before:
            break
    return [merged[k] for k in sorted(merged)], ok, used


def spike_indices(rows, ratio=SPIKE_RATIO):
    """Indices whose high is more than ratio x both neighbouring highs (candle_spike.py rule).

    The first and last candles have only one neighbour, so they are never dropped."""
    out = []
    for i in range(1, len(rows) - 1):
        h, left, right = rows[i][2], rows[i - 1][2], rows[i + 1][2]
        if h > ratio * left and h > ratio * right:
            out.append(i)
    return out


def drop_spikes(rows):
    """Return (kept rows, list of dropped spike rows)."""
    idx = set(spike_indices(rows))
    return [r for i, r in enumerate(rows) if i not in idx], [rows[i] for i in sorted(idx)]


def peak_of(rows):
    """(peak high, peak candle ts) of the highest kept candle, or (None, None)."""
    best = None
    for r in rows:
        if best is None or r[2] > best[2]:
            best = r
    return (best[2], best[0]) if best else (None, None)


def last_traded_ts(rows, step):
    for r in reversed(rows):
        if (r[5] or 0) > 0:
            return r[0] + step
    return None


def analyse_history(hourly, minute, daily, now_ts, pool_created, ds_price):
    """Compute peak, now, drawdown and coverage from candle lists (oldest first). Pure function."""
    h = {"hourly_count": len(hourly), "minute_count": len(minute), "daily_count": len(daily)}
    fine = minute if len(minute) >= MIN_CANDLES else hourly
    if not fine and daily:
        fine = daily
    fine_step = MINUTE_AGG * 60 if (minute and fine is minute) else (DAY if fine is daily and daily else HOUR)
    if minute and fine is minute:
        h["fine_kind"] = "5-minute"
    elif fine is daily and daily and not hourly:
        h["fine_kind"] = "daily"
    else:
        h["fine_kind"] = "hourly"
    kept_fine, spikes_fine = drop_spikes(fine)
    h["spikes"] = [{"ts": r[0], "high": r[2]} for r in spikes_fine]
    peak, peak_ts = peak_of(kept_fine)
    peak_src = h["fine_kind"]
    earliest = fine[0][0] if fine else None
    latest_close = fine[-1][4] if fine else None
    latest_ts = fine[-1][0] if fine else None
    last_trade = last_traded_ts(fine, fine_step)

    if hourly and minute and fine is minute:
        kept_h, spikes_h = drop_spikes(hourly)
        ph, pht = peak_of(kept_h)
        if ph is not None and (peak is None or ph > peak):
            peak, peak_ts, peak_src = ph, pht, "hourly"
        earliest = min(earliest, hourly[0][0]) if earliest is not None else hourly[0][0]
        h["spikes"] += [{"ts": r[0], "high": r[2]} for r in spikes_h]

    if daily and fine is not daily:
        kept_d, _spikes_d = drop_spikes(daily)
        older = [r for r in kept_d if earliest is None or r[0] + DAY <= earliest + HOUR]
        pd_, pdt = peak_of(older)
        if pd_ is not None and (peak is None or pd_ > peak):
            peak, peak_ts, peak_src = pd_, pdt, "daily"
        if daily:
            earliest = min(earliest, daily[0][0]) if earliest is not None else daily[0][0]

    h.update({"peak": peak, "peak_ts": peak_ts, "peak_src": peak_src, "earliest_ts": earliest,
              "latest_close": latest_close, "latest_ts": latest_ts, "last_trade_ts": last_trade})

    now = latest_close
    now_src = "latest candle close"
    h["price_mismatch"] = None
    if ds_price and latest_close:
        gap = abs(latest_close - ds_price) / ds_price
        if gap > PRICE_MISMATCH:
            h["price_mismatch"] = gap
    elif ds_price and not latest_close:
        now, now_src = ds_price, "DexScreener price"
    h["now"] = now
    h["now_src"] = now_src
    h["ds_price"] = ds_price
    if peak and now:
        h["drawdown"] = max(0.0, 1.0 - now / peak)
        h["above_peak"] = now > peak
    else:
        h["drawdown"] = None
        h["above_peak"] = False

    reached = None
    if pool_created and earliest is not None:
        reached = earliest <= pool_created + DAY
    h["reached_start"] = reached
    h["pool_created"] = pool_created
    h["history_days"] = (now_ts - earliest) / DAY if earliest is not None else None
    h["pool_age_days"] = (now_ts - pool_created) / DAY if pool_created else None
    h["candle_count"] = len(fine) + len(daily)
    h["fine_count"] = len(fine)
    return h


def decide(rep):
    hist = rep.get("hist") or {}
    if not rep.get("pool"):
        rep["verdict"] = "could_not_check"
        rep["reason"] = "no_pool"
        return rep
    if not hist or hist.get("peak") is None or hist.get("now") is None:
        rep["verdict"] = "could_not_check"
        rep["reason"] = "no_history" if rep.get("ohlcv_ok") else "history_failed"
        return rep
    if (hist.get("fine_count") or 0) < MIN_CANDLES and (hist.get("candle_count") or 0) < MIN_CANDLES:
        rep["verdict"] = "too_new"
        return rep
    dd = hist["drawdown"]
    vol = rep.get("vol24")
    lt = hist.get("last_trade_ts")
    now_ts = rep.get("now_ts") or time.time()
    liq = rep.get("liq_usd")
    dead_reasons = []
    if vol is not None and vol < DEAD_VOL_USD:
        dead_reasons.append("volume")
    if lt is not None and now_ts - lt > DEAD_TRADE_AGE_S:
        dead_reasons.append("last_trade")
    if liq is not None and liq < DEAD_LIQ_USD:
        dead_reasons.append("liquidity")
    rep["dead"] = bool(dead_reasons)
    rep["dead_reasons"] = dead_reasons
    if dd <= NEAR_DD + 1e-9:
        rep["verdict"] = "near"
    elif dd <= COLLAPSE_DD + 1e-9:
        rep["verdict"] = "below"
    else:
        rep["verdict"] = "collapsed"
    return rep


# ---------------------------------------------------------------- scan

def _ds_pair_for(mint, pool_addr, src):
    dex = src.get("dex")
    pairs = (dex or {}).get("pairs") if isinstance(dex, dict) else None
    for p in pairs or []:
        if isinstance(p, dict) and p.get("pairAddress") == pool_addr:
            return p
    return None


def _gecko_pool(pool_addr, get_transport=None):
    d = _get(GT + pool_addr, get_transport)
    if isinstance(d, dict) and isinstance(d.get("data"), dict):
        return d["data"]
    return None


def quote_symbol_lookup(mint_q, get_transport=None):
    j = _get("https://lite-api.jup.ag/tokens/v2/search?query=" + mint_q, get_transport)
    if isinstance(j, list):
        for t in j:
            if isinstance(t, dict) and t.get("id") == mint_q and t.get("symbol"):
                return clean_text(t.get("symbol"), 12)
    return None


def build_report(mint, addr, pasted, ticker, rpc_transport=None, get_transport=None, now_ts=None):
    now_ts = now_ts or time.time()
    src = fetch_sources(mint, get_transport)
    rc = src.get("rugcheck") if isinstance(src.get("rugcheck"), dict) else {}
    jlist = src.get("jupiter") if isinstance(src.get("jupiter"), list) else []
    jt = next((t for t in jlist if isinstance(t, dict) and t.get("id") == mint), None) or {}
    pools = collect_pools(mint, src)
    if pasted and not any(p["address"] == pasted for p in pools):
        po = lookup_pair(pasted, get_transport)
        if po:
            base = (po.get("baseToken") or {}).get("address")
            pools.append({"address": pasted, "dex": po.get("dexId"), "labels": po.get("labels") or [],
                          "liq_usd": _f((po.get("liquidity") or {}).get("usd")), "base": base,
                          "quote": (po.get("quoteToken") or {}).get("address") if base == mint else base,
                          "quote_symbol": None, "coin_is_base": base == mint,
                          "price_usd": _f(po.get("priceUsd")), "mcap": None, "name": None, "symbol": None,
                          "source": "DexScreener"})
    main = pick_main(pools, pasted)
    name = symbol = None
    for p in pools:
        name = name or p.get("name")
        symbol = symbol or p.get("symbol")
    meta = rc.get("tokenMeta") if isinstance(rc.get("tokenMeta"), dict) else {}
    name = name or jt.get("name") or meta.get("name")
    symbol = symbol or jt.get("symbol") or meta.get("symbol")
    rep = {
        "mint": mint, "input": addr, "pasted_pair": pasted, "ticker": ticker, "now_ts": now_ts,
        "name": clean_text(name or "", 40) or None, "symbol": clean_text(symbol or "", 16) or None,
        "pool": None, "hist": None, "cached": False,
        "sources": {"dexscreener": isinstance(src.get("dex"), dict), "rugcheck": bool(rc),
                    "jupiter": bool(jlist), "geckoterminal": isinstance(src.get("gecko"), dict)},
    }
    if not main:
        return decide(rep)

    ds = _ds_pair_for(mint, main["address"], src)
    gp = _gecko_pool(main["address"], get_transport)
    ga = (gp or {}).get("attributes") or {}
    pool_created = _iso_ts(ga.get("pool_created_at"))
    if pool_created is None and ds and _f(ds.get("pairCreatedAt")):
        pool_created = _f(ds.get("pairCreatedAt")) / 1000.0
    coin_is_base = main.get("coin_is_base", True)
    if gp:
        rel = gp.get("relationships") or {}
        gbase = str(((rel.get("base_token") or {}).get("data") or {}).get("id") or "").split("_", 1)[-1]
        gquote = str(((rel.get("quote_token") or {}).get("data") or {}).get("id") or "").split("_", 1)[-1]
        if gquote == mint and gbase != mint:
            coin_is_base = False
        elif gbase == mint:
            coin_is_base = True
    side = "base" if coin_is_base else "quote"

    ds_price = None
    if ds:
        if (ds.get("baseToken") or {}).get("address") == mint:
            ds_price = _f(ds.get("priceUsd"))
        elif (ds.get("quoteToken") or {}).get("address") == mint:
            pn = _f(ds.get("priceNative"))
            pb = _f(ds.get("priceUsd"))
            if pn and pb:
                ds_price = pb / pn
    if ds_price is None and main.get("price_usd"):
        ds_price = main.get("price_usd")
    if ds_price is None and _f(jt.get("usdPrice")):
        ds_price = _f(jt.get("usdPrice"))

    young = pool_created is not None and now_ts - pool_created < YOUNG_S
    hourly, h_ok, h_pages = fetch_ohlcv(main["address"], "hour", 1, side, get_transport, HOURLY_PAGES,
                                        stop_before=pool_created)
    minute = []
    if young or (h_ok and len(hourly) < 48):
        minute, _m_ok, _ = fetch_ohlcv(main["address"], "minute", MINUTE_AGG, side, get_transport, 1)
    daily = []
    d_pages = 0
    earliest_h = hourly[0][0] if hourly else None
    if h_ok and pool_created and (earliest_h is None or earliest_h > pool_created + DAY):
        daily, _d_ok, d_pages = fetch_ohlcv(main["address"], "day", 1, side, get_transport, DAILY_PAGES,
                                            stop_before=pool_created)
        daily = [r for r in daily if earliest_h is None or r[0] + DAY <= earliest_h + HOUR]

    hist = analyse_history(hourly, minute, daily, now_ts, pool_created, ds_price)
    hist["hourly_pages"] = h_pages
    hist["daily_pages"] = d_pages

    vol24 = _f((ds.get("volume") or {}).get("h24")) if ds else None
    vol_src = "DexScreener" if vol24 is not None else None
    if vol24 is None and _f((ga.get("volume_usd") or {}).get("h24")) is not None:
        vol24, vol_src = _f(ga["volume_usd"]["h24"]), "GeckoTerminal"
    if vol24 is None and hourly:
        vol24 = sum(r[5] or 0.0 for r in hourly if r[0] >= now_ts - DAY)
        vol_src = "hourly candles"
    liq = _f((ds.get("liquidity") or {}).get("usd")) if ds else None
    liq_src = "DexScreener" if liq is not None else None
    if liq is None and _f(ga.get("reserve_in_usd")) is not None:
        liq, liq_src = _f(ga["reserve_in_usd"]), "GeckoTerminal"
    txns24 = None
    if ds and isinstance(ds.get("txns"), dict) and isinstance(ds["txns"].get("h24"), dict):
        t = ds["txns"]["h24"]
        txns24 = int((_f(t.get("buys")) or 0) + (_f(t.get("sells")) or 0))
    ch = (ds.get("priceChange") or {}) if ds else {}

    rep.update({
        "pool": {"address": main["address"], "dex": _dex_name(main.get("dex"), main.get("labels")),
                 "quote_symbol": clean_text(main.get("quote_symbol") or KNOWN_QUOTES.get(main.get("quote")) or "", 12)
                 or None, "coin_is_base": coin_is_base, "source": main.get("source"),
                 "curve": is_curve(main.get("dex"), main.get("market_type"))},
        "hist": hist, "ohlcv_ok": h_ok or bool(minute) or bool(daily),
        "vol24": vol24, "vol_src": vol_src, "liq_usd": liq, "liq_src": liq_src, "txns24": txns24,
        "chg24": _f(ch.get("h24")), "chg6": _f(ch.get("h6")),
        "mcap": _f(jt.get("mcap")) or main.get("mcap"),
        "pool_count": len(pools),
    })
    if not rep["pool"]["quote_symbol"] and main.get("quote") and main["quote"] not in KNOWN_QUOTES:
        rep["pool"]["quote_symbol"] = quote_symbol_lookup(main["quote"], get_transport)
    return decide(rep)


def scan_token(addr, hint=None, rpc_transport=None, get_transport=None, use_cache=True, ticker=None):
    t0 = time.time()
    if ticker:
        addr = resolve_ticker(ticker, get_transport)
    kind, info = account_kind(addr, rpc_transport)
    mint, pasted = addr, None

    def as_pool():
        nonlocal mint, pasted
        pair_obj = lookup_pair(addr, get_transport)
        if pair_obj:
            coin = coin_from_pair(pair_obj)
            if coin:
                mint = coin
                pasted = pair_obj.get("pairAddress") or addr
                return
        raise NotToken("pool_unresolved")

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
    elif kind == "rpc_failed":
        raise net.RpcError("RPC failed")
    if mint in STABLES:
        raise NotToken("quote")
    if mint != addr or kind != "mint":
        kind, info = account_kind(mint, rpc_transport)
        if kind == "rpc_failed":
            raise net.RpcError("RPC failed")
        if kind != "mint":
            raise NotToken("missing" if kind == "missing" else kind)

    live = use_cache and get_transport is None and rpc_transport is None
    if live:
        with _cache_lock:
            hit = _cache.get((mint, pasted))
        if hit and time.time() - hit[0] < CACHE_TTL_S:
            rep = dict(hit[1])
            rep["cached"] = True
            rep["ticker"] = ticker
            return rep

    rep = build_report(mint, addr, pasted, ticker, rpc_transport, get_transport)
    rep["elapsed_s"] = time.time() - t0
    if live and rep.get("verdict") not in ("could_not_check",):
        with _cache_lock:
            _cache[(mint, pasted)] = (time.time(), dict(rep))
            if len(_cache) > 300:
                for k in sorted(_cache, key=lambda k: _cache[k][0])[:150]:
                    _cache.pop(k, None)
    return rep
