"""Volume X-Ray lookup flow: input guard -> resolve ticker / mint / pool -> market + recent trades -> analysis."""
from .detectors import LIMITED_TAPE_TRADES
from .guard import inspect_volume_input
from .net import NetworkUnavailableError, NotFoundError
from .parse import extract_dex_pairs, gecko_network_id, merge_market_payloads, parse_gecko_trades, parse_market_snapshot
from .scenarios import run_scenario
from .score import analyze_tape

MAX_TICKER_CHOICES = 4


def _pairs_for_mint(client, mint, chain):
    payloads, errors, reached = [], [], False
    if chain == "solana":
        try:
            payloads.append(client.dex_solana(mint))
            reached = True
        except NotFoundError:
            reached = True
        except NetworkUnavailableError as e:
            errors.append(str(e))
    try:
        payloads.append(client.dex_any(mint))
        reached = True
    except NotFoundError:
        reached = True
    except NetworkUnavailableError as e:
        errors.append(str(e))
    return payloads, errors, reached


def _pair_lookup(client, address, chain):
    try:
        payload = client.dex_pair(address, "solana" if chain == "solana" else "ethereum")
    except (NetworkUnavailableError, NotFoundError):
        return None
    pairs = extract_dex_pairs(payload)
    for p in pairs:
        if str(p.get("pairAddress", "")).lower() == address.lower():
            base = ((p.get("baseToken") or {}).get("address")) or ""
            if base:
                snap = parse_market_snapshot([p], base)
                if snap:
                    snap["pastedPool"] = True
                    return snap
    return None


def _num(v):
    try:
        f = float(v or 0)
    except (TypeError, ValueError):
        return 0.0
    return f if f == f else 0.0


def _resolve_ticker_jup(client, ticker):
    rows = client.jup_search(ticker)
    if not isinstance(rows, list):
        raise NetworkUnavailableError("unexpected Jupiter response")
    want = ticker.lower()
    out = []
    for t in rows:
        if not isinstance(t, dict) or not isinstance(t.get("id"), str):
            continue
        sym = str(t.get("symbol") or "")
        if sym.lstrip("$").lower() != want:
            continue
        tags = t.get("tags") if isinstance(t.get("tags"), list) else []
        verified = bool(t.get("isVerified")) or "verified" in tags
        out.append({"mint": t["id"], "symbol": sym, "name": str(t.get("name") or ""), "verified": verified,
                    "liq": _num(t.get("liquidity")), "source": "jupiter"})
    out.sort(key=lambda r: (0 if r["verified"] else 1, -r["liq"]))
    return out


def _resolve_ticker_dex(client, ticker):
    """Fallback: DexScreener search, Solana pairs where the token is the BASE token, ranked by total 24h volume
    (liquidity alone is misleading: copycat pools can show huge fake liquidity with almost no trading)."""
    payload = client.dex_search(ticker)
    want = ticker.lower()
    best = {}
    for p in extract_dex_pairs(payload):
        if p.get("chainId") != "solana":
            continue
        tok = p.get("baseToken") or {}
        sym = str(tok.get("symbol") or "")
        addr = str(tok.get("address") or "")
        if not addr or sym.lstrip("$").lower() != want:
            continue
        row = best.setdefault(addr, {"mint": addr, "symbol": sym, "name": str(tok.get("name") or ""),
                                     "verified": False, "liq": 0.0, "vol": 0.0, "source": "dexscreener"})
        row["liq"] = max(row["liq"], _num((p.get("liquidity") or {}).get("usd")))
        row["vol"] += _num((p.get("volume") or {}).get("h24"))
    return sorted(best.values(), key=lambda r: (-r["vol"], -r["liq"]))


def resolve_ticker(client, ticker):
    """Return (picked, alternatives). Jupiter first (verified + liquidity), DexScreener fallback."""
    rows = None
    try:
        rows = _resolve_ticker_jup(client, ticker)
    except (NetworkUnavailableError, NotFoundError):
        rows = None
    if not rows:
        rows = _resolve_ticker_dex(client, ticker)
    if not rows:
        return None
    return rows[0], rows[1:MAX_TICKER_CHOICES + 1]


def run_check(raw, client):
    g = inspect_volume_input(raw)
    if not g["ok"]:
        return {"kind": "secret-blocked" if g["refused_private"] else "bad-input", "reason": g["reason"]}
    if g["kind"] == "usage":
        return {"kind": "usage"}
    if g["kind"] == "scenario":
        if g["scenario"] == "list":
            return {"kind": "scenario-list"}
        return {"kind": "result", "result": run_scenario(g["scenario"]), "scenario": True}
    ticker_info = None
    if g["kind"] == "ticker":
        try:
            found = resolve_ticker(client, g["ticker"])
        except (NetworkUnavailableError, NotFoundError):
            return {"kind": "unavailable", "what": "ticker search"}
        if not found:
            return {"kind": "ticker-not-found", "ticker": g["ticker"]}
        ticker_info = {"ticker": g["ticker"], "picked": found[0], "others": found[1]}
        mint, chain = found[0]["mint"], "solana"
    else:
        mint, chain = g["address"], g["chain"]

    payloads, errors, reached = _pairs_for_mint(client, mint, chain)
    market = merge_market_payloads(payloads, mint) if payloads else None
    pool_mode = False
    if market is None and g["kind"] == "address":
        market = _pair_lookup(client, mint, chain)
        pool_mode = market is not None
    if market is None:
        if not reached and errors:
            return {"kind": "unavailable", "what": "market data"}
        return {"kind": "not-found", "address": mint, "ticker": ticker_info}

    trades, trades_failed = [], False
    try:
        trades = parse_gecko_trades(client.gecko_trades(gecko_network_id(market["chainId"]), market["pairAddress"]))
    except (NetworkUnavailableError, NotFoundError):
        trades_failed = True
    limited = len(trades) < LIMITED_TAPE_TRADES
    result = analyze_tape(trades, market, source="live", token_label=market.get("tokenSymbol"),
                          token_address=market.get("tokenAddress"), limited_tape=limited)
    return {"kind": "result", "result": result, "scenario": False, "ticker": ticker_info, "poolMode": pool_mode,
            "tradesFailed": trades_failed, "query": mint}
