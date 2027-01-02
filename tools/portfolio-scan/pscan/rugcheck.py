"""RugCheck report mapping, port of portfolio-scan v3 web src/lib/rugcheck.ts."""
import math
import re
import urllib.parse

from .constants import SYSTEM_PROGRAM_ID, TOKEN_2022_PROGRAM_ID
from .jsnum import js_number

_FEE_RE = re.compile(r"transfer fee[^0-9]*([0-9]+(?:\.[0-9]+)?)\s*%", re.ASCII)


def _num(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def _finite(x):
    return _num(x) and math.isfinite(x)


def _js_str(v):
    """Mimic JavaScript String(v) for the primitive values that appear in risk text."""
    if v is None:
        return "null"
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, float):
        if v.is_integer() and math.isfinite(v):
            return str(int(v))
        return repr(v)
    return str(v)


def _or_default(d, key, default):
    """Mimic `d.key ?? default` (None when missing or null)."""
    if not isinstance(d, dict):
        return default
    v = d.get(key)
    return default if v is None else v


def risk_text(risks):
    return " | ".join("%s %s %s" % (_js_str(_or_default(r, "name", "")), _js_str(_or_default(r, "description", "")),
                                   _js_str(_or_default(r, "value", ""))) for r in risks).lower()


def normalize_authority(value):
    if value is None:
        return None
    if isinstance(value, str):
        trimmed = value.strip()
        if not trimmed or trimmed == SYSTEM_PROGRAM_ID:
            return None
        return trimmed
    if isinstance(value, (dict, list)):
        if isinstance(value, dict):
            for key in ["pubkey", "authority", "address", "mintAuthority", "freezeAuthority"]:
                if isinstance(value.get(key), str):
                    return normalize_authority(value.get(key))
        # Full /report payloads often return the authority account object itself.
        # That object is not proof the mint/freeze authority is still active.
        return None
    return None


def _read_authority(report, kind):
    token = report.get("token")
    token_value = token.get(kind + "Authority") if isinstance(token, dict) else None
    top_value = report.get(kind + "Authority")
    a = normalize_authority(token_value)
    return a if a is not None else normalize_authority(top_value)


def _market_liquidity_usd(market):
    lp = market.get("lp") if isinstance(market, dict) else None
    base = _or_default(lp, "baseUSD", 0)
    quote = _or_default(lp, "quoteUSD", 0)
    return (_num_or_zero(base)) + (_num_or_zero(quote))


def _num_or_zero(v):
    # JS: Number.isFinite(base) ? base : 0  (no coercion)
    return v if _finite(v) else 0


def read_lp_locked_pct(report):
    markets = report.get("markets")
    if markets is None:
        markets = []
    if not isinstance(markets, list):
        markets = []
    with_lock = [m for m in markets if isinstance(m, dict) and _num(_or_default(m.get("lp"), "lpLockedPct", None))]
    if len(with_lock) > 0:
        primary = sorted(with_lock, key=lambda m: -_market_liquidity_usd(m))[0]
        primary_lock = _get_lp(primary, "lpLockedPct")
        if _num(primary_lock):
            return primary_lock
        highest = max([(_get_lp(m, "lpLockedPct") if _get_lp(m, "lpLockedPct") is not None else 0) for m in with_lock])
        return highest if _finite(highest) else None
    return report.get("lpLockedPct") if _num(report.get("lpLockedPct")) else None


def _get_lp(market, key):
    lp = market.get("lp") if isinstance(market, dict) else None
    return lp.get(key) if isinstance(lp, dict) else None


def read_extension_address(extensions, keys):
    if not extensions or not isinstance(extensions, dict):
        return None
    for key in keys:
        value = extensions.get(key)
        if isinstance(value, str) and value:
            return value
        if value and isinstance(value, dict):
            for inner in ["delegate", "authority", "programId", "transferHookProgram", "address"]:
                if isinstance(value.get(inner), str) and value.get(inner):
                    return value.get(inner)
    return None


def read_transfer_fee_bps(report, risks):
    tf = report.get("transferFee")
    if _num(tf) and math.isfinite(tf):
        return tf
    if tf and isinstance(tf, dict):
        if _num(tf.get("feeBps")):
            return tf.get("feeBps")
        if _num(tf.get("pct")):
            return _js_round(tf.get("pct") * 100)
    text = risk_text(risks)
    m = _FEE_RE.search(text)
    if m and m.group(1):
        return _js_round(js_number(m.group(1)) * 100)
    if "transfer fee" in text:
        return 1
    return None


def _js_round(x):
    return math.floor(x + 0.5)


def unavailable_rugcheck(mint):
    return {
        "mint": mint, "available": False, "tokenProgram": None, "mintAuthority": None, "freezeAuthority": None,
        "lpLockedPct": None, "scoreNormalised": None, "rugged": False, "risks": [], "topHolderPct": None,
        "top10Pct": None, "transferFeeBps": None, "permanentDelegate": None, "transferHook": None,
        "totalMarketLiquidity": None,
    }


def _truthy(v):
    if v is None or v is False:
        return False
    if isinstance(v, (int, float)) and (v == 0 or (isinstance(v, float) and math.isnan(v))):
        return False
    if v == "":
        return False
    return True


def map_rugcheck_report(mint, report):
    # JS: if (!report) -> only null/undefined (an empty {} report is still "available").
    if report is None or report is False:
        return unavailable_rugcheck(mint)
    raw_risks = report.get("risks")
    if raw_risks is None:
        raw_risks = []
    risks = [{
        "name": _or_default(r, "name", "Unknown risk"),
        "level": _or_default(r, "level", "warn"),
        "description": _or_default(r, "description", ""),
        "value": _or_default(r, "value", ""),
    } for r in raw_risks]
    holders = report.get("topHolders")
    if holders is None:
        holders = []
    top_holder_pct = None
    if len(holders) > 0 and isinstance(holders[0], dict):
        top_holder_pct = holders[0].get("pct") if holders[0].get("pct") is not None else None
    if len(holders):
        top10 = 0
        for h in holders[:10]:
            pct = h.get("pct") if isinstance(h, dict) else None
            top10 += pct if pct is not None else 0
    else:
        top10 = None
    text = risk_text(risks)
    mint_authority = _read_authority(report, "mint")
    freeze_authority = _read_authority(report, "freeze")
    ext = report.get("token_extensions") if report.get("token_extensions") is not None else None
    permanent_delegate = read_extension_address(ext, ["permanentDelegate", "permanent_delegate", "PermanentDelegate"])
    if permanent_delegate is None and "permanent delegate" in text:
        permanent_delegate = "detected"
    transfer_hook = read_extension_address(ext, ["transferHook", "transfer_hook", "TransferHook"])
    if transfer_hook is None and "transfer hook" in text:
        transfer_hook = "detected"
    ma = mint_authority or ("active" if "mint authority" in text and "mint authority disabled" not in text else None)
    fa = freeze_authority or ("active" if "freeze authority" in text and "freeze authority disabled" not in text else None)
    return {
        "mint": mint,
        "available": True,
        "tokenProgram": report["tokenProgram"] if report.get("tokenProgram") is not None else None,
        "mintAuthority": ma,
        "freezeAuthority": fa,
        "lpLockedPct": read_lp_locked_pct(report),
        "scoreNormalised": report.get("score_normalised") if _num(report.get("score_normalised")) else None,
        "rugged": _truthy(report.get("rugged")) or "rugged" in text or "liquidity removed" in text,
        "risks": risks,
        "topHolderPct": top_holder_pct,
        "top10Pct": top10,
        "transferFeeBps": read_transfer_fee_bps(report, risks),
        "permanentDelegate": permanent_delegate,
        "transferHook": transfer_hook,
        "totalMarketLiquidity": (report.get("totalMarketLiquidity")
                                  if _num(report.get("totalMarketLiquidity")) else None),
    }


def is_token_2022_program(program):
    return program == TOKEN_2022_PROGRAM_ID


def rugcheck_summary_url(mint):
    return "https://api.rugcheck.xyz/v1/tokens/%s/report/summary" % urllib.parse.quote(str(mint), safe="-_.!~*'()")


def rugcheck_report_url(mint):
    return "https://api.rugcheck.xyz/v1/tokens/%s/report" % urllib.parse.quote(str(mint), safe="-_.!~*'()")
