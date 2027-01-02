"""stable-peg: main API. "Is my dollar coin still worth $1?"

    from speg.check import check, overview
    result = check("USDC")            # ticker -> peg status + copies using the same ticker
    result = check("<mint address>")  # exact token -> peg status
    result = overview()               # all known Solana stablecoins at a glance

Never raises for bad input or network failure; problems are reported in the result.
"""
import re

from . import coins as C
from . import net as NET

# Deviation from the peg (percent) -> status
ON_PEG = 0.5
SLIGHT = 1.0
OFF = 3.0
THIN_LIQUIDITY_USD = 100_000
MAX_COPIES = 8

BASE58_RE = re.compile(r"^[1-9A-HJ-NP-Za-km-z]{32,44}$")
TICKER_RE = re.compile(r"^\$?[A-Za-z][A-Za-z0-9.\-]{0,14}$")
OVERVIEW_WORDS = {"", "all", "list", "overview", "stables", "stablecoins"}


def parse_input(text):
    raw = str(text or "").strip()
    raw = re.sub(r"\s+", " ", raw)[:80]
    low = raw.lower()
    if low in OVERVIEW_WORDS:
        return {"kind": "overview", "input": raw}
    if BASE58_RE.match(raw):
        return {"kind": "mint", "mint": raw, "input": raw}
    up = raw.upper().lstrip("$")
    up = C.ALIASES.get(up, up)
    if up in C.BY_SYMBOL:
        return {"kind": "ticker", "symbol": C.BY_SYMBOL[up]["symbol"], "input": raw}
    if TICKER_RE.match(raw):
        return {"kind": "unknown_ticker", "symbol": raw.lstrip("$").upper(), "input": raw}
    return {"kind": "invalid", "reason": "not a ticker or mint", "input": raw}


def classify(dev_pct):
    """dev_pct = (price / target - 1) * 100. Returns status key."""
    if dev_pct is None:
        return "unknown"
    a = round(abs(dev_pct), 6)   # avoid float noise right on a band edge (e.g. 3.0000000000000018)
    side = "below" if dev_pct < 0 else "above"
    if a <= ON_PEG:
        return "on_peg"
    if a <= SLIGHT:
        return "slightly_" + side
    if a <= OFF:
        return "off_" + side
    return "depeg_" + side


def _pct(price, target):
    if price is None or not target:
        return None
    return (price / target - 1.0) * 100.0


def _llama_info(llama_id, llama):
    if not llama_id or not llama:
        return None
    a = llama.get(str(llama_id))
    if not a:
        return None
    sol = ((a.get("chainCirculating") or {}).get("Solana") or {}).get("current") or {}
    sol_amt = None
    for v in sol.values():
        sol_amt = NET._num(v)
        break
    return {"price": NET._num(a.get("price")), "mechanism": a.get("pegMechanism"),
            "peg_type": a.get("pegType"), "solana_supply": sol_amt, "name": a.get("name")}


def _is_verified(tok):
    tags = tok.get("tags") or []
    return bool(tok.get("isVerified")) or "verified" in tags


def _copies(symbol, real_mint, search_results):
    """Tokens from Jupiter search that use the same ticker (or a very close one) but are not the real mint."""
    out = []
    sym = symbol.upper()
    for t in search_results or []:
        mint = t.get("id")
        tsym = str(t.get("symbol") or "").upper().lstrip("$")
        if not mint or mint == real_mint:
            continue
        if tsym != sym:
            continue
        known = C.BY_MINT.get(mint)
        out.append({
            "mint": mint, "symbol": t.get("symbol"), "name": t.get("name"),
            "price": NET._num(t.get("usdPrice")), "liquidity": NET._num(t.get("liquidity")),
            "verified": _is_verified(t), "holders": t.get("holderCount"),
            "known_other": known["name"] if known else None,
        })
    out.sort(key=lambda x: -(x["liquidity"] or 0))
    return out


def _token_from_search(mint, results):
    for t in results or []:
        if t.get("id") == mint:
            return t
    return None


def _price_for(mint, prices, tok):
    p = (prices or {}).get(mint) or {}
    price = p.get("usdPrice")
    liq = p.get("liquidity")
    if price is None and tok is not None:
        price = NET._num(tok.get("usdPrice"))
    if liq is None and tok is not None:
        liq = NET._num(tok.get("liquidity"))
    return price, liq, p.get("priceChange24h")


def _evaluate(coin, price, liq, llama_info, eur_rate):
    """Work out target, deviation and status for one coin."""
    ev = {"target_usd": None, "deviation_pct": None, "status": "unknown", "thin": False, "notes": []}
    kind = coin.get("kind", "stable")
    peg = coin.get("peg", "USD")
    if price is None:
        ev["notes"].append("No live price was available for this token.")
        return ev
    if kind == "yield":
        ev["status"] = "yield"
        ev["target_usd"] = 1.0
        ev["deviation_pct"] = _pct(price, 1.0)
        return ev
    if peg == "EUR":
        if eur_rate:
            ev["target_usd"] = eur_rate
        else:
            ev["notes"].append("Could not get the euro-to-dollar rate, so the euro peg could not be checked.")
            return ev
    else:
        ev["target_usd"] = 1.0
    dev = _pct(price, ev["target_usd"])
    ev["deviation_pct"] = dev
    ev["status"] = classify(dev)
    if liq is not None and liq < THIN_LIQUIDITY_USD:
        ev["thin"] = True
    lp = (llama_info or {}).get("price")
    if lp is not None and price:
        gap = abs(lp / price - 1.0) * 100.0
        ev["source_gap_pct"] = gap
        if gap > 1.0:
            ev["notes"].append("Jupiter and DefiLlama prices differ by %.2f%%, so treat the price with care." % gap)
    return ev


def _fetch_common(need_eur=False, fetch=None):
    f = fetch or {}
    llama, llama_err = None, None
    try:
        llama = (f.get("llama") or NET.llama_stables)()
    except NET.NetError as e:
        llama_err = str(e)
    eur, eur_err = None, None
    if need_eur:
        try:
            eur = (f.get("eur") or NET.eur_usd)()
        except NET.NetError as e:
            eur_err = str(e)
    return llama, llama_err, eur, eur_err


def overview(fetch=None):
    f = fetch or {}
    res = {"ok": False, "kind": "overview", "coins": [], "errors": []}
    mints = [c["mint"] for c in C.COINS]
    prices = {}
    try:
        prices = (f.get("prices") or NET.jup_prices)(mints)
    except NET.NetError as e:
        res["errors"].append("Jupiter prices unavailable: %s" % e)
    llama, llama_err, eur, eur_err = _fetch_common(need_eur=True, fetch=f)
    if llama_err:
        res["errors"].append("DefiLlama unavailable: %s" % llama_err)
    if eur_err:
        res["errors"].append("EUR/USD rate unavailable: %s" % eur_err)
    any_price = False
    for c in C.COINS:
        li = _llama_info(c.get("llama"), llama)
        price, liq, ch = _price_for(c["mint"], prices, None)
        src = "Jupiter"
        if price is None and li and li.get("price") is not None and c.get("kind") == "stable":
            price, src = li["price"], "DefiLlama"
        if price is not None:
            any_price = True
        ev = _evaluate(c, price, liq, li, eur)
        res["coins"].append(dict(c, price=price, liquidity=liq, change24h=ch, price_source=src if price is not None else None,
                                 llama=li, **ev))
    res["eur_usd"] = eur
    res["ok"] = any_price
    if not any_price:
        res["status"] = "error"
    return res


def check(text, copies=True, fetch=None):
    f = fetch or {}
    p = parse_input(text)
    if p["kind"] == "overview":
        return overview(fetch=f)
    res = {"ok": False, "kind": p["kind"], "input": p["input"]}
    if p["kind"] == "invalid":
        res["reason"] = p["reason"]
        return res

    search = f.get("search") or NET.jup_search
    prices_fn = f.get("prices") or NET.jup_prices

    if p["kind"] == "ticker":
        coin = dict(C.BY_SYMBOL[p["symbol"].upper()])
        mint = coin["mint"]
    elif p["kind"] == "mint":
        mint = p["mint"]
        coin = dict(C.BY_MINT.get(mint) or {})
    else:
        coin, mint = {}, None

    # Jupiter search: token info + copies with the same ticker
    results, search_err = None, None
    query = mint if mint else p.get("symbol")
    try:
        results = search(query)
    except NET.NetError as e:
        search_err = str(e)

    if p["kind"] == "unknown_ticker":
        # Not a known stablecoin ticker: look for a verified token with this exact ticker.
        sym = p["symbol"]
        exact = [t for t in (results or []) if str(t.get("symbol") or "").upper().lstrip("$") == sym]
        verified = [t for t in exact if _is_verified(t)]
        if not exact:
            res.update(kind="unknown_ticker", symbol=sym, status="not_found" if results is not None else "error")
            return res
        pick = max(verified or exact, key=lambda t: NET._num(t.get("liquidity")) or 0)
        mint = pick.get("id")
        coin = dict(C.BY_MINT.get(mint) or {})
        if not coin:
            tags = pick.get("tags") or []
            price_pick = NET._num(pick.get("usdPrice"))
            stable_tag = "stable" in tags or (price_pick is not None and 0.9 <= price_pick <= 1.1)
            coin = {"symbol": pick.get("symbol") or sym, "name": pick.get("name") or sym, "mint": mint,
                    "peg": "USD", "kind": "stable" if stable_tag else "unknown", "llama": None,
                    "major": False, "known": False}
        res["kind"] = "ticker"
        res["symbol_query"] = sym

    tok = _token_from_search(mint, results)
    if tok is None and results is not None and p["kind"] == "mint" and not coin:
        # search by mint returned nothing -> token unknown to Jupiter
        tok = None

    prices, price_err = {}, None
    try:
        prices = prices_fn([mint]) if mint else {}
    except NET.NetError as e:
        price_err = str(e)

    llama, llama_err, eur, eur_err = _fetch_common(need_eur=(coin.get("peg") == "EUR"), fetch=f)
    li = _llama_info(coin.get("llama"), llama)
    price, liq, ch = _price_for(mint, prices, tok)
    src = "Jupiter"
    if price is None and li and li.get("price") is not None:
        price, src = li["price"], "DefiLlama"

    if not coin:
        if tok is None and price is None:
            res.update(kind="mint", mint=mint, status="not_found" if (results is not None or not search_err) else "error")
            if search_err and price_err:
                res["status"] = "error"
            return res
        tags = (tok or {}).get("tags") or []
        near_dollar = price is not None and 0.9 <= price <= 1.1
        coin = {"symbol": (tok or {}).get("symbol") or "?", "name": (tok or {}).get("name") or "Unknown token",
                "mint": mint, "peg": "USD", "kind": "stable" if ("stable" in tags or near_dollar) else "unknown",
                "llama": None,
                "major": False, "known": False}
    coin.setdefault("known", True)

    if price is None and price_err and search_err and not li:
        res.update(status="error", mint=mint)
        return res

    ev = _evaluate(coin, price, liq, li, eur)
    res.update(ok=True, coin=coin, mint=mint, price=price, liquidity=liq, change24h=ch,
               price_source=src if price is not None else None, llama=li, eur_usd=eur,
               verified=_is_verified(tok) if tok is not None else (True if coin.get("known") else None),
               token_name=(tok or {}).get("name"), errors=[], **ev)
    for e, label in ((search_err, "Jupiter search"), (price_err, "Jupiter price"), (llama_err, "DefiLlama"),
                     (eur_err, "EUR/USD rate")):
        if e:
            res["errors"].append("%s unavailable: %s" % (label, e))

    # Is this mint a copy of a known stablecoin ticker?
    real = C.BY_SYMBOL.get(str(coin.get("symbol") or "").upper().lstrip("$"))
    res["copy_of"] = None
    if real and real["mint"] != mint:
        res["copy_of"] = {"symbol": real["symbol"], "mint": real["mint"], "name": real["name"]}

    res["copies"] = None
    if copies and coin.get("symbol") and coin.get("symbol") != "?":
        sym = str(coin["symbol"]).lstrip("$")
        sres = results
        if p["kind"] == "mint" or (results is not None and mint and query == mint):
            try:
                sres = search(sym)
            except NET.NetError:
                sres = None
        if sres is not None:
            real_mint = real["mint"] if real else mint
            res["copies"] = [c for c in _copies(sym, real_mint, sres) if c["mint"] != mint]
            res["copies_total"] = len(res["copies"])
            res["copies"] = res["copies"][:MAX_COPIES]
    return res
