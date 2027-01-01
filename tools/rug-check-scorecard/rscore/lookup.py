"""Faithful port of the Rug-Check Scorecard web app src/lib/lookup.ts.

Public data only: RugCheck report + summary and DexScreener token pairs, built from a validated mint.
fetch_impl(url) returns a dict {"status": int, "body": parsed JSON} or raises:
  TimeoutError -> "timed out", any other exception -> "unavailable" (same mapping as the web fetch wrapper).
A non-2xx status -> "HTTP <status>". With no fetch_impl, the live HTTPS transport in net.py is used."""
import re
import time

from .base58 import is_valid_solana_mint
from .demos import demo_scorecard_for_mint
from .format import iso_from_ms
from .scoring import UNDEF, g, js_truthy, score_snapshot

LOOKUP_TIMEOUT_MS = 8_000
RUGCHECK_REPORT_URL = "https://api.rugcheck.xyz/v1/tokens"
DEXSCREENER_TOKEN_URL = "https://api.dexscreener.com/latest/dex/tokens"  # noqa: S105  # nosec B105 - public API URL, not a secret

_ALLOWED_RC = re.compile(r"^https://api\.rugcheck\.xyz/v1/tokens/[1-9A-HJ-NP-Za-km-z]{32,44}/report(?:/summary)?$",
                         re.ASCII)
_ALLOWED_DEX = re.compile(r"^https://api\.dexscreener\.com/latest/dex/tokens/[1-9A-HJ-NP-Za-km-z]{32,44}$", re.ASCII)


class _Throw(Exception):
    pass


def build_public_lookup_urls(mint):
    if not is_valid_solana_mint(mint):
        raise ValueError("Refusing lookup for an invalid mint.")
    return [
        "%s/%s/report" % (RUGCHECK_REPORT_URL, mint),
        "%s/%s/report/summary" % (RUGCHECK_REPORT_URL, mint),
        "%s/%s" % (DEXSCREENER_TOKEN_URL, mint),
    ]


def is_allowed_public_lookup_url(url):
    return bool(_ALLOWED_RC.match(url) or _ALLOWED_DEX.match(url))


def fetch_json(url, fetch_impl, timeout_ms):
    if not is_allowed_public_lookup_url(url):
        return {"ok": False, "error": "blocked"}
    try:
        res = fetch_impl(url, timeout_ms)
        status = res.get("status", 0)
        if not (200 <= status <= 299):
            return {"ok": False, "error": "HTTP %d" % status}
        if res.get("bad_json"):
            return {"ok": False, "error": "unavailable"}
        return {"ok": True, "data": res.get("body")}
    except TimeoutError:
        return {"ok": False, "error": "timed out"}
    except Exception:  # noqa: BLE001 - mirrors the web catch-all
        return {"ok": False, "error": "unavailable"}


def _is_str(v):
    return isinstance(v, str)


def authority_value(report, key):
    if not report:
        return {"known": False, "value": None}
    token = g(report, "token")
    token_value = g(token, key, UNDEF) if isinstance(token, dict) else UNDEF
    if token_value is None or _is_str(token_value):
        return {"known": True, "value": token_value}
    top = g(report, key, UNDEF) if isinstance(report, dict) else UNDEF
    if top is None or _is_str(top):
        return {"known": True, "value": top}
    return {"known": False, "value": None}


def lp_addresses(report):
    addresses = set()
    if not report:
        return addresses
    known = g(report, "knownAccounts")
    if known is not None:
        if not isinstance(known, dict):
            raise _Throw("Object.entries on non-object")
        for address, info in known.items():
            t = g(info, "type")
            t = "" if t is None else t
            if not isinstance(t, str):
                raise _Throw("type.toUpperCase")
            t = t.upper()
            if "AMM" in t or "LOCKER" in t or "POOL" in t:
                addresses.add(address)
    markets = g(report, "markets")
    if markets is None:
        markets = []
    for market in markets:
        if js_truthy(g(market, "pubkey")):
            addresses.add(g(market, "pubkey"))
    return addresses


def _or(a, b):
    return a if js_truthy(a) else b


def map_holders(report):
    top = g(report, "topHolders") if report else None
    if not top or len(top) == 0:
        return {"known": False, "holders": []}
    lp = lp_addresses(report)

    def row(holder):
        pct = g(holder, "pct")
        pct = 0 if pct is None else pct
        owner = g(holder, "owner")
        address = g(holder, "address")
        is_lp = bool(_or(owner and owner in lp, address and address in lp))
        out = {"pct": js_number(pct), "insider": js_truthy(g(holder, "insider")), "isLp": is_lp}
        if isinstance(holder, dict) and "owner" in holder:
            out["owner"] = holder["owner"]
        return out
    return {"known": True, "holders": [row(h) for h in top]}


def js_number(v):
    if isinstance(v, bool):
        return 1 if v else 0
    if isinstance(v, (int, float)):
        return v
    if v is None:
        return 0
    if isinstance(v, str):
        s = v.strip()
        if s == "":
            return 0
        try:
            if re.match(r"^0[xX][0-9a-fA-F]+$", s):
                return int(s, 16)
            return float(s) if any(c in s for c in ".eE") else int(s)
        except ValueError:
            return float("nan")
    return float("nan")


def _num0(v):
    n = js_number(v) if v is not None else 0
    return n


def weighted_lp_locked_pct(report, summary):
    s_lp = g(summary, "lpLockedPct") if summary else UNDEF
    if isinstance(s_lp, (int, float)) and not isinstance(s_lp, bool):
        return s_lp
    markets = g(report, "markets") if report else None
    if markets is None:
        markets = []
    locked_usd = 0
    total_usd = 0
    for market in markets:
        lp = g(market, "lp")
        usd = _num0(g(lp, "quoteUSD")) + _num0(g(lp, "baseUSD"))
        pct = g(lp, "lpLockedPct", UNDEF)
        if usd > 0 and isinstance(pct, (int, float)) and not isinstance(pct, bool):
            locked_usd += usd * (pct / 100)
            total_usd += usd
    if total_usd <= 0:
        return None
    return (locked_usd / total_usd) * 100


def _liq_usd(pair):
    v = g(g(pair, "liquidity"), "usd")
    return 0 if v is None else v


def pick_dex_pair(mint, pairs):
    solana = [p for p in pairs if g(p, "chainId") == "solana"]
    as_base = [p for p in solana if g(g(p, "baseToken"), "address") == mint]
    pool = as_base if len(as_base) > 0 else [p for p in solana if g(g(p, "quoteToken"), "address") == mint]
    if len(pool) == 0:
        if len(solana) > 0:
            return solana[0]
        return pairs[0] if len(pairs) > 0 else None
    ordered = sorted(pool, key=lambda p: -_liq_usd(p) if isinstance(_liq_usd(p), (int, float)) else 0)
    return ordered[0] if ordered else None


def map_risks(report, summary):
    source = g(report, "risks") if report else None
    if source is None:
        source = g(summary, "risks") if summary else None
    if source is None:
        source = []
    out = []
    for risk in source:
        item = {
            "name": nullish_str(g(risk, "name", UNDEF), "Unknown risk"),
            "level": nullish_str(g(risk, "level", UNDEF), "warn"),
            "description": nullish_str(g(risk, "description", UNDEF), ""),
        }
        if isinstance(risk, dict) and "value" in risk:
            item["value"] = risk["value"]
        out.append(item)
    return out


def nullish_str(v, default):
    return default if (v is None or v is UNDEF) else v


def creator_balance_pct(report):
    token = g(report, "token") if report else None
    supply = g(token, "supply")
    cb = g(report, "creatorBalance", UNDEF) if report else UNDEF
    if not js_truthy(supply) or cb is UNDEF:
        return None
    if supply <= 0:
        return None
    return (cb / supply) * 100


def _nn(v):
    return v


def build_live_snapshot(mint, report, summary, pairs, notes, fetched_at):
    pair = pick_dex_pair(mint, pairs) if pairs is not None else None
    base = g(pair, "baseToken")
    quote = g(pair, "quoteToken")
    token_is_base = g(base, "address") == mint
    meta = g(report, "tokenMeta") if report else None
    name = _or(g(meta, "name"), _or(g(base, "name") if token_is_base else g(quote, "name"), "Unknown token"))
    symbol = _or(g(meta, "symbol"), _or(g(base, "symbol") if token_is_base else g(quote, "symbol"), "UNKNOWN"))
    mint_auth = authority_value(report, "mintAuthority")
    freeze_auth = authority_value(report, "freezeAuthority")
    holders = map_holders(report)
    dex_liquidity = g(g(pair, "liquidity"), "usd")
    if dex_liquidity is None and pair is not None and not isinstance(pair, dict):
        dex_liquidity = None
    tml = g(report, "totalMarketLiquidity") if report else None
    rug_liquidity = tml if (js_truthy(tml) and tml > 0) else None
    source = "live" if (js_truthy(report) and pairs is not None) else "partial"
    mc = g(pair, "marketCap")
    fdv = g(pair, "fdv")
    graph = g(report, "graphInsidersDetected") if report else None
    vol = g(g(pair, "volume"), "h24")
    txns = g(g(pair, "txns"), "h24")
    created = g(pair, "pairCreatedAt")
    mutable = g(meta, "mutable")
    rc_score = g(report, "score_normalised") if report else None
    if rc_score is None:
        rc_score = g(summary, "score_normalised") if summary else None
    return {
        "mint": mint,
        "name": name,
        "symbol": symbol,
        "source": source,
        "notes": notes,
        "mintAuthority": mint_auth["value"],
        "freezeAuthority": freeze_auth["value"],
        "authoritiesKnown": mint_auth["known"] and freeze_auth["known"],
        "topHolders": holders["holders"],
        "holdersKnown": holders["known"],
        "graphInsidersDetected": graph,
        "liquidityUsd": dex_liquidity if dex_liquidity is not None else rug_liquidity,
        "lpLockedPct": weighted_lp_locked_pct(report, summary),
        "marketCapUsd": mc if mc is not None else fdv,
        "pairCreatedAt": created,
        "volumeH24": vol,
        "buysH24": g(txns, "buys"),
        "sellsH24": g(txns, "sells"),
        "risks": map_risks(report, summary),
        "risksKnown": bool(js_truthy(g(report, "risks") if report else None)
                           or js_truthy(g(summary, "risks") if summary else None)),
        "rugged": js_truthy(g(report, "rugged") if report else None),
        "jupVerified": js_truthy(g(g(report, "verification"), "jup_verified") if report else None),
        "jupStrict": js_truthy(g(g(report, "verification"), "jup_strict") if report else None),
        "creator": g(report, "creator") if report else None,
        "creatorBalancePct": creator_balance_pct(report),
        "mutableMetadata": mutable,
        "rugcheckScoreNormalised": rc_score,
        "fetchedAt": fetched_at,
    }


def lookup_token(mint, fetch_impl=None, timeout_ms=None, now=None):
    if not is_valid_solana_mint(mint):
        return {"ok": False, "error": "That mint address is not valid base58.", "notes": []}
    now = now if now is not None else time.time() * 1000.0
    demo = demo_scorecard_for_mint(mint, now)
    if demo:
        return {"ok": True, "card": demo}
    if fetch_impl is None:
        from . import net
        fetch_impl = net.live_fetch
    timeout_ms = timeout_ms if timeout_ms is not None else LOOKUP_TIMEOUT_MS
    notes = []
    report_url, summary_url, dex_url = build_public_lookup_urls(mint)
    report_result = fetch_json(report_url, fetch_impl, timeout_ms)
    summary_result = fetch_json(summary_url, fetch_impl, timeout_ms)
    dex_result = fetch_json(dex_url, fetch_impl, timeout_ms)

    if not report_result["ok"]:
        notes.append("RugCheck report %s. Scoring will use whatever public data is still available."
                     % report_result["error"])
    if not summary_result["ok"]:
        notes.append("RugCheck summary %s." % summary_result["error"])
    if not dex_result["ok"]:
        notes.append("DexScreener %s. Liquidity and trading checks may be incomplete." % dex_result["error"])

    report = report_result["data"] if report_result["ok"] else None
    summary = summary_result["data"] if summary_result["ok"] else None
    if dex_result["ok"]:
        data = dex_result["data"]
        if data is None:
            raise _Throw("Cannot read properties of null (reading 'pairs')")
        pairs = g(data, "pairs")
        if pairs is None:
            pairs = []
    else:
        pairs = None

    if not js_truthy(report) and not js_truthy(summary) and (not pairs or len(pairs) == 0):
        return {"ok": False,
                "error": "Public scanners did not return data for this mint. Try again in a moment, or use a demo "
                         "button.",
                "notes": notes}
    if pairs is not None and len(pairs) == 0:
        notes.append("DexScreener found no Solana pairs for this mint.")
    snapshot = build_live_snapshot(mint, report, summary, pairs, notes, iso_from_ms(now))
    return {"ok": True, "card": score_snapshot(snapshot, now)}
