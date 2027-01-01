"""Live wallet scan, port of portfolio-scan v3 web src/lib/scan.ts.

Network access is injected: rpc_holdings(wallet) -> holdings list, dex_lookup(mints) -> payload,
rug_lookup(mint) -> report (raises on failure). See net.py for the real read-only transports."""
from .constants import RUGCHECK_CONCURRENCY, WRAPPED_SOL_MINT
from .dexscreener import empty_market
from .dust import drop_zero_balance_holdings, filter_dust_and_cap, holding_value_usd, is_zero_balance
from .market_load import count_unpriced_kept, load_initial_markets, retry_unresolved_markets
from .risk import classify_holding
from .rugcheck import map_rugcheck_report, unavailable_rugcheck
from .score import assemble_scan_result

LIVE_NOTE = ("Live scans send the public wallet address to this app's read-only proxy, which queries Solana RPC, "
             "DexScreener, and RugCheck. If that proxy is unavailable, the browser may contact those public APIs directly.")


def _merge_holding_meta(holding, market):
    h = dict(holding)
    if market and market.get("symbol"):
        h["symbol"] = market["symbol"]
    if market and market.get("name"):
        h["name"] = market["name"]
    return h


def price_holdings(holdings, markets):
    out = []
    for holding in holdings:
        market = markets.get(holding["mint"])
        price = market.get("priceUsd") if market and market.get("priceUsd") is not None else None
        h = _merge_holding_meta(holding, market)
        h["priceUsd"] = price
        h["valueUsd"] = holding_value_usd(holding["amount"], price)
        h["liquidityUsd"] = market.get("liquidityUsd") if market and market.get("liquidityUsd") is not None else None
        out.append(h)
    return out


def load_one_rugcheck(mint, rug_lookup):
    try:
        report = rug_lookup(mint)
        return map_rugcheck_report(mint, report)
    except Exception:
        return unavailable_rugcheck(mint)


def map_pool(items, limit, worker):
    """Ordered results, like the web mapPool (sequential here; order of results is identical)."""
    return [worker(item) for item in items]


def scan_holdings(wallet, raw, dex_lookup, rug_lookup, scanned_at=None, notes=None):
    """Port of scanLiveWallet after holdings are fetched."""
    notes = list(notes) if notes is not None else [LIVE_NOTE]
    zero_count = len([h for h in raw if is_zero_balance(h["amount"])])
    candidates = drop_zero_balance_holdings(raw)
    lookup_mints = list(dict.fromkeys([h["mint"] for h in candidates]))
    if any(h.get("program") == "native" for h in candidates) and WRAPPED_SOL_MINT not in lookup_mints:
        lookup_mints.append(WRAPPED_SOL_MINT)

    initial = load_initial_markets(lookup_mints, dex_lookup)
    markets = initial["markets"]
    rate_limited = initial["rateLimited"]

    priced_candidates = price_holdings(candidates, markets)
    filtered = filter_dust_and_cap(priced_candidates)
    filtered["skippedDust"] += zero_count
    filtered["accountsSeen"] = len(raw)

    if not rate_limited:
        retry = retry_unresolved_markets([h["mint"] for h in filtered["kept"]], markets, dex_lookup)
        rate_limited = retry["rateLimited"]

    if len(filtered["kept"]) == 0:
        notes.append("No holdings remained after dust and spam filtering.")
    if rate_limited:
        notes.append("DexScreener rate-limited the scan, so remaining retries stopped and unverified mints were left unpriced.")

    kept = price_holdings(filtered["kept"], markets)
    unpriced = count_unpriced_kept(kept, markets)
    if unpriced > 0:
        notes.append("%d mint%s stayed unpriced after DexScreener retries and were not marked dead."
                     % (unpriced, "" if unpriced == 1 else "s"))

    rugs = map_pool(kept, RUGCHECK_CONCURRENCY, lambda h: load_one_rugcheck(h["mint"], rug_lookup))
    unavailable = len([r for r in rugs if not r["available"]])
    if unavailable > 0:
        notes.append("%d token%s show an honest RugCheck unavailable badge."
                     % (unavailable, "" if unavailable == 1 else "s"))

    tokens = []
    for index, holding in enumerate(kept):
        market = markets.get(holding["mint"])
        if market is None:
            market = empty_market(holding["mint"], False)
        rug = rugs[index] if index < len(rugs) else unavailable_rugcheck(holding["mint"])
        c = classify_holding(holding, market, rug)
        tokens.append({
            "mint": holding["mint"], "symbol": holding["symbol"], "name": holding["name"],
            "amount": holding["amount"], "decimals": holding["decimals"], "program": holding["program"],
            "simulated": False, "priceUsd": holding["priceUsd"], "valueUsd": holding["valueUsd"],
            "liquidityUsd": c["liquidityUsd"], "lpLockedPct": rug["lpLockedPct"], "bucket": c["bucket"],
            "flags": c["flags"], "reasons": c["reasons"],
            "pairUrl": market.get("url") if market.get("url") is not None else None,
            "rugcheckAvailable": rug["available"],
        })

    return assemble_scan_result("live", wallet, None, None, tokens, {
        "accountsSeen": filtered["accountsSeen"], "scanned": len(tokens),
        "skippedDust": filtered["skippedDust"], "skippedOverflow": filtered["skippedOverflow"],
    }, notes, scanned_at)


def scan_live_wallet(wallet, rpc_holdings, dex_lookup, rug_lookup, scanned_at=None):
    raw = rpc_holdings(wallet)
    return scan_holdings(wallet, raw, dex_lookup, rug_lookup, scanned_at)
