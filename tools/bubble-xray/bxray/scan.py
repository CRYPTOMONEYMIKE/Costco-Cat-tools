"""Faithful port of the bubble-xray web app src/lib/scan.ts (live scan), plus a read-only HTTPS fetcher.

fetch_impl(url) returns the parsed JSON body, or raises ScanFetchError(kind, status). kind is one of
"http" (non-2xx), "network", "abort", "parse" (body was not JSON)."""
import json
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from .clusters import analyze_holders, truthy
from .dexscreener import dex_token_url, summarize_dex_market
from .format import encode_uri_component
from .presets import now_iso


class ScanFetchError(Exception):
    def __init__(self, kind, message="", status=None):
        super().__init__(message or kind)
        self.kind = kind
        self.status = status


class ScanError(Exception):
    pass


def rugcheck_report_url(mint):
    return "https://api.rugcheck.xyz/v1/tokens/" + encode_uri_component(mint) + "/report"


def rugcheck_graph_url(mint):
    return "https://api.rugcheck.xyz/v1/tokens/" + encode_uri_component(mint) + "/insiders/graph"


ALLOWED_HOSTS = {"api.dexscreener.com", "api.rugcheck.xyz"}
MAX_BYTES = 8_000_000
UA = "CostcoCat-bubble-xray/1.0"


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ScanFetchError("http", "redirect refused", 502)


_opener = urllib.request.build_opener(_NoRedirect)


def live_fetch(url, timeout_s=12.0):
    p = urllib.parse.urlsplit(url)
    if p.scheme != "https" or p.hostname not in ALLOWED_HOSTS:
        raise ScanFetchError("network", "host not allowed")
    req = urllib.request.Request(url, method="GET", headers={"Accept": "application/json", "User-Agent": UA})  # noqa: S310
    try:
        with _opener.open(req, timeout=timeout_s) as resp:
            status = resp.status
            chunks, size = [], 0
            while True:
                chunk = resp.read(65536)
                if not chunk:
                    break
                size += len(chunk)
                if size > MAX_BYTES:
                    raise ScanFetchError("parse", "too large", status)
                chunks.append(chunk)
    except urllib.error.HTTPError as e:
        raise ScanFetchError("http", "Request failed (%d)" % e.code, e.code) from None
    except ScanFetchError:
        raise
    except Exception:
        raise ScanFetchError("network", "network") from None
    if not (200 <= status < 300):
        raise ScanFetchError("http", "Request failed (%d)" % status, status)
    try:
        return json.loads(b"".join(chunks).decode("utf-8"))
    except Exception:
        raise ScanFetchError("parse", "bad json", status) from None


def _settled(fetch_impl, url):
    try:
        return True, fetch_impl(url), None
    except ScanFetchError as e:
        return False, None, e
    except Exception as e:  # noqa: BLE001 - mirrors a rejected fetch promise
        return False, None, ScanFetchError("network", type(e).__name__)


def _or(a, b):
    return a if truthy(a) else b


def _token_name(report, market_name=None):
    tm = report.get("tokenMeta") if isinstance(report, dict) else None
    fm = report.get("fileMeta") if isinstance(report, dict) else None
    a = tm.get("name") if isinstance(tm, dict) else None
    b = fm.get("name") if isinstance(fm, dict) else None
    return _or(_or(a, b), _or(market_name, "Unknown token"))


def _token_symbol(report, market_symbol=None):
    tm = report.get("tokenMeta") if isinstance(report, dict) else None
    fm = report.get("fileMeta") if isinstance(report, dict) else None
    a = tm.get("symbol") if isinstance(tm, dict) else None
    b = fm.get("symbol") if isinstance(fm, dict) else None
    return _or(_or(a, b), _or(market_symbol, "TOKEN"))


def empty_market():
    return {"priceUsd": None, "liquidityUsd": 0, "marketCap": None, "volume24h": None,
            "pairCount": 0, "dexId": None, "pairAddress": None}


def scan_live_mint(mint, fetch_impl=None, scanned_at=None):
    fetch_impl = fetch_impl or live_fetch
    warnings = []
    with ThreadPoolExecutor(max_workers=3) as pool:
        futs = [pool.submit(_settled, fetch_impl, u) for u in
                (rugcheck_report_url(mint), rugcheck_graph_url(mint), dex_token_url(mint))]
        (rok, rval, rerr), (gok, gval, gerr), (dok, dval, derr) = [f.result() for f in futs]

    report = None
    if rok:
        report = rval
    elif rerr.kind == "abort":
        raise ScanError("aborted")
    else:
        warnings.append("RugCheck report could not be loaded. Holder data may be missing.")

    graph = []
    graph_failed = False
    if gok:
        if isinstance(gval, list):
            graph = gval
        else:
            graph_failed = True
            warnings.append("Insider graph could not be loaded. Linked clusters may be incomplete.")
    elif gerr.kind == "abort":
        raise ScanError("aborted")
    else:
        graph_failed = True
        warnings.append("Insider graph could not be loaded. Linked clusters may be incomplete.")

    market = empty_market()
    dex_name = None
    dex_symbol = None
    if dok:
        market = summarize_dex_market(dval, mint)
        pairs = dval.get("pairs") if isinstance(dval, dict) else None
        matched = None
        if isinstance(pairs, list):
            for pair in pairs:
                if isinstance(pair, dict) and pair.get("chainId") == "solana" and \
                        isinstance(pair.get("baseToken"), dict) and pair["baseToken"].get("address") == mint:
                    matched = pair
                    break
        if matched is not None:
            dex_name = matched["baseToken"].get("name")
            dex_symbol = matched["baseToken"].get("symbol")
        if market["pairCount"] == 0:
            warnings.append("DexScreener had no Solana pair with this mint as the base token.")
        elif not (market["liquidityUsd"] > 0):
            warnings.append("Matched pairs report zero liquidity.")
    elif derr.kind == "abort":
        raise ScanError("aborted")
    else:
        warnings.append("DexScreener market data could not be loaded.")

    if not truthy(report) and market["pairCount"] == 0:
        raise ScanError("Live scan failed. Try a preset, or retry in a moment if a free API is rate-limiting.")

    th = report.get("topHolders") if isinstance(report, dict) else None
    holders_missing = not truthy(th) or (isinstance(th, list) and len(th) == 0)
    if holders_missing:
        warnings.append("No top holders were returned for this mint.")

    analysis = analyze_holders(report, graph)
    return {
        "mint": mint,
        "source": "live",
        "scannedAt": scanned_at or now_iso(),
        "name": _token_name(report, dex_name),
        "symbol": _token_symbol(report, dex_symbol),
        "report": report,
        "graph": graph,
        "market": market,
        "analysis": analysis,
        "warnings": warnings,
        "graphEmpty": len(graph) == 0,
        "graphFailed": graph_failed,
        "holdersMissing": holders_missing,
    }
