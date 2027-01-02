"""SOL and token USD prices from DexScreener (port of rent-reclaim web lib/price.ts)."""
import math

from .constants import DEXSCREENER_SOL, SOL_USD_FALLBACK
from .jsnum import js_number

DEXSCREENER_TOKENS = "https://api.dexscreener.com/latest/dex/tokens/"


def _num_or(v, default):
    return default if v is None else v


def pick_sol_usdc_price(pairs):
    candidates = []
    for pair in pairs or []:
        if not isinstance(pair, dict) or pair.get("chainId") != "solana":
            continue
        quote = pair.get("quoteToken") if isinstance(pair.get("quoteToken"), dict) else {}
        if str(_num_or(quote.get("symbol"), "")).upper() != "USDC":
            continue
        liq_obj = pair.get("liquidity") if isinstance(pair.get("liquidity"), dict) else {}
        candidates.append({
            "usd": js_number(pair.get("priceUsd")),
            "liquidity": _num_or(liq_obj.get("usd"), 0),
            "pair": "%s SOL/USDC" % _num_or(pair.get("dexId"), "dex"),
        })
    candidates = [c for c in candidates if isinstance(c["usd"], float) and math.isfinite(c["usd"]) and c["usd"] > 0]
    # JS sort is stable; ties keep input order.
    candidates.sort(key=lambda c: -c["liquidity"] if isinstance(c["liquidity"], (int, float)) else 0)
    if not candidates:
        return None
    return candidates[0]


def fetch_sol_usd(transport):
    """transport(url) -> parsed JSON (raises on failure)."""
    try:
        body = transport(DEXSCREENER_SOL)
        pairs = body.get("pairs") if isinstance(body, dict) else None
        picked = pick_sol_usdc_price(pairs or [])
        if not picked:
            raise ValueError("no SOL/USDC pair")
        return {"usd": picked["usd"], "source": "dexscreener", "pair": picked["pair"]}
    except Exception:
        return {"usd": SOL_USD_FALLBACK, "source": "fallback", "pair": None}


def fetch_mint_prices(mints, transport):
    unique = list(dict.fromkeys(mints))[:30]
    if not unique:
        return {}
    try:
        body = transport(DEXSCREENER_TOKENS + ",".join(unique))
        if not isinstance(body, dict):
            return {}
        best = {}
        for pair in body.get("pairs") or []:
            if not isinstance(pair, dict) or pair.get("chainId") != "solana":
                continue
            base = pair.get("baseToken") if isinstance(pair.get("baseToken"), dict) else {}
            mint = base.get("address")
            usd = js_number(pair.get("priceUsd"))
            liq_obj = pair.get("liquidity") if isinstance(pair.get("liquidity"), dict) else {}
            liquidity = _num_or(liq_obj.get("usd"), 0)
            if not mint or not math.isfinite(usd) or usd <= 0:
                continue
            if mint not in best or liquidity > best[mint]["liquidity"]:
                best[mint] = {"usd": usd, "liquidity": liquidity}
        return {mint: row["usd"] for mint, row in best.items()}
    except Exception:
        return {}
