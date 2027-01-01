"""Faithful port of the bubble-xray web app src/lib/dexscreener.ts."""
import math

from .format import encode_uri_component


def match_base_token_pairs(pairs, mint):
    if not pairs or not mint or not isinstance(pairs, list):
        return []
    out = []
    for pair in pairs:
        if not isinstance(pair, dict):
            continue
        base = pair.get("baseToken")
        if pair.get("chainId") == "solana" and isinstance(base, dict) and base.get("address") == mint:
            out.append(pair)
    return out


def _as_number(value):
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        n = 1.0 if value else 0.0
    elif isinstance(value, (int, float)):
        n = value
    elif isinstance(value, str):
        try:
            n = float(value.strip()) if value.strip() else 0.0
        except ValueError:
            return None
    else:
        return None
    return n if math.isfinite(n) else None


def _liq(pair):
    liq = pair.get("liquidity")
    if isinstance(liq, dict):
        v = liq.get("usd")
        return v if v is not None else 0
    return 0


def _vol(pair):
    vol = pair.get("volume")
    if isinstance(vol, dict):
        v = vol.get("h24")
        return v if v is not None else 0
    return 0


def _num_or0(v):
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return v
    try:
        return float(v)
    except (TypeError, ValueError):
        return math.nan


def summarize_dex_market(payload, mint):
    pairs = payload.get("pairs") if isinstance(payload, dict) else None
    matched = match_base_token_pairs(pairs, mint)
    if len(matched) == 0:
        return {"priceUsd": None, "liquidityUsd": 0, "marketCap": None, "volume24h": None,
                "pairCount": 0, "dexId": None, "pairAddress": None}
    ranked = sorted(matched, key=lambda p: -_num_or0(_liq(p)))
    best = ranked[0]
    liquidity = 0
    volume = 0
    for pair in matched:
        liquidity = liquidity + _num_or0(_liq(pair))
        volume = volume + _num_or0(_vol(pair))
    mc = best.get("marketCap")
    if mc is None:
        mc = best.get("fdv")
    if mc is None:
        mc = None
    return {
        "priceUsd": _as_number(best.get("priceUsd")),
        "liquidityUsd": liquidity,
        "marketCap": mc,
        "volume24h": volume,
        "pairCount": len(matched),
        "dexId": best.get("dexId"),
        "pairAddress": best.get("pairAddress"),
    }


def dex_token_url(mint):
    return "https://api.dexscreener.com/latest/dex/tokens/" + encode_uri_component(mint)
