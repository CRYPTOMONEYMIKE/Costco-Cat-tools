"""Faithful port of the bubble-xray web app src/lib/summary.ts (buildPlainSummary)."""
import datetime

from .format import format_pct, format_usd, utc_stamp
from .verdict import build_verdict


def parse_iso(s):
    if isinstance(s, datetime.datetime):
        return s
    t = str(s)
    if t.endswith("Z"):
        t = t[:-1] + "+00:00"
    d = datetime.datetime.fromisoformat(t)
    if d.tzinfo is None:
        d = d.replace(tzinfo=datetime.timezone.utc)
    return d


def build_plain_summary(result):
    verdict = build_verdict(result["analysis"], {
        "holdersMissing": result["holdersMissing"],
        "graphEmpty": result["graphEmpty"],
        "graphFailed": result["graphFailed"],
    })
    liq = result["market"]["liquidityUsd"]
    lines = [
        "Costco Cat Holder Bubble Map & Bundle X-Ray",
        "%s (%s)" % (result["name"], result["symbol"]),
        "Mint: %s" % result["mint"],
        "Scanned %s" % utc_stamp(parse_iso(result["scannedAt"])),
        "",
        verdict,
        "Top cluster: %s" % format_pct(result["analysis"]["topClusterPct"]),
        "Linked wallets: %s" % _s(result["analysis"]["linkedWalletCount"]),
        "Top-10 excluding labeled pools/lockers: %s" % format_pct(result["analysis"]["top10ExInfraPct"]),
        "Liquidity: %s" % (format_usd(liq) if liq > 0 else "None reported"),
        "Price: %s" % format_usd(result["market"]["priceUsd"], 6),
        "",
        "NFA \u00b7 Research aid only. Not affiliated with Costco Wholesale.",
    ]
    return "\n".join(lines)


def _s(v):
    from .jsutil import js_number_to_string
    return js_number_to_string(v) if isinstance(v, (int, float)) else str(v)
