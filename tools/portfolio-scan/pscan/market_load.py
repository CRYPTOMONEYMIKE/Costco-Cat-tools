"""DexScreener batch loading and retries, port of portfolio-scan v3 web src/lib/marketLoad.ts."""
from .constants import MAX_SCAN_TOKENS
from .dexscreener import (chunk_mints, empty_market, map_dexscreener_batch, map_dexscreener_single,
                          missing_mints)
from .dust import drop_zero_balance_holdings, filter_dust_and_cap
from .errors import ScanHttpError


def is_rate_limited(error):
    return isinstance(error, ScanHttpError) and error.rate_limited


def select_retry_mints(holdings, markets, max_tokens=MAX_SCAN_TOKENS):
    kept = filter_dust_and_cap(drop_zero_balance_holdings(holdings), max_tokens)["kept"]
    return missing_mints([h["mint"] for h in kept], markets)


def load_initial_markets(mints, lookup):
    markets = {}
    unique = list(dict.fromkeys([m for m in mints if m]))
    for chunk in chunk_mints(unique):
        try:
            mapped = map_dexscreener_batch(chunk, lookup(chunk))
            for mint, market in mapped.items():
                markets[mint] = market
        except Exception as error:
            if is_rate_limited(error):
                for mint in unique:
                    if mint not in markets:
                        markets[mint] = empty_market(mint, False)
                return {"markets": markets, "rateLimited": True}
            for mint in chunk:
                markets[mint] = empty_market(mint, False)
    return {"markets": markets, "rateLimited": False}


def retry_unresolved_markets(mints, markets, lookup):
    lookups = 0
    pending = missing_mints(mints, markets)

    for chunk in chunk_mints(pending):
        try:
            lookups += 1
            mapped = map_dexscreener_batch(chunk, lookup(chunk))
            for mint in chunk:
                market = mapped.get(mint)
                if market and market.get("resolved"):
                    markets[mint] = market
        except Exception as error:
            if is_rate_limited(error):
                for mint in pending:
                    cur = markets.get(mint)
                    if not (cur and cur.get("resolved") is True):
                        markets[mint] = empty_market(mint, False)
                return {"rateLimited": True, "lookups": lookups}

    still_missing = [m for m in mints if not (markets.get(m) and markets[m].get("resolved") is True)]
    for mint in still_missing:
        try:
            lookups += 1
            markets[mint] = map_dexscreener_single(mint, lookup([mint]))
        except Exception as error:
            markets[mint] = empty_market(mint, False)
            if is_rate_limited(error):
                return {"rateLimited": True, "lookups": lookups}

    return {"rateLimited": False, "lookups": lookups}


def count_unpriced_kept(holdings, markets):
    n = 0
    for h in holdings:
        m = markets.get(h["mint"])
        if m and m.get("resolved") is False:
            n += 1
    return n
