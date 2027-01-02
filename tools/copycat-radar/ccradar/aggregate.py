"""Port of src/lib/aggregate.ts."""
from .jsutil import is_finite_number
from .official import normalize_ticker


def _num(value):
    return value if is_finite_number(value) else 0


def _get(obj, key):
    return obj.get(key) if isinstance(obj, dict) else None


def _token_matches_query(token, query_ticker):
    if not isinstance(token, dict) or not token or not query_ticker:
        return False
    sym = token.get("symbol")
    name = token.get("name")
    symbol = normalize_ticker(sym if isinstance(sym, str) else "")
    nm = normalize_ticker(name if isinstance(name, str) else "")
    return symbol == query_ticker or nm == query_ticker or query_ticker in nm


def _side(mint_obj, fallback):
    sym = mint_obj.get("symbol")
    name = mint_obj.get("name")
    symbol = sym if isinstance(sym, str) and sym else fallback
    nm = name if isinstance(name, str) and name else None
    if nm is None:
        nm = sym if isinstance(sym, str) and sym else fallback
    return {"mint": mint_obj.get("address"), "symbol": symbol, "name": nm}


def _pick_side(pair, focus_mint, query_ticker):
    base = _get(pair, "baseToken")
    quote = _get(pair, "quoteToken")
    if focus_mint:
        if isinstance(base, dict) and base.get("address") == focus_mint:
            return _side(base, "UNKNOWN")
        if isinstance(quote, dict) and quote.get("address") == focus_mint:
            return _side(quote, "UNKNOWN")
    if query_ticker:
        if _token_matches_query(base, query_ticker) and base.get("address"):
            return _side(base, query_ticker)
        if _token_matches_query(quote, query_ticker) and quote.get("address"):
            return _side(quote, query_ticker)
    if isinstance(base, dict) and base.get("address"):
        return _side(base, "UNKNOWN")
    return None


def _some_url(items):
    if not isinstance(items, list):
        return False
    for item in items:
        if isinstance(item, dict) and item.get("url"):
            return True
    return False


def aggregate_solana_pairs(pairs, focus_mint=None, query_ticker=None):
    query_ticker = normalize_ticker(query_ticker) if query_ticker else None
    by_mint = {}
    for pair in pairs:
        if not isinstance(pair, dict):
            chain = ""
        else:
            chain = pair.get("chainId")
            chain = chain if chain is not None else ""
        if not isinstance(chain, str) or chain.lower() != "solana":
            continue
        side = _pick_side(pair, focus_mint, query_ticker)
        if not side:
            continue
        liq = _get(pair, "liquidity")
        vol = _get(pair, "volume")
        liquidity = _num(_get(liq, "usd") if isinstance(liq, dict) else None)
        volume = _num(_get(vol, "h24") if isinstance(vol, dict) else None)
        created = pair.get("pairCreatedAt")
        created = created if is_finite_number(created) or isinstance(created, (int, float)) and not isinstance(created, bool) else None
        # JS: typeof pair.pairCreatedAt === "number" (NaN/Infinity kept)
        pc = pair.get("pairCreatedAt")
        created = pc if isinstance(pc, (int, float)) and not isinstance(pc, bool) else None
        info = pair.get("info")
        socials = isinstance(info, dict) and _some_url(info.get("socials"))
        website = isinstance(info, dict) and _some_url(info.get("websites"))
        dex_url = pair.get("url")
        dex_url = dex_url if dex_url is not None else None
        existing = by_mint.get(side["mint"])
        if existing is None:
            by_mint[side["mint"]] = {
                "mint": side["mint"],
                "symbol": side["symbol"],
                "name": side["name"],
                "liquidityUsd": liquidity,
                "volume24h": volume,
                "pairCreatedAt": created,
                "pairCount": 1,
                "hasSocials": bool(socials),
                "hasWebsite": bool(website),
                "dexUrl": dex_url,
                "rug": None,
                "rugError": None,
            }
            continue
        existing["liquidityUsd"] += liquidity
        existing["volume24h"] += volume
        existing["pairCount"] += 1
        existing["hasSocials"] = existing["hasSocials"] or bool(socials)
        existing["hasWebsite"] = existing["hasWebsite"] or bool(website)
        if created is not None and (existing["pairCreatedAt"] is None or created < existing["pairCreatedAt"]):
            existing["pairCreatedAt"] = created
        if not existing["dexUrl"] and dex_url:
            existing["dexUrl"] = dex_url
    return list(by_mint.values())


def looks_like_clone(token, original, query_ticker):
    if token["mint"] == original["mint"]:
        return False
    q = normalize_ticker(query_ticker)
    symbol = normalize_ticker(token["symbol"])
    name = normalize_ticker(token["name"])
    original_symbol = normalize_ticker(original["symbol"])
    original_name = normalize_ticker(original["name"])
    if q and (symbol == q or name == q or q in name):
        return True
    if symbol and symbol == original_symbol:
        return True
    if name and name == original_name:
        return True
    rug = token.get("rug")
    if isinstance(rug, dict) and rug.get("copycatFlag"):
        return True
    return False
