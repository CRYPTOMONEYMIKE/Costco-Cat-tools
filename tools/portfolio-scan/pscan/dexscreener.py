"""DexScreener payload mapping, port of portfolio-scan v3 web src/lib/dexscreener.ts."""
import math

from .constants import DEXSCREENER_BATCH_SIZE
from .jsnum import js_number


def _as_number(value):
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)) and math.isfinite(value):
        return value
    if isinstance(value, str) and value.strip():
        n = js_number(value)
        return n if math.isfinite(n) else None
    return None


def chunk_mints(mints, size=DEXSCREENER_BATCH_SIZE):
    unique = list(dict.fromkeys([m for m in mints if m]))
    return [unique[i:i + size] for i in range(0, len(unique), size)]


def normalize_dex_payload(payload):
    if isinstance(payload, list):
        return {"pairs": payload}
    if isinstance(payload, dict) and isinstance(payload.get("pairs"), list):
        return payload
    return {"pairs": []}


def empty_market(mint, resolved):
    return {"mint": mint, "priceUsd": None, "liquidityUsd": None, "pairAddress": None, "dexId": None,
            "symbol": None, "name": None, "url": None, "resolved": resolved}


def _get(obj, *keys):
    cur = obj
    for k in keys:
        if not isinstance(cur, dict):
            return None
        cur = cur.get(k)
    return cur


def _liq(pair):
    v = _get(pair, "liquidity", "usd")
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) else 0


def pick_best_market(mint, pairs, resolved=True):
    matches = [p for p in pairs if isinstance(p, dict) and p.get("chainId") == "solana"
               and _get(p, "baseToken", "address") == mint]
    matches.sort(key=lambda p: -_liq(p))
    best = matches[0] if matches else None
    if not best:
        return empty_market(mint, resolved)
    return {
        "mint": mint,
        "priceUsd": _as_number(best.get("priceUsd")),
        "liquidityUsd": _as_number(_get(best, "liquidity", "usd")),
        "pairAddress": best["pairAddress"] if best.get("pairAddress") is not None else None,
        "dexId": best["dexId"] if best.get("dexId") is not None else None,
        "symbol": _get(best, "baseToken", "symbol") if _get(best, "baseToken", "symbol") is not None else None,
        "name": _get(best, "baseToken", "name") if _get(best, "baseToken", "name") is not None else None,
        "url": best["url"] if best.get("url") is not None else None,
        "resolved": True,
    }


def mint_returned_in_batch(mint, pairs):
    return any(isinstance(p, dict) and p.get("chainId") == "solana" and
               (_get(p, "baseToken", "address") == mint or _get(p, "quoteToken", "address") == mint)
               for p in pairs)


def map_dexscreener_batch(mints, payload):
    pairs = normalize_dex_payload(payload).get("pairs") or []
    out = {}
    for mint in mints:
        returned = mint_returned_in_batch(mint, pairs)
        out[mint] = pick_best_market(mint, pairs, returned)
    return out


def map_dexscreener_single(mint, payload):
    pairs = normalize_dex_payload(payload).get("pairs") or []
    # A successful single-mint response, including HTTP 200 [], confirms the lookup.
    return pick_best_market(mint, pairs, True)


def missing_mints(mints, markets):
    out = []
    for mint in mints:
        market = markets.get(mint)
        if (not market or market.get("resolved") is False or
                (market.get("priceUsd") is None and market.get("liquidityUsd") is None
                 and market.get("resolved") is not True)):
            out.append(mint)
    return out


def dexscreener_url(mints):
    return "https://api.dexscreener.com/tokens/v1/solana/" + ",".join(mints)
