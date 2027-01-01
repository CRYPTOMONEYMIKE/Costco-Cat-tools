"""Read-only network client for honest-bags.

Fixed allow-listed public hosts only, https only, redirects refused, per-request timeouts (9 s, quotes 7 s:
v1 should-fix #6), response size caps, short caches. Only read methods are used:
  - Solana RPC: getBalance, getTokenAccountsByOwner (jsonParsed)
  - CoinGecko SOL price, DexScreener token prices, Jupiter price v3, Jupiter swap quote (price quote only, no swap)
The wallet address only ever goes into a JSON-RPC param after it has been validated as a 32-byte public key.
No API keys.

RPC note (Dec 25 2026): the web v2 hosts no longer serve getTokenAccountsByOwner without a token
(pocket: "excluded from account secondary indexes", publicnode: "Indexed requests require a personal token"),
so token accounts are read from api.mainnet-beta.solana.com first, then pocket as a fallback.
"""
import json
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

MAINNET_RPC = "api.mainnet-beta.solana.com"
POCKET_RPC = "solana.api.pocket.network"
PUBLICNODE_RPC = "solana-rpc.publicnode.com"
COINGECKO = "api.coingecko.com"
DEXSCREENER = "api.dexscreener.com"
JUPITER = "lite-api.jup.ag"
ALLOWED_HOSTS = {MAINNET_RPC, POCKET_RPC, PUBLICNODE_RPC, COINGECKO, DEXSCREENER, JUPITER}

SPL_PROGRAM = "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA"
SPL_2022_PROGRAM = "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb"
SOL_MINT = "So11111111111111111111111111111111111111112"

FETCH_TIMEOUT = 9
QUOTE_TIMEOUT = 7
TOTAL_DEADLINE = 20
MAX_BYTES = 6_000_000
RPC_ATTEMPTS = 3
QUOTE_CACHE_TTL = 60
QUOTE_MIN_INTERVAL = 0.28
UA = "CostcoCat-honest-bags/1.0"
PRICE_DISAGREE_RATIO = 3.0
PUBKEY_RE = re.compile(r"^[1-9A-HJ-NP-Za-km-z]{32,44}$")

WALLET_READ_ERROR = "Couldn't read this wallet right now, try again"


class NetError(Exception):
    pass


class WalletReadError(Exception):
    pass


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise NetError("redirect refused")


_opener = urllib.request.build_opener(_NoRedirect)


def _check_url(url):
    p = urllib.parse.urlsplit(url)
    if p.scheme != "https" or p.hostname not in ALLOWED_HOSTS or p.username or p.password or p.port:
        raise NetError("endpoint not allowed")


def http(url, body=None, timeout=FETCH_TIMEOUT):
    """Return (status, parsed_json_or_None). Raises NetError on transport failure, redirect, or oversize body."""
    _check_url(url)
    headers = {"User-Agent": UA, "Accept": "application/json"}
    if body is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=body, headers=headers, method="POST" if body is not None else "GET")  # noqa: S310
    try:
        started = time.monotonic()
        with _opener.open(req, timeout=timeout) as r:  # nosec B310 - https + allow-listed host checked above
            status = getattr(r, "status", 200)
            data = _read_limited(r, started)
    except urllib.error.HTTPError as e:
        status = e.code
        try:
            data = _read_limited(e, time.monotonic())
        except NetError:
            data = None
    except NetError:
        raise
    except (urllib.error.URLError, OSError, ValueError) as e:
        raise NetError("%s: %s" % (type(e).__name__, str(e)[:120])) from e
    try:
        return status, json.loads(data.decode("utf-8")) if data else None
    except (ValueError, UnicodeDecodeError):
        return status, None


def _read_limited(r, started):
    chunks, size = [], 0
    reader = getattr(r, "read1", r.read)
    while True:
        if time.monotonic() - started > TOTAL_DEADLINE:
            raise NetError("response too slow")
        part = reader(65536)
        if not part:
            break
        size += len(part)
        if size > MAX_BYTES:
            raise NetError("response too large")
        chunks.append(part)
    return b"".join(chunks)


# ---------------- RPC ----------------
def _transient(status, body):
    if status is None or status == 429 or status >= 500:
        return True
    code = ((body or {}).get("error") or {}).get("code") if isinstance(body, dict) else None
    return code in (-32010, -32005, -32429)


def rpc_call(host, method, params, attempts=RPC_ATTEMPTS, sleep=time.sleep):
    if method not in ("getBalance", "getTokenAccountsByOwner"):
        raise NetError("RPC method not allowed")
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode()
    last = None
    for attempt in range(1, attempts + 1):
        status, data = None, None
        try:
            status, data = http("https://%s/" % host, body)
            if status == 200 and isinstance(data, dict) and data.get("error") is None and "result" in data:
                return data["result"]
            last = NetError("RPC error")
            code = ((data or {}).get("error") or {}).get("code") if isinstance(data, dict) else None
            if code == -32602:
                break  # blocked / bad request on this host: fail over instead of retrying
        except NetError as e:
            last = e
        if attempt < attempts and (status is None or _transient(status, data) or status != 200):
            sleep(0.3 * 2 ** (attempt - 1))
    raise WalletReadError(WALLET_READ_ERROR) from last


def _parse_token_accounts(result, program):
    out = []
    value = result.get("value") if isinstance(result, dict) else None
    if not isinstance(value, list):
        raise WalletReadError(WALLET_READ_ERROR)
    for entry in value:
        if not isinstance(entry, dict):
            continue
        parsed = (((entry.get("account") or {}).get("data") or {}) if isinstance(
            (entry.get("account") or {}).get("data"), dict) else {}).get("parsed")
        info = parsed.get("info") if isinstance(parsed, dict) else None
        if not isinstance(info, dict):
            continue
        mint = info.get("mint")
        ta = info.get("tokenAmount")
        if not isinstance(mint, str) or not isinstance(ta, dict) or not isinstance(ta.get("amount"), str):
            continue
        if ta["amount"] == "0" or not ta["amount"].isdigit():
            continue
        dec = ta.get("decimals")
        out.append({"mint": mint, "amountRaw": ta["amount"], "decimals": dec if isinstance(dec, int) else 0,
                    "tokenProgram": program})
    return out


def fetch_token_accounts(owner, rpc=rpc_call):
    if not PUBKEY_RE.match(owner or ""):
        raise WalletReadError(WALLET_READ_ERROR)
    last = None
    for host in (MAINNET_RPC, POCKET_RPC):
        try:
            accounts = []
            for pid, program in ((SPL_PROGRAM, "spl-token"), (SPL_2022_PROGRAM, "spl-token-2022")):
                res = rpc(host, "getTokenAccountsByOwner", [owner, {"programId": pid}, {"encoding": "jsonParsed"}])
                accounts += _parse_token_accounts(res, program)
            return accounts
        except (WalletReadError, NetError) as e:
            last = e
    raise WalletReadError(WALLET_READ_ERROR) from last


def fetch_sol_balance(owner, rpc=rpc_call):
    if not PUBKEY_RE.match(owner or ""):
        raise WalletReadError(WALLET_READ_ERROR)
    last = None
    for host in (PUBLICNODE_RPC, MAINNET_RPC, POCKET_RPC):
        try:
            res = rpc(host, "getBalance", [owner])
            val = res.get("value") if isinstance(res, dict) else None
            if isinstance(val, int) and not isinstance(val, bool) and val >= 0:
                return str(val)
            last = WalletReadError(WALLET_READ_ERROR)
        except (WalletReadError, NetError) as e:
            last = e
    raise WalletReadError(WALLET_READ_ERROR) from last


def merge_token_accounts(accounts):
    merged = {}
    for a in accounts:
        key = (a["tokenProgram"], a["mint"])
        if key in merged:
            merged[key]["amountRaw"] = str(int(merged[key]["amountRaw"]) + int(a["amountRaw"]))
        else:
            merged[key] = dict(a)
    return list(merged.values())


# ---------------- prices ----------------
_cache = {}
_clock = threading.Lock()


def _cached_get(url, ttl=60):
    now = time.monotonic()
    with _clock:
        hit = _cache.get(url)
        if hit and now - hit[0] < ttl:
            return hit[1]
    status, data = http(url)
    if status != 200 or data is None:
        raise NetError("HTTP %s" % status)
    with _clock:
        if len(_cache) > 500:
            _cache.clear()
        _cache[url] = (time.monotonic(), data)
    return data


def pick_dex_price(pairs, mint):
    if not isinstance(pairs, list):
        return None
    rows = []
    for pair in pairs:
        if not isinstance(pair, dict):
            continue
        base = pair.get("baseToken") if isinstance(pair.get("baseToken"), dict) else {}
        quote = pair.get("quoteToken") if isinstance(pair.get("quoteToken"), dict) else {}
        if base.get("address") != mint and quote.get("address") != mint:
            continue
        liq_obj = pair.get("liquidity") if isinstance(pair.get("liquidity"), dict) else {}
        try:
            liq = float(liq_obj.get("usd") or 0)
        except (TypeError, ValueError):
            liq = 0.0
        usd = None
        sym = name = None
        try:
            price_usd = float(pair.get("priceUsd"))
        except (TypeError, ValueError):
            price_usd = None
        try:
            price_native = float(pair.get("priceNative"))
        except (TypeError, ValueError):
            price_native = None
        if base.get("address") == mint and price_usd and price_usd > 0:
            usd, sym, name = price_usd, base.get("symbol"), base.get("name")
        elif quote.get("address") == mint and price_usd and price_native and price_native > 0:
            usd, sym, name = price_usd / price_native, quote.get("symbol"), quote.get("name")
        if usd is not None and usd > 0:
            rows.append((liq, {"usd": usd, "symbol": sym, "name": name, "source": "dexscreener"}))
    if not rows:
        return None
    rows.sort(key=lambda r: r[0], reverse=True)
    return rows[0][1]


def fetch_sol_price(get=_cached_get):
    try:
        body = get("https://%s/api/v3/simple/price?ids=solana&vs_currencies=usd,cad" % COINGECKO)
        usd = (body.get("solana") or {}).get("usd") if isinstance(body, dict) else None
        if isinstance(usd, (int, float)) and not isinstance(usd, bool) and usd > 0:
            return float(usd)
    except (NetError, OSError, ValueError):
        pass
    body = get("https://%s/tokens/v1/solana/%s" % (DEXSCREENER, SOL_MINT))
    picked = pick_dex_price(body, SOL_MINT)
    if not picked:
        raise NetError("Could not load the SOL price right now, try again")
    return float(picked["usd"])


def _chunks(items, size):
    return [items[i:i + size] for i in range(0, len(items), size)]


def fetch_token_prices(mints, sol_usd, get=_cached_get):
    from .mathx import USDC_MINT, USDT_MINT
    unique = list(dict.fromkeys(mints))
    prices = {}
    for mint in unique:
        if mint == SOL_MINT:
            prices[mint] = {"usd": sol_usd, "symbol": "SOL", "name": "Solana"}
        elif mint == USDC_MINT:
            prices[mint] = {"usd": 1.0, "symbol": "USDC", "name": "USD Coin"}
        elif mint == USDT_MINT:
            prices[mint] = {"usd": 1.0, "symbol": "USDT", "name": "Tether"}
    need = [m for m in unique if m not in prices and PUBKEY_RE.match(m)]
    dex = {}
    for group in _chunks(need, 30):
        try:
            body = get("https://%s/tokens/v1/solana/%s" % (DEXSCREENER, ",".join(group)))
        except (NetError, OSError, ValueError):
            continue
        for mint in group:
            picked = pick_dex_price(body, mint)
            if picked:
                dex[mint] = picked
    # Cross-check: DexScreener's deepest pool can report a broken USD price (seen Dec 25 2026: the deepest
    # JitoSOL pool showed $799,536 while JitoSOL was about $80). Jupiter price v3 is fetched for every market
    # mint; when the two disagree by more than PRICE_DISAGREE_RATIO, Jupiter's price is used for paper value.
    jup = {}
    for group in _chunks(need, 50):
        try:
            body = get("https://%s/price/v3?ids=%s" % (JUPITER, ",".join(group)))
        except (NetError, OSError, ValueError):
            continue
        if not isinstance(body, dict):
            continue
        for mint in group:
            row = body.get(mint)
            usd = row.get("usdPrice") if isinstance(row, dict) else None
            if isinstance(usd, (int, float)) and not isinstance(usd, bool) and usd > 0:
                jup[mint] = float(usd)
    for mint in need:
        d = dex.get(mint)
        j = jup.get(mint)
        if d and j:
            hi, lo = max(d["usd"], j), min(d["usd"], j)
            if lo > 0 and hi / lo > PRICE_DISAGREE_RATIO:
                prices[mint] = {"usd": j, "symbol": d.get("symbol"), "name": d.get("name"),
                                "source": "jupiter", "dexUsd": d["usd"]}
            else:
                prices[mint] = d
        elif d:
            prices[mint] = d
        elif j:
            prices[mint] = {"usd": j, "symbol": None, "name": None, "source": "jupiter"}
    return prices


# ---------------- Jupiter sell quotes ----------------
_qcache = {}
_qlast = [0.0]
_qlock = threading.Lock()


def jupiter_impact_to_percent(v):
    try:
        n = float(v)
    except (TypeError, ValueError):
        return 0.0
    if n != n or n in (float("inf"), float("-inf")):
        return 0.0
    return n * 100


def classify_quote_response(status, body):
    if status == 400:
        return {"state": "no_route", "message": "No sell route found (HTTP 400)"}
    if status == 200 and isinstance(body, dict):
        out = body.get("outAmount")
        if isinstance(out, str) and out.isdigit():
            plan = body.get("routePlan") if isinstance(body.get("routePlan"), list) else []
            labels = []
            for step in plan:
                info = step.get("swapInfo") if isinstance(step, dict) else None
                if isinstance(info, dict) and isinstance(info.get("label"), str):
                    labels.append(info["label"])
            impact = body.get("priceImpactPct")
            return {"state": "ok", "outAmount": out,
                    "priceImpactPct": jupiter_impact_to_percent(impact if isinstance(impact, (str, int, float)) else 0),
                    "routeLabels": labels}
    return {"state": "failed", "message": "Quote failed or rate-limited (retry)"}


def clear_quote_cache():
    with _qlock:
        _qcache.clear()


def fetch_sell_quote(mint, raw_amount, getter=http, min_interval=QUOTE_MIN_INTERVAL, sleep=time.sleep):
    """Sell quote: <amount of mint> -> SOL. Returns {state: ok|no_route|failed, ...}."""
    if not PUBKEY_RE.match(mint or "") or not str(raw_amount).isdigit():
        return {"state": "failed", "message": "bad quote request"}
    key = (mint, str(raw_amount))
    now = time.monotonic()
    with _qlock:
        hit = _qcache.get(key)
        if hit and hit[0] > now:
            return dict(hit[1])
    # global throttle so concurrent scans share one polite request rate
    with _qlock:
        wait = min_interval - (time.monotonic() - _qlast[0])
        if wait > 0:
            sleep(wait)
        _qlast[0] = time.monotonic()
    q = urllib.parse.urlencode({"inputMint": mint, "outputMint": SOL_MINT, "amount": str(raw_amount),
                                "slippageBps": "300"})
    try:
        status, body = getter("https://%s/swap/v1/quote?%s" % (JUPITER, q), None, QUOTE_TIMEOUT)
    except (NetError, OSError, ValueError):
        return {"state": "failed", "message": "Quote failed or rate-limited (retry)"}
    res = classify_quote_response(status, body)
    if res["state"] != "failed":
        with _qlock:
            if len(_qcache) > 2000:
                _qcache.clear()
            _qcache[key] = (time.monotonic() + QUOTE_CACHE_TTL, dict(res))
    return res
