"""Faithful port of the bubble-xray web app src/lib/verdict.ts."""
from .clusters import truthy
from .format import format_pct
from .jsutil import js_number_to_string, js_round

HONEST_LIMIT = ("On-chain links only show wallets that interacted directly. Clusters funded through a CEX or bridge "
                "may not appear.")


def build_verdict(analysis, options=None):
    options = options or {}
    if truthy(options.get("holdersMissing")):
        return "No top-holder list came back for this mint, so the bubble map cannot judge concentration yet."
    if len(analysis["nodes"]) == 0:
        return "No holders were available to map."
    if truthy(options.get("graphFailed")) and analysis["linkedClusterCount"] == 0:
        return "Insider-cluster data could not be loaded, so linked wallets cannot be judged from this scan."
    if analysis["linkedClusterCount"] == 0:
        return "No linked insider clusters found in top holders."
    cluster_word = "cluster" if analysis["linkedClusterCount"] == 1 else "clusters"
    wallet_word = "wallet" if analysis["linkedWalletCount"] == 1 else "wallets"
    return ("%s linked %s control %s of supply across %s %s \u2014 top cluster alone holds %s." % (
        js_number_to_string(analysis["linkedClusterCount"]), cluster_word, format_pct(analysis["linkedSupplyPct"]),
        js_number_to_string(analysis["linkedWalletCount"]), wallet_word, format_pct(analysis["topClusterPct"])))


def _locale(n):
    from .format import format_number
    # Math.round then toLocaleString("en-US")
    return format_number(js_round(n))


def build_technical_notes(analysis, report, market):
    notes = [
        "Top-10 concentration, raw: %s." % format_pct(analysis["top10RawPct"]),
        "Top-10 concentration excluding labeled pools, lockers, exchanges, and burns: %s." % format_pct(analysis["top10ExInfraPct"]),
        "Linked cluster count: %s." % js_number_to_string(analysis["linkedClusterCount"]),
        "Labeled pool / locker / exchange wallets in the map: %s." % js_number_to_string(analysis["infraCount"]),
    ]
    if market["pairCount"] == 0:
        notes.append("No DexScreener pair matched this mint as the base token.")
    elif not (market["liquidityUsd"] > 0):
        notes.append("Matched pairs report zero liquidity.")
    else:
        notes.append("Matched base-token liquidity: about $%s." % _locale(market["liquidityUsd"]))
    risks = report.get("risks") if isinstance(report, dict) else None
    if not isinstance(risks, list):
        risks = []
    if len(risks) == 0:
        notes.append("RugCheck listed no risk flags.")
    else:
        parts = []
        for risk in risks:
            if isinstance(risk, dict):
                name = risk.get("name")
                level = risk.get("level")
                s = _js_str(name)
                if truthy(level):
                    s += " (%s)" % _js_str(level)
            else:
                s = "undefined"
            parts.append(s)
        notes.append("RugCheck risk flags: %s." % "; ".join(parts))
    sn = report.get("score_normalised") if isinstance(report, dict) else None
    if isinstance(sn, (int, float)) and not isinstance(sn, bool):
        notes.append("RugCheck normalised score: %s." % js_number_to_string(sn))
    notes.append(HONEST_LIMIT)
    return notes


def _js_str(v):
    if v is None:
        return "undefined"
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return js_number_to_string(v)
    if isinstance(v, str):
        return v
    return str(v)
