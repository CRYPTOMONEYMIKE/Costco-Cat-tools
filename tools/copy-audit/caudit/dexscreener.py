"""Faithful port of the Copy-Trader Wallet Audit web app src/lib/dexscreener.ts.

Transport: GET_IMPL(url) -> net.HttpResult. Default is the live HTTPS GET."""
import math

from . import net

SOL_MINT = "So11111111111111111111111111111111111111112"
GET_IMPL = None


class DexError(Exception):
    pass


def _get(url):
    f = GET_IMPL or net.http_get_json
    return f(url)


def fetch_json(url):
    res = _get(url)
    if res.error or not (200 <= res.status < 300):
        if res.status and not (200 <= res.status < 300):
            raise DexError("DexScreener HTTP %d" % res.status)
        raise DexError("DexScreener request failed")
    if res.bad_json:
        raise DexError("bad json")
    return res.body


def pairs_from(payload):
    if not payload or not isinstance(payload, dict):
        return []
    pairs = payload.get("pairs")
    return pairs if isinstance(pairs, list) else []


def _liq(pair):
    if not isinstance(pair, dict):
        return 0
    lq = pair.get("liquidity")
    if isinstance(lq, dict) and lq.get("usd") is not None:
        return lq["usd"]
    return 0


def _tok(pair, key, field):
    t = pair.get(key) if isinstance(pair, dict) else None
    return t.get(field) if isinstance(t, dict) else None


def best_pair(pairs, mint):
    sol = [p for p in pairs if isinstance(p, dict) and p.get("chainId") == "solana"]
    matched = [p for p in sol if _tok(p, "baseToken", "address") == mint or _tok(p, "quoteToken", "address") == mint]
    pool = matched if len(matched) > 0 else sol
    ordered = sorted(pool, key=lambda p: -_num_or_zero(_liq(p)))
    return ordered[0] if ordered else None


def _num_or_zero(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


def js_number(v):
    """JavaScript Number(x) for the values DexScreener returns."""
    if v is None:
        return 0.0 if v is None else v
    if isinstance(v, bool):
        return 1.0 if v else 0.0
    if isinstance(v, (int, float)):
        return float(v)
    if isinstance(v, str):
        s = v.strip()
        if s == "":
            return 0.0
        try:
            return float(s)
        except ValueError:
            return math.nan
    return math.nan


def fetch_sol_price_usd():
    try:
        payload = fetch_json("https://api.dexscreener.com/latest/dex/tokens/" + SOL_MINT)
        pair = best_pair(pairs_from(payload), SOL_MINT)
        price = js_number(pair.get("priceUsd") if pair is not None and pair.get("priceUsd") is not None else 0)
        return price if price > 0 else 150
    except Exception:  # noqa: BLE001
        return 150


def fetch_token_markets(mints):
    unique = list(dict.fromkeys([m for m in mints if m]))
    out = {}
    for i in range(0, len(unique), 8):
        for mint in unique[i:i + 8]:
            try:
                payload = fetch_json("https://api.dexscreener.com/latest/dex/tokens/" + mint)
                pair = best_pair(pairs_from(payload), mint)
                if not pair:
                    continue
                base_is_mint = _tok(pair, "baseToken", "address") == mint
                key = "baseToken" if base_is_mint else "quoteToken"
                price = js_number(pair.get("priceUsd") if pair.get("priceUsd") is not None else 0)
                sym = _tok(pair, key, "symbol")
                name = _tok(pair, key, "name")
                mc = pair.get("marketCap")
                if mc is None:
                    mc = pair.get("fdv")
                lq = pair.get("liquidity")
                out[mint] = {
                    "mint": mint,
                    "symbol": sym or mint[:4],
                    "name": name or sym or mint[:6],
                    "priceUsd": price if math.isfinite(price) else 0,
                    "marketCapUsd": mc,
                    "liquidityUsd": lq.get("usd") if isinstance(lq, dict) else None,
                }
            except Exception:  # noqa: BLE001,S112  # nosec B112 - missing metadata should not fail the whole scan (same as web app)
                continue
    return out
