"""Faithful port of the Launch Radar web app v2 src/lib/dexscreener.ts, plus a read-only HTTPS fetcher.

fetch_impl(url) returns the parsed JSON body, or raises FetchError(code) where code is one of
"rate-limit", "timed out", "offline", "aborted", or "HTTP <status>"."""
import json
import math
import re
import socket
import urllib.error
import urllib.parse
import urllib.request

from .base58 import CA_REGEX, is_valid_solana_ca
from .demos import demo_card_for_mint
from .format import clip_text, encode_uri_component, iso_from_ms
from .scoring import score_snapshot
from .validate import validate_scan_input

LOOKUP_TIMEOUT_MS = 10_000
DEXSCREENER_TOKEN_URL = "https://api.dexscreener.com/latest/dex/tokens"  # noqa: S105  # nosec B105 - public API URL, not a secret
NO_SOLANA_BASE_PAIR = "No Solana base pair found for this contract address"
ALLOWED_URL = re.compile(r"^https://api\.dexscreener\.com/latest/dex/tokens/[1-9A-HJ-NP-Za-km-z]{32,44}$")


class FetchError(Exception):
    def __init__(self, code):
        super().__init__(code)
        self.code = code


def build_dexscreener_url(ca):
    if not CA_REGEX.match(ca) or not is_valid_solana_ca(ca):
        raise ValueError("Refusing lookup for an invalid contract address.")
    return DEXSCREENER_TOKEN_URL + "/" + encode_uri_component(ca)


def is_allowed_dexscreener_url(url):
    return ALLOWED_URL.match(url) is not None


def _is_num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def as_number(value):
    return value if _is_num(value) and value >= 0 else None


def as_signed_number(value):
    return value if _is_num(value) else None


def _get(obj, key):
    return obj.get(key) if isinstance(obj, dict) else None


def _liq(pair):
    v = as_number(_get(_get(pair, "liquidity"), "usd"))
    return v if v is not None else 0


def pick_top_pair(mint, pairs):
    matching = []
    for pair in pairs:
        chain = _get(pair, "chainId")
        chain = chain if isinstance(chain, str) else ""
        base = _get(_get(pair, "baseToken"), "address")
        if chain.lower() == "solana" and base == mint:
            matching.append(pair)
    # JS sort is stable; Python sorted is stable too.
    ranked = sorted(matching, key=lambda p: -_liq(p))
    return (ranked[0] if ranked else None), len(matching)


def _or_str(v, fallback):
    return v if isinstance(v, str) and v else fallback


def snapshot_from_pairs(mint, pairs, fetched_at):
    pair, count = pick_top_pair(mint, pairs)
    if not pair:
        return None
    token = _get(pair, "baseToken")
    quote = _get(pair, "quoteToken")
    notes = []
    if count > 1:
        notes.append("Multiple pools found (%d). Showing the top pair by USD liquidity." % count)
    fdv = as_number(_get(pair, "fdv"))
    if fdv is None:
        fdv = as_number(_get(pair, "marketCap"))
    vol = _get(pair, "volume")
    txns = _get(pair, "txns")
    pc = _get(pair, "priceChange")
    pa = _get(pair, "pairAddress")
    return {
        "mint": mint,
        "name": clip_text(_or_str(_get(token, "name"), "Unknown token"), 48),
        "symbol": clip_text(_or_str(_get(token, "symbol"), "UNKNOWN"), 16),
        "source": "live",
        "pairAddress": pa if isinstance(pa, str) else "",
        "dexId": clip_text(_or_str(_get(pair, "dexId"), "unknown"), 24),
        "quoteSymbol": clip_text(_or_str(_get(quote, "symbol"), "QUOTE"), 16),
        "liquidityUsd": as_number(_get(_get(pair, "liquidity"), "usd")),
        "fdvUsd": fdv,
        "pairCreatedAt": as_number(_get(pair, "pairCreatedAt")),
        "volumeH1": as_number(_get(vol, "h1")),
        "volumeH24": as_number(_get(vol, "h24")),
        "buysH1": as_number(_get(_get(txns, "h1"), "buys")),
        "sellsH1": as_number(_get(_get(txns, "h1"), "sells")),
        "buysH24": as_number(_get(_get(txns, "h24"), "buys")),
        "sellsH24": as_number(_get(_get(txns, "h24"), "sells")),
        "priceChangeM5": as_signed_number(_get(pc, "m5")),
        "priceChangeH1": as_signed_number(_get(pc, "h1")),
        "priceChangeH24": as_signed_number(_get(pc, "h24")),
        "pairCount": count,
        "notes": notes,
        "fetchedAt": fetched_at,
    }


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise FetchError("HTTP %d" % code)


_opener = urllib.request.build_opener(_NoRedirect)
MAX_BYTES = 8_000_000


def live_fetch(url, timeout_s=LOOKUP_TIMEOUT_MS / 1000.0):
    p = urllib.parse.urlsplit(url)
    if p.scheme != "https" or p.hostname != "api.dexscreener.com":
        raise FetchError("blocked")
    req = urllib.request.Request(url, method="GET", headers={"Accept": "application/json",  # noqa: S310 - https + api.dexscreener.com enforced above
                                                             "User-Agent": "CostcoCat-launch-radar/1.0"})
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
                    raise FetchError("offline")
                chunks.append(chunk)
    except urllib.error.HTTPError as e:
        if e.code == 429:
            raise FetchError("rate-limit") from None
        raise FetchError("HTTP %d" % e.code) from None
    except FetchError:
        raise
    except (socket.timeout, TimeoutError):
        raise FetchError("timed out") from None
    except urllib.error.URLError as e:
        if isinstance(getattr(e, "reason", None), (socket.timeout, TimeoutError)):
            raise FetchError("timed out") from None
        raise FetchError("offline") from None
    except Exception:
        raise FetchError("offline") from None
    if not (200 <= status < 300):
        raise FetchError("HTTP %d" % status)
    try:
        return json.loads(b"".join(chunks).decode("utf-8"))
    except Exception:
        raise FetchError("offline") from None


def fetch_dex_json(url, fetch_impl):
    if not is_allowed_dexscreener_url(url):
        return {"ok": False, "error": "blocked"}
    try:
        data = fetch_impl(url)
    except FetchError as e:
        return {"ok": False, "error": e.code}
    except Exception:  # noqa: BLE001 - mirrors a rejected fetch promise
        return {"ok": False, "error": "offline"}
    return {"ok": True, "data": data}


def error_message(code):
    if code == "rate-limit":
        return "DexScreener rate-limited this browser. Wait a moment, then scan again."
    if code == "timed out":
        return "The live scan timed out after 10 seconds. Check your connection and try again."
    if code == "offline":
        return "This browser looks offline, or DexScreener could not be reached. No score was computed."
    if code == "blocked":
        return "The lookup URL was blocked because it was not the public DexScreener token endpoint."
    if code == "aborted":
        return "This scan was cancelled."
    return "DexScreener returned %s. Try again in a moment, or use a FICTIONAL DEMO button." % code


def scan_contract(raw, now, fetch_impl=None):
    validated = validate_scan_input(raw)
    if not validated["ok"]:
        return {"ok": False, "error": validated["error"], "notes": [], "stopped": validated["stopped"]}
    demo = demo_card_for_mint(validated["mint"], now)
    if demo:
        return {"ok": True, "card": demo}
    url = build_dexscreener_url(validated["mint"])
    fetched = fetch_dex_json(url, fetch_impl or live_fetch)
    if not fetched["ok"]:
        return {"ok": False, "error": error_message(fetched["error"]), "notes": []}
    data = fetched["data"]
    pairs = _get(data, "pairs")
    pairs = pairs if pairs is not None else []
    if not isinstance(pairs, list) or len(pairs) == 0:
        return {"ok": False,
                "error": "DexScreener found no trading pairs for this contract. It may be too new, unlisted, or mistyped.",
                "notes": []}
    snapshot = snapshot_from_pairs(validated["mint"], pairs, iso_from_ms(now))
    if not snapshot:
        return {"ok": False, "error": NO_SOLANA_BASE_PAIR, "notes": []}
    return {"ok": True, "card": score_snapshot(snapshot, now)}
