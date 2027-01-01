"""DexScreener / GeckoTerminal payload parsing (port of volume-xray web v2 src/lib/parse.ts + addresses.ts)."""
import datetime
import re

from .fmt import safe_number

GECKO_NETWORKS = {
    "solana": "solana", "ethereum": "eth", "eth": "eth", "bsc": "bsc", "polygon": "polygon_pos",
    "arbitrum": "arbitrum", "optimism": "optimism", "avalanche": "avax", "base": "base", "fantom": "ftm",
    "cronos": "cro", "blast": "blast", "linea": "linea", "zksync": "zksync", "mantle": "mantle", "scroll": "scroll",
    "sui": "sui-network", "ton": "ton", "tron": "tron", "aptos": "aptos", "near": "near", "pulsechain": "pulsechain",
    "sonic": "sonic", "berachain": "berachain", "unichain": "unichain",
}
POOL_RE = re.compile(r"^(?:0x[a-fA-F0-9]{40}|[1-9A-HJ-NP-Za-km-z]{32,64}|[a-zA-Z0-9]{8,128})$")
NETWORK_RE = re.compile(r"^[a-z0-9_-]{2,32}$")


def is_pool_address(v):
    v = (v or "").strip()
    if not v or len(v) > 128 or "/" in v or "\\" in v or ".." in v or ":" in v:
        return False
    return POOL_RE.match(v) is not None


def gecko_network_id(chain_id):
    key = (chain_id or "").strip().lower()
    return GECKO_NETWORKS.get(key, re.sub(r"[^a-z0-9_-]", "", key))


def _rec(v):
    return v if isinstance(v, dict) else None


def _sides(v):
    r = _rec(v)
    return {"buys": max(0, int(_js_round(safe_number((r or {}).get("buys"))))),
            "sells": max(0, int(_js_round(safe_number((r or {}).get("sells")))))}


def _js_round(x):
    import math
    return math.floor(x + 0.5)


def _liq(pair):
    return max(0, safe_number((_rec(pair.get("liquidity")) or {}).get("usd")))


def _tok(pair, key, field):
    v = (_rec(pair.get(key)) or {}).get(field)
    return v if isinstance(v, str) else ""


def extract_dex_pairs(payload):
    if isinstance(payload, list):
        return [p for p in payload if isinstance(p, dict)]
    if not isinstance(payload, dict):
        return []
    for key in ("pairs", "data"):
        if isinstance(payload.get(key), list):
            return [p for p in payload[key] if isinstance(p, dict)]
    if isinstance(payload.get("pairAddress"), str):
        return [payload]
    return []


def pick_top_liquidity_pair(pairs, mint):
    if not pairs:
        return None
    needle = mint.lower()
    matching = [p for p in pairs if _tok(p, "baseToken", "address").lower() == needle
                or _tok(p, "quoteToken", "address").lower() == needle
                or (not _tok(p, "baseToken", "address") and not _tok(p, "quoteToken", "address"))]
    pool = matching or pairs
    ranked = sorted(pool, key=lambda p: (0 if _tok(p, "baseToken", "address").lower() == needle else 1, -_liq(p)))
    return ranked[0]


def parse_market_snapshot(payload, mint):
    pair = pick_top_liquidity_pair(extract_dex_pairs(payload), mint)
    if not pair:
        return None
    pair_address = pair.get("pairAddress") if isinstance(pair.get("pairAddress"), str) else ""
    if not pair_address:
        return None
    base = _tok(pair, "baseToken", "address")
    quote = _tok(pair, "quoteToken", "address")
    mint_is_quote = quote.lower() == mint.lower() and base.lower() != mint.lower()
    key = "quoteToken" if mint_is_quote else "baseToken"
    vol = _rec(pair.get("volume")) or {}
    tx = _rec(pair.get("txns")) or {}
    raw_price = pair.get("priceUsd")
    price = None if raw_price is None or raw_price == "" else safe_number(raw_price, float("nan"))
    import math
    return {
        "chainId": pair.get("chainId") if isinstance(pair.get("chainId"), str) else "unknown",
        "dexId": pair.get("dexId") if isinstance(pair.get("dexId"), str) else "unknown",
        "pairAddress": pair_address,
        "tokenAddress": _tok(pair, key, "address") or mint,
        "tokenName": _tok(pair, key, "name") or "Unknown token",
        "tokenSymbol": _tok(pair, key, "symbol") or "TOKEN",
        "priceUsd": price if price is not None and math.isfinite(price) else None,
        "liquidityUsd": _liq(pair),
        "volume": {k: max(0, safe_number(vol.get(k))) for k in ("m5", "h1", "h6", "h24")},
        "txns": {k: _sides(tx.get(k)) for k in ("m5", "h1", "h6", "h24")},
        "pairUrl": pair.get("url") if isinstance(pair.get("url"), str) else None,
        "mintIsQuote": mint_is_quote,
    }


def merge_market_payloads(payloads, mint):
    pairs = []
    for p in payloads:
        pairs.extend(extract_dex_pairs(p))
    if not pairs:
        return None
    return parse_market_snapshot(pairs, mint)


def _timestamp(v):
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        import math
        if not math.isfinite(v):
            return None
        return v * 1000 if v < 1e12 else v
    if isinstance(v, str) and v.strip():
        try:
            n = float(v)
            import math
            if math.isfinite(n):
                return n * 1000 if n < 1e12 else n
        except ValueError:
            pass
        try:
            s = v.strip().replace("Z", "+00:00")
            dt = datetime.datetime.fromisoformat(s)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=datetime.timezone.utc)
            return dt.timestamp() * 1000
        except ValueError:
            return None
    return None


def parse_gecko_trades(payload):
    if isinstance(payload, list):
        rows = payload
    elif isinstance(payload, dict):
        rows = payload.get("data") if isinstance(payload.get("data"), list) else (
            payload.get("trades") if isinstance(payload.get("trades"), list) else [])
    else:
        rows = []
    trades = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        a = row.get("attributes") if isinstance(row.get("attributes"), dict) else row
        wallet = a.get("tx_from_address") if isinstance(a.get("tx_from_address"), str) and a.get("tx_from_address") \
            else (a.get("wallet") if isinstance(a.get("wallet"), str) else "")
        side_raw = a.get("kind", a.get("side"))
        side = side_raw.lower() if isinstance(side_raw, str) and side_raw.lower() in ("buy", "sell") else None
        vol = safe_number(a.get("volume_in_usd", a.get("volumeUsd")), float("nan"))
        import math
        ts = _timestamp(a.get("block_timestamp", a.get("timestamp")))
        if not wallet or not side or not math.isfinite(vol) or vol < 0 or ts is None:
            continue
        trades.append({"wallet": wallet, "side": side, "volumeUsd": vol, "timestamp": ts,
                       "txHash": a.get("tx_hash") if isinstance(a.get("tx_hash"), str) else None})
    trades.sort(key=lambda t: t["timestamp"])
    return trades[-300:]
