"""Real Pool / Side-Pool Check scanner (read-only).

Given a Solana token mint, a pool address, or a DexScreener / Solscan link, lists the pools where the coin
trades and says which one is the real main pool.

- Splits pools into "coin is base" and "coin is quote" (another coin's pool that only uses this coin as the
  quote token).
- Ranks the base pools by liquidity, then 24h volume, and names the main pool.
- Flags side pools that are thin, have no recent trades, or whose USD price differs from the main pool.
- If the user pasted a pool address or pair link, says whether that pool is the main pool, a side pool, or a
  pool where this coin is only the quote.

Price gaps are judged only on pools that still have meaningful liquidity or volume and recent trades, so a
dust pool or a stale price does not turn a healthy coin red. Many pools alone is not a red flag.

Sources (free, public): Solana RPC (is this a mint or a pool?), DexScreener token pairs and pair lookup,
GeckoTerminal token pools as a fallback. Helius and Birdeye are not used. Information only.
"""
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

GAP_MILD = 0.05          # 5% price difference: worth mentioning
GAP_BIG = 0.10           # more than 10% on a meaningful pool: prices differ a lot
THIN_SHARE = 0.05        # side pool under 5% of main-pool liquidity is thin
THIN_USD = 1000.0        # ... or under $1,000
MEANINGFUL_SHARE = 0.05  # price comparison needs at least 5% of main liquidity ...
MEANINGFUL_USD = 1000.0  # ... or $1,000 liquidity, or similar volume
DOMINANT_SHARE = 0.90    # one pool holding >= 90% of base-pool liquidity is "clear"
SIDE_NOTE_USD = 500.0    # quote-side pools under $500 are listed but do not change a green verdict
CACHE_TTL_S = 90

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


def _get(url, transport, tries=3):
    for i in range(tries):
        try:
            return net.http_get_json(url, transport)
        except Exception:  # noqa: BLE001 - a missing optional source is handled by the caller
            if transport is not None or i == tries - 1:
                return None
            time.sleep(0.6 * (i + 1))
    return None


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


def _sym(tok):
    s = str((tok or {}).get("symbol") or "?")
    return s.replace("@", "")[:16]


def _tx_count(txns, window):
    w = (txns or {}).get(window) or {}
    try:
        return int(w.get("buys") or 0) + int(w.get("sells") or 0)
    except (TypeError, ValueError):
        return 0


def coin_price_usd(price_usd, price_native, coin_is_base):
    """USD price of OUR coin. DexScreener priceUsd is the base token. priceNative is base priced in quote."""
    pu = _f(price_usd)
    pn = _f(price_native)
    if coin_is_base:
        return pu
    if pu is None or pn is None or pn <= 0:
        return None
    return pu / pn


def _depth_usd(p, coin_is_base, quote_addr, liq_usd, price_usd, price_native):
    """Usable depth. DexScreener liquidity.usd values the token side at the pool price, so a one-sided
    pool with a bad price looks deeper than it is. For SOL/USDC/USDT quotes, use twice the quote-side reserve."""
    liq = liq_usd if liq_usd is not None else 0.0
    if not coin_is_base or quote_addr not in QUOTES:
        return liq
    amounts = p.get("liquidity") or {}
    qamt = _f(amounts.get("quote"))
    if qamt is None:
        return liq
    if quote_addr in (USDC, USDT):
        qusd = qamt
    else:
        pu, pn = _f(price_usd), _f(price_native)
        if pu is None or pn is None or pn <= 0:
            return liq
        qusd = qamt * (pu / pn)
    depth = 2.0 * qusd
    if liq_usd is not None:
        depth = min(liq, depth) if liq > 0 else depth
    return max(0.0, depth)


def normalize_dex_pair(p, mint):
    if not isinstance(p, dict) or p.get("chainId") not in (None, "solana"):
        return None
    base = p.get("baseToken") or {}
    quote = p.get("quoteToken") or {}
    b, q = base.get("address"), quote.get("address")
    if b != mint and q != mint:
        return None
    pair = p.get("pairAddress")
    if not pair or not is_solana_address(pair):
        return None
    coin_is_base = b == mint
    liq = _f((p.get("liquidity") or {}).get("usd"))
    vol = p.get("volume") or {}
    txns = p.get("txns") or {}
    other = quote if coin_is_base else base
    return {
        "pair": pair,
        "dex": str(p.get("dexId") or "?").replace("@", "")[:24],
        "role": "base" if coin_is_base else "quote",
        "base_sym": _sym(base),
        "quote_sym": _sym(quote),
        "other_sym": _sym(other),
        "other_addr": other.get("address"),
        "price_usd": coin_price_usd(p.get("priceUsd"), p.get("priceNative"), coin_is_base),
        "liq": liq if liq is not None else 0.0,
        "liq_known": liq is not None,
        "depth": _depth_usd(p, coin_is_base, q, liq, p.get("priceUsd"), p.get("priceNative")),
        "vol24": _f(vol.get("h24")) or 0.0,
        "vol6": _f(vol.get("h6")) or 0.0,
        "tx24": _tx_count(txns, "h24"),
        "tx6": _tx_count(txns, "h6"),
        "tx1": _tx_count(txns, "h1"),
        "created": p.get("pairCreatedAt"),
        "source": "dexscreener",
        "price_fixed": False,
    }


def _gecko_id_addr(rel, key):
    ident = (((rel or {}).get(key) or {}).get("data") or {}).get("id") or ""
    if "_" in ident:
        ident = ident.split("_", 1)[1]
    return ident


def normalize_gecko_pool(p, mint):
    if not isinstance(p, dict):
        return None
    a = p.get("attributes") or {}
    rel = p.get("relationships") or {}
    b = _gecko_id_addr(rel, "base_token")
    q = _gecko_id_addr(rel, "quote_token")
    if b != mint and q != mint:
        return None
    pair = a.get("address")
    if not pair or not is_solana_address(pair):
        return None
    coin_is_base = b == mint
    price = _f(a.get("base_token_price_usd") if coin_is_base else a.get("quote_token_price_usd"))
    liq = _f(a.get("reserve_in_usd"))
    vol = a.get("volume_usd") or {}
    txns = a.get("transactions") or {}
    name = str(a.get("name") or "")
    parts = [x.strip() for x in name.split("/")]
    base_sym = parts[0][:16].replace("@", "") if parts else "?"
    quote_sym = parts[1].split()[0][:16].replace("@", "") if len(parts) > 1 else "?"
    dex = (((rel.get("dex") or {}).get("data") or {}).get("id")) or "?"
    return {
        "pair": pair,
        "dex": str(dex).replace("@", "")[:24],
        "role": "base" if coin_is_base else "quote",
        "base_sym": base_sym,
        "quote_sym": quote_sym,
        "other_sym": quote_sym if coin_is_base else base_sym,
        "other_addr": q if coin_is_base else b,
        "price_usd": price,
        "liq": liq if liq is not None else 0.0,
        "liq_known": liq is not None,
        "depth": liq if liq is not None else 0.0,
        "vol24": _f(vol.get("h24")) or 0.0,
        "vol6": _f(vol.get("h6")) or 0.0,
        "tx24": _tx_count(txns, "h24"),
        "tx6": _tx_count(txns, "h6"),
        "tx1": _tx_count(txns, "h1"),
        "created": a.get("pool_created_at"),
        "source": "geckoterminal",
    }


def lookup_pair(addr, get_transport=None):
    """Return the DexScreener pair dict for a pool address, or None."""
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
    """Which coin a pasted pair is about. Prefer the base token unless the base is SOL/USDC/USDT."""
    base = (p.get("baseToken") or {}).get("address")
    quote = (p.get("quoteToken") or {}).get("address")
    if base in QUOTES and quote and is_solana_address(quote) and quote not in QUOTES:
        return quote
    if base and is_solana_address(base):
        return base
    if quote and is_solana_address(quote):
        return quote
    return None


def fetch_token_pools(mint, get_transport=None):
    urls = {
        "dex": "https://api.dexscreener.com/latest/dex/tokens/" + mint,
        "gecko": "https://api.geckoterminal.com/api/v2/networks/solana/tokens/" + mint + "/pools?page=1",
    }
    with ThreadPoolExecutor(2) as ex:
        futs = {k: ex.submit(_get, u, get_transport) for k, u in urls.items()}
        return {k: f.result() for k, f in futs.items()}


def gecko_prices(mint, src):
    out = {}
    gecko = src.get("gecko") if isinstance(src.get("gecko"), dict) else {}
    for p in gecko.get("data") or []:
        n = normalize_gecko_pool(p, mint)
        if n and n.get("price_usd"):
            out[n["pair"]] = n["price_usd"]
    return out


def correct_prices(pools, gpx):
    """DexScreener sometimes prints a bad price for a DLMM pool. If GeckoTerminal's price for that same
    pool agrees with the biggest pool, and DexScreener's does not, use GeckoTerminal. If both disagree
    with the main pool, keep the gap."""
    base = sorted([p for p in pools if p["role"] == "base"], key=rank_key, reverse=True)
    if not base:
        return
    main_px = base[0].get("price_usd")
    if not main_px:
        return
    for p in pools:
        gp = gpx.get(p["pair"])
        dp = p.get("price_usd")
        if not gp or not dp:
            if gp and not dp:
                p["price_usd"] = gp
                p["price_fixed"] = True
            continue
        dex_gap = abs(dp - main_px) / main_px
        gec_gap = abs(gp - main_px) / main_px
        if dex_gap > 0.25 and gec_gap <= 0.10 and abs(dp - gp) / gp > 0.25:
            p["price_usd"] = gp
            p["price_fixed"] = True


def collect_pools(mint, src):
    pools = []
    seen = set()
    dex = src.get("dex") if isinstance(src.get("dex"), dict) else {}
    for p in dex.get("pairs") or []:
        n = normalize_dex_pair(p, mint)
        if n and n["pair"] not in seen:
            seen.add(n["pair"])
            pools.append(n)
    gecko_used = False
    if not pools:
        gecko = src.get("gecko") if isinstance(src.get("gecko"), dict) else {}
        for p in gecko.get("data") or []:
            n = normalize_gecko_pool(p, mint)
            if n and n["pair"] not in seen:
                seen.add(n["pair"])
                pools.append(n)
                gecko_used = True
    else:
        correct_prices(pools, gecko_prices(mint, src))
    return pools, gecko_used


def rank_key(p):
    return (p.get("depth") if p.get("depth") is not None else (p.get("liq") or 0.0), p.get("vol24") or 0.0)


def gap_of(price, main_price):
    if price is None or main_price is None or main_price <= 0 or price <= 0:
        return None
    return abs(price - main_price) / main_price


def recent_trades(p):
    return (p.get("tx24") or 0) > 0 or (p.get("vol24") or 0) > 0


def _depth(p):
    if p.get("depth") is not None:
        return p.get("depth") or 0.0
    return p.get("liq") or 0.0


def is_thin(p, main):
    main_liq = _depth(main)
    liq = _depth(p)
    if liq < THIN_USD:
        return True
    if main_liq > 0 and liq < THIN_SHARE * main_liq:
        return True
    return False


def meaningful_for_price(p, main):
    """A side pool can support a price-gap warning only if it is active and not dust."""
    if not recent_trades(p):
        return False
    # Volume alone does not make a dust pool meaningful: a drained pool can still show old volume.
    if is_thin(p, main):
        return False
    liq = _depth(p)
    main_liq = _depth(main)
    if liq >= MEANINGFUL_USD:
        return True
    if main_liq > 0 and liq >= MEANINGFUL_SHARE * main_liq:
        return True
    return False


def annotate(pools, main):
    out = []
    for p in pools:
        row = dict(p)
        row["gap"] = gap_of(p.get("price_usd"), (main or {}).get("price_usd"))
        row["is_main"] = bool(main and p["pair"] == main["pair"])
        row["no_recent"] = not recent_trades(p)
        row["thin"] = False if row["is_main"] or main is None else is_thin(p, main)
        row["meaningful"] = False if row["is_main"] or main is None else meaningful_for_price(p, main)
        flags = []
        if row["is_main"]:
            flags.append("main")
        else:
            if p["role"] == "quote":
                flags.append("quote-side")
            else:
                flags.append("side")
            if row["thin"]:
                flags.append("thin")
            if row["no_recent"]:
                flags.append("no recent trades")
            if row["gap"] is not None and row["gap"] > GAP_BIG and row["meaningful"] and p["role"] == "base":
                flags.append("price differs a lot")
            elif row["gap"] is not None and row["gap"] > GAP_MILD and row["meaningful"] and p["role"] == "base":
                flags.append("price differs")
        row["flags"] = flags
        out.append(row)
    return out


def classify_pasted(pasted, pools, main):
    if not pasted:
        return None
    hit = next((p for p in pools if p["pair"] == pasted), None)
    if hit is None:
        return {"pair": pasted, "kind": "unknown"}
    if main and hit["pair"] == main["pair"]:
        kind = "main"
    elif hit["role"] == "quote":
        kind = "quote"
    else:
        kind = "side"
    return {"pair": pasted, "kind": kind, "role": hit["role"], "liq": hit.get("liq"),
            "gap": hit.get("gap"), "dex": hit.get("dex"), "other_sym": hit.get("other_sym"),
            "price_usd": hit.get("price_usd")}


def analyze(pools, pasted=None):
    base = sorted([p for p in pools if p["role"] == "base"], key=rank_key, reverse=True)
    quote = sorted([p for p in pools if p["role"] == "quote"], key=rank_key, reverse=True)
    main = base[0] if base else None
    rows = annotate(base + quote, main)
    base_rows = [r for r in rows if r["role"] == "base"]
    quote_rows = [r for r in rows if r["role"] == "quote"]
    pasted_info = classify_pasted(pasted, rows, main)

    big_gaps = [r for r in base_rows if (not r["is_main"]) and r.get("meaningful")
                and r.get("gap") is not None and r["gap"] > GAP_BIG]
    mild_gaps = [r for r in base_rows if (not r["is_main"]) and r.get("meaningful")
                 and r.get("gap") is not None and GAP_MILD < r["gap"] <= GAP_BIG]
    base_liq = sum(r.get("liq") or 0.0 for r in base_rows)
    main_share = ((main.get("liq") or 0.0) / base_liq) if main and base_liq > 0 else (1.0 if main else 0.0)
    healthy_sides = [r for r in base_rows if not r["is_main"] and not r["thin"] and not r["no_recent"]]
    notable_quote = [r for r in quote_rows if (r.get("liq") or 0.0) >= SIDE_NOTE_USD]

    reasons = []
    if not pools:
        verdict = "unknown"
        reasons.append("no_pool")
    elif main is None:
        verdict = "unknown"
        reasons.append("only_quote")
    elif pasted_info and pasted_info["kind"] in ("side", "quote"):
        verdict = "bad_link"
        reasons.append("pasted_" + pasted_info["kind"])
        if big_gaps:
            reasons.append("price_gap")
    elif big_gaps:
        verdict = "bad_link"
        reasons.append("price_gap")
    else:
        other_real = [r for r in base_rows if not r["is_main"] and not r["thin"] and (r.get("liq") or 0) >= THIN_USD]
        several = bool(healthy_sides or notable_quote or mild_gaps or other_real)
        dominant = main_share >= DOMINANT_SHARE and not healthy_sides and not notable_quote and not mild_gaps and not other_real
        if several and not dominant:
            verdict = "several"
            if healthy_sides or other_real:
                reasons.append("healthy_sides")
            if notable_quote:
                reasons.append("quote_pools")
            if mild_gaps:
                reasons.append("mild_gap")
        else:
            verdict = "single"
    if pasted_info and pasted_info["kind"] == "main":
        reasons.append("pasted_main")

    symbol = "?"
    if main:
        symbol = main["base_sym"] if main["role"] == "base" else main["quote_sym"]
    elif quote_rows:
        symbol = quote_rows[0]["quote_sym"]

    return {
        "verdict": verdict,
        "reasons": reasons,
        "symbol": symbol,
        "main": main,
        "base_pools": base_rows,
        "quote_pools": quote_rows,
        "pools": rows,
        "pasted": pasted_info,
        "big_gaps": big_gaps,
        "mild_gaps": mild_gaps,
        "main_share": main_share,
        "base_count": len(base_rows),
        "quote_count": len(quote_rows),
        "pool_count": len(rows),
    }


def scan_token(addr, hint=None, rpc_transport=None, get_transport=None, use_cache=True):
    t0 = time.time()
    kind, _owner = account_kind(addr, rpc_transport)
    mint = addr
    pasted = None
    pair_obj = None

    def as_pool():
        nonlocal mint, pasted, pair_obj
        pair_obj = lookup_pair(addr, get_transport)
        if not pair_obj:
            raise NotToken("pool_unresolved")
        coin = coin_from_pair(pair_obj)
        if not coin:
            raise NotToken("pool_unresolved")
        mint = coin
        pasted = pair_obj.get("pairAddress") or addr

    if kind == "pool" or kind == "program":
        # Meteora DLMM and other pool programs are not all in DEX_PROGRAMS. If the address is a
        # DexScreener pair, use it; otherwise it really is a program.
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

    cache_key = mint + "|" + (pasted or "")
    if use_cache and get_transport is None:
        with _cache_lock:
            hit = _cache.get(cache_key)
        if hit and time.time() - hit[0] < CACHE_TTL_S:
            rep = dict(hit[1])
            rep["cached"] = True
            return rep

    src = fetch_token_pools(mint, get_transport)
    pools, gecko_used = collect_pools(mint, src)
    if kind not in ("mint", "pool") and not pools and hint == "dexpair" and pasted is None:
        # A DexScreener link can be a pair address that RPC did not label as a pool.
        try:
            as_pool()
        except NotToken:
            pass
        else:
            src = fetch_token_pools(mint, get_transport)
            pools, gecko_used = collect_pools(mint, src)

    if not any(src.get(k) for k in ("dex", "gecko")) and not pools:
        raise RuntimeError("all data sources failed")

    # If the pasted pair was not in the token list (DexScreener caps the list), add it.
    if pasted and pair_obj and pasted not in [p["pair"] for p in pools]:
        extra = normalize_dex_pair(pair_obj, mint)
        if extra:
            pools.append(extra)

    rep = analyze(pools, pasted)
    quote_note = None
    if pasted and pair_obj:
        qaddr = (pair_obj.get("quoteToken") or {}).get("address")
        baddr = (pair_obj.get("baseToken") or {}).get("address")
        if qaddr and qaddr not in QUOTES and qaddr != mint and is_solana_address(qaddr):
            qsrc = fetch_token_pools(qaddr, get_transport)
            qpools, _ = collect_pools(qaddr, qsrc)
            qrep = analyze(qpools, pasted)
            qmain = qrep.get("main") or {}
            hit = next((x for x in qrep.get("pools") or [] if x["pair"] == pasted), None)
            if hit and hit.get("role") == "quote" and qmain:
                quote_note = {
                    "symbol": qrep.get("symbol") or (pair_obj.get("quoteToken") or {}).get("symbol"),
                    "base_symbol": (pair_obj.get("baseToken") or {}).get("symbol"),
                    "main_pair": qmain.get("pair"),
                    "main_liq": qmain.get("liq"),
                    "main_dex": qmain.get("dex"),
                    "this_is_quote_main": False,
                }
        elif baddr in QUOTES and qaddr == mint:
            pass
    rep["quote_note"] = quote_note
    rep.update({
        "mint": mint,
        "input": addr,
        "pasted_pair": pasted,
        "input_was_pool": pasted is not None,
        "sources": {
            "dexscreener": isinstance(src.get("dex"), dict),
            "geckoterminal": isinstance(src.get("gecko"), dict),
        },
        "gecko_fallback": gecko_used,
        "elapsed_s": time.time() - t0,
        "cached": False,
    })
    if use_cache and get_transport is None and rep.get("verdict") != "unknown":
        with _cache_lock:
            _cache[cache_key] = (time.time(), dict(rep))
            if len(_cache) > 500:
                for k in sorted(_cache, key=lambda k: _cache[k][0])[:250]:
                    _cache.pop(k, None)
    return rep
