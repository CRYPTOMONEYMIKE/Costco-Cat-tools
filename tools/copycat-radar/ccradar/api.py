"""Port of src/lib/api.ts: public DexScreener + RugCheck parsing, and a read-only HTTPS fetcher."""
import json
import urllib.error
import urllib.parse
import urllib.request

_URI_SAFE = "-_.!~*'()"


def encode_uri_component(s):
    return urllib.parse.quote(str(s), safe=_URI_SAFE, encoding="utf-8", errors="strict")


class ApiError(Exception):
    def __init__(self, kind, message, status=None):
        super().__init__(message)
        self.kind = kind
        self.status = status


def dex_search_url(query):
    return "https://api.dexscreener.com/latest/dex/search?q=" + encode_uri_component(query)


def dex_tokens_url(mint):
    return "https://api.dexscreener.com/latest/dex/tokens/" + encode_uri_component(mint)


def rugcheck_report_url(mint):
    return "https://api.rugcheck.xyz/v1/tokens/" + encode_uri_component(mint) + "/report"


def dex_pair_url(pair):
    return "https://api.dexscreener.com/latest/dex/pairs/solana/" + encode_uri_component(pair)


def _as_record(value):
    # JS: value && typeof value === "object" (arrays are objects too).
    if isinstance(value, (dict, list)) and value != [] and value != {}:
        return value
    if isinstance(value, (dict, list)):
        return value
    return None


def _prop(rec, key):
    if isinstance(rec, dict):
        return rec.get(key)
    return None


def _as_string(value):
    return value if isinstance(value, str) and js_trim_len(value) else None


def js_trim_len(value):
    from .jsutil import js_trim
    return len(js_trim(value)) > 0


def _as_number(value):
    from .jsutil import is_finite_number
    return value if is_finite_number(value) else None


def _authority_active(value):
    if value is None:
        return False
    if isinstance(value, str):
        return len(value) > 0 and value != "null"
    if isinstance(value, (dict, list)):
        return True
    return bool(value)


def _truthy(v):
    if v is None or v is False:
        return False
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return v != 0 and v == v
    if isinstance(v, str):
        return v != ""
    return True


def parse_dex_pairs(payload):
    record = _as_record(payload)
    pairs = _prop(record, "pairs") if record is not None else None
    if not isinstance(pairs, list):
        return []
    return [item for item in pairs if _truthy(item) and isinstance(item, (dict, list))]


def parse_rug_report(payload, mint):
    import re
    record = _as_record(payload)
    if record is None:
        record = {}
    token = _as_record(_prop(record, "token"))
    meta = _as_record(_prop(record, "tokenMeta"))
    verification = _as_record(_prop(record, "verification"))
    risks_raw = _prop(record, "risks")
    risks_raw = risks_raw if isinstance(risks_raw, list) else []
    risks = []
    for item in risks_raw:
        rec = _as_record(item)
        if not rec:
            continue
        risks.append({
            "name": _as_string(_prop(rec, "name")) or "Unknown risk",
            "level": _as_string(_prop(rec, "level")) or "warn",
            "description": _as_string(_prop(rec, "description")) or "",
            "score": _as_number(_prop(rec, "score")) if _as_number(_prop(rec, "score")) is not None else 0,
        })
    ma = _prop(record, "mintAuthority")
    mint_authority = ma if ma is not None else (_prop(token, "mintAuthority") if token is not None else None)
    fa = _prop(record, "freezeAuthority")
    freeze_authority = fa if fa is not None else (_prop(token, "freezeAuthority") if token is not None else None)
    copycat = any(re.search("copycat", r["name"], re.I | re.ASCII) or re.search("copycat", r["description"], re.I | re.ASCII)
                  for r in risks)
    ins = _prop(record, "insiderNetworks")
    insider = (any(re.search(r"insider|single holder|holder", r["name"], re.I | re.ASCII) for r in risks)
               or (isinstance(ins, list) and len(ins) > 0)
               or _prop(record, "graphInsidersDetected") is True)
    danger = any(r["level"] == "danger" for r in risks)
    return {
        "mint": _as_string(_prop(record, "mint")) or mint,
        "creator": _as_string(_prop(record, "creator")),
        "score": _as_number(_prop(record, "score")),
        "scoreNormalised": _as_number(_prop(record, "score_normalised")),
        "risks": risks,
        "mintAuthorityActive": _authority_active(mint_authority),
        "freezeAuthorityActive": _authority_active(freeze_authority),
        "mutableMetadata": (meta is not None and _prop(meta, "mutable") is True),
        "jupVerified": (verification is not None and (_prop(verification, "jup_verified") is True
                                                      or _prop(verification, "jup_strict") is True)),
        "name": _as_string(_prop(meta, "name")) if meta is not None else None,
        "symbol": _as_string(_prop(meta, "symbol")) if meta is not None else None,
        "totalMarketLiquidity": _as_number(_prop(record, "totalMarketLiquidity")),
        "copycatFlag": bool(copycat),
        "insiderFlag": bool(insider),
        "dangerFlag": bool(danger),
    }


# ---------------- live read-only fetcher ----------------
ALLOWED_HOSTS = {"api.dexscreener.com", "api.rugcheck.xyz"}
MAX_BYTES = 8_000_000
UA = "CostcoCat-copycat-radar/1.0"


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ApiError("http", "Public lookup failed (redirect refused).", 502)


_opener = urllib.request.build_opener(_NoRedirect)


def fetch_json(url, timeout_s=12.0):
    """GET a public JSON endpoint. Raises ApiError with the same messages as the web app."""
    p = urllib.parse.urlsplit(url)
    if p.scheme != "https" or p.hostname not in ALLOWED_HOSTS:
        raise ApiError("network", "Could not reach the public lookup service. Check your connection and try again.")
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
                    raise ApiError("parse", "The public lookup returned data we could not read.", status)
                chunks.append(chunk)
    except urllib.error.HTTPError as e:
        if e.code == 429:
            raise ApiError("rate_limit", "The public data service asked us to slow down. Try again in a minute.", 429) from None
        if 300 <= e.code < 400:
            raise ApiError("http", "Public lookup failed (%d)." % e.code, e.code) from None
        raise ApiError("http", "Public lookup failed (%d)." % e.code, e.code) from None
    except ApiError:
        raise
    except TimeoutError:
        raise ApiError("timeout", "The public lookup took too long. Check your connection and try again.") from None
    except urllib.error.URLError as e:
        if isinstance(getattr(e, "reason", None), TimeoutError):
            raise ApiError("timeout", "The public lookup took too long. Check your connection and try again.") from None
        raise ApiError("network", "Could not reach the public lookup service. Check your connection and try again.") from None
    except Exception:
        raise ApiError("network", "Could not reach the public lookup service. Check your connection and try again.") from None
    if status == 429:
        raise ApiError("rate_limit", "The public data service asked us to slow down. Try again in a minute.", 429)
    if not (200 <= status < 300):
        raise ApiError("http", "Public lookup failed (%d)." % status, status)
    try:
        return json.loads(b"".join(chunks).decode("utf-8"))
    except Exception:
        raise ApiError("parse", "The public lookup returned data we could not read.", status) from None


def live_fetch(url, timeout_ms=12000):
    return fetch_json(url, timeout_s=max(1.0, timeout_ms / 1000.0))


def fetch_dex_search(query, fetch_impl=None, timeout_ms=12000):
    return parse_dex_pairs((fetch_impl or live_fetch)(dex_search_url(query), timeout_ms))


def fetch_dex_token(mint, fetch_impl=None, timeout_ms=12000):
    return parse_dex_pairs((fetch_impl or live_fetch)(dex_tokens_url(mint), timeout_ms))


def fetch_rug_report(mint, fetch_impl=None, timeout_ms=12000):
    return parse_rug_report((fetch_impl or live_fetch)(rugcheck_report_url(mint), timeout_ms), mint)
