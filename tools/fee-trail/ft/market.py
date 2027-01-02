"""Token name / symbol / price from DexScreener, SOL/USD fallback via CoinGecko (port of web v2 src/lib/market.ts).

Kepler #2 v1 should-fix: pick_best_pair returns None when the mint is never the base token, so a pair where the mint
is only the quote token never lends another token's name, symbol or price.
"""
from .constants import COINGECKO_SOL, DEXSCREENER_TOKENS, WRAPPED_SOL_MINT


def as_number(value):
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value) if value == value and value not in (float("inf"), float("-inf")) else None
    if isinstance(value, str) and value.strip() != "":
        try:
            parsed = float(value)
        except ValueError:
            return None
        return parsed if parsed == parsed and parsed not in (float("inf"), float("-inf")) else None
    return None


def _base(pair):
    b = pair.get("baseToken") if isinstance(pair, dict) else None
    return b if isinstance(b, dict) else {}


def _quote(pair):
    q = pair.get("quoteToken") if isinstance(pair, dict) else None
    return q if isinstance(q, dict) else {}


def _liq(pair):
    liq = pair.get("liquidity") if isinstance(pair, dict) else None
    if isinstance(liq, dict):
        return as_number(liq.get("usd")) or 0
    return 0


def pick_best_pair(pairs, mint):
    pairs = [p for p in pairs if isinstance(p, dict)]
    matching = [p for p in pairs if _base(p).get("address") == mint and as_number(p.get("priceUsd")) is not None]
    pool = matching if matching else [p for p in pairs if _base(p).get("address") == mint]
    if not pool:
        return None
    return sorted(pool, key=_liq, reverse=True)[0]


def sol_price_from_pair(pair):
    price_usd = as_number(pair.get("priceUsd"))
    price_native = as_number(pair.get("priceNative"))
    if _quote(pair).get("address") == WRAPPED_SOL_MINT and price_usd is not None and price_native and price_native > 0:
        return price_usd / price_native
    if _base(pair).get("address") == WRAPPED_SOL_MINT and price_usd is not None:
        return price_usd
    return None


def fetch_coingecko_sol(client):
    payload = client.get_json(COINGECKO_SOL)
    if not isinstance(payload, dict):
        return None
    solana = payload.get("solana")
    return as_number(solana.get("usd")) if isinstance(solana, dict) else None


def fetch_token_market(client, mint):
    empty = {"name": None, "symbol": None, "price_usd": None, "price_native": None, "sol_price_usd": None}
    payload = client.get_json("%s/%s" % (DEXSCREENER_TOKENS, mint))
    pairs = payload if isinstance(payload, list) else []
    best = pick_best_pair(pairs, mint)

    sol_price = sol_price_from_pair(best) if best else None
    if sol_price is None:
        sol_payload = client.get_json("%s/%s" % (DEXSCREENER_TOKENS, WRAPPED_SOL_MINT))
        sol_pairs = sol_payload if isinstance(sol_payload, list) else []
        sol_best = pick_best_pair(sol_pairs, WRAPPED_SOL_MINT)
        sol_price = as_number(sol_best.get("priceUsd")) if sol_best else None
    if sol_price is None:
        sol_price = fetch_coingecko_sol(client)
    if not best:
        return dict(empty, sol_price_usd=sol_price)
    return {
        "name": _base(best).get("name"),
        "symbol": _base(best).get("symbol"),
        "price_usd": as_number(best.get("priceUsd")),
        "price_native": as_number(best.get("priceNative")),
        "sol_price_usd": sol_price,
    }
