"""Port of src/lib/signals.ts."""
import math

from .format import format_risk_score, format_timestamp, format_usd, short_addr
from .jsutil import js_number_to_string, js_upper
from .official import OFFICIAL_CCAT_MINT


def compute_gap(original, clones, now):
    if not original or len(clones) == 0:
        return None
    top = sorted(clones, key=lambda c: -c["liquidityUsd"] if not math.isnan(c["liquidityUsd"]) else 0)[0]
    op = original.get("pairCreatedAt")
    tp = top.get("pairCreatedAt")
    original_age = max(0, (now - op) / 86_400_000) if op else None
    clone_age = max(0, (now - tp) / 86_400_000) if tp else None
    if top["liquidityUsd"] > 0:
        gap = original["liquidityUsd"] / top["liquidityUsd"]
    elif original["liquidityUsd"] > 0:
        gap = math.inf
    else:
        gap = None
    age_gap = original_age - clone_age if original_age is not None and clone_age is not None else None
    return {
        "liquidityGap": gap,
        "ageGapDays": age_gap,
        "originalLiquidity": original["liquidityUsd"],
        "cloneLiquidity": top["liquidityUsd"],
        "originalAgeDays": original_age,
        "cloneAgeDays": clone_age,
    }


def collect_spoof_warnings(original, clones):
    warnings = []
    if not original:
        return warnings
    for clone in clones:
        if js_upper(clone["symbol"]) == js_upper(original["symbol"]):
            warnings.append("Identical ticker: %s on a different mint (%s)" % (clone["symbol"], short_addr(clone["mint"], 5)))
        elif js_upper(clone["name"]) == js_upper(original["name"]):
            warnings.append("Identical name: %s on a different mint (%s)" % (clone["name"], short_addr(clone["mint"], 5)))
        for w in clone["warnings"]:
            warnings.append("%s (%s): %s" % (clone["symbol"], short_addr(clone["mint"], 4), w))
    out = []
    for w in warnings:
        if w not in out:
            out.append(w)
    return out[:12]


def build_verdict(official_reference, original, clones, serial_count, query_display):
    if official_reference:
        lookalikes = len(clones)
        if lookalikes > 0:
            text = ("You searched Costco Cat. The official mint is %s. Tickers can be copied, so compare the full address "
                    "character by character. This scan also found %d other token%s using a similar ticker. Those are "
                    "different mints, not the official Costco Cat contract." % (
                        OFFICIAL_CCAT_MINT, lookalikes, "" if lookalikes == 1 else "s"))
        else:
            text = ("You searched Costco Cat. The official mint is %s. Always compare the full address on costcocat.com "
                    "before you trust any ticker." % OFFICIAL_CCAT_MINT)
        return {"verdict": "official", "headline": "Official Verified Reference", "plainEnglish": text}
    if not original:
        return {"verdict": "empty", "headline": "No Solana match yet",
                "plainEnglish": "We could not find a Solana token for %s. Check the spelling, or paste the full contract address." % query_display}
    if serial_count > 0 and len(clones) > 0:
        return {"verdict": "warning", "headline": "Lookalikes and a shared creator wallet",
                "plainEnglish": ("We found %d lookalike%s of %s, and at least two tokens share the same creator wallet. "
                                 "That is a serial-rugger pattern: one wallet launching copy after copy. Stick to the full "
                                 "mint address of the token you actually meant." % (
                                     len(clones), "" if len(clones) == 1 else "s", original["symbol"]))}
    if len(clones) > 0:
        clone = clones[0]
        return {"verdict": "warning", "headline": "%d lookalike%s found" % (len(clones), "" if len(clones) == 1 else "s"),
                "plainEnglish": ("The likely original %s is %s with about %s liquidity and %s daily volume. A lookalike uses "
                                 "a similar name but a different mint, such as %s with %s liquidity. Same ticker does not "
                                 "mean same coin." % (original["symbol"], short_addr(original["mint"], 5),
                                                      format_usd(original["liquidityUsd"]), format_usd(original["volume24h"]),
                                                      short_addr(clone["mint"], 5), format_usd(clone["liquidityUsd"])))}
    rug = original.get("rug")
    if len(original["warnings"]) > 0 and not (isinstance(rug, dict) and rug.get("jupVerified")):
        return {"verdict": "caution", "headline": "No clones spotted, but check the flags",
                "plainEnglish": "We did not find a same-ticker clone for %s, but this mint still has warning signs: %s. Read the receipts below before you trust it." % (
                    original["symbol"], ", ".join(original["warnings"][:3]))}
    return {"verdict": "clean", "headline": "Likely original, no lookalikes in this scan",
            "plainEnglish": "%s (%s) stood out as the likely original. This scan did not find another Solana token using the same ticker with weaker liquidity or a newer pair. Still compare the full mint address yourself." % (
                original["name"], original["symbol"])}


def summarize_for_share(result):
    q = result["query"]
    lines = [
        "Costco Cat Copycat & Serial-Rugger Radar",
        "Search: " + (q["display"] or q["normalized"]),
        "Verdict: " + result["headline"],
        "Clone count: " + js_number_to_string(result["cloneCount"]),
    ]
    o = result.get("original")
    if o:
        lead = "Oldest mint in cluster" if result["fictional"] else "Likely original"
        lines.append("%s: %s %s" % (lead, o["symbol"], o["mint"]))
        lines.append("Liquidity %s \u00b7 24h volume %s" % (format_usd(o["liquidityUsd"]), format_usd(o["volume24h"])))
        rug = o.get("rug")
        if isinstance(rug, dict) and rug.get("creator"):
            lines.append("Creator: " + rug["creator"])
        if isinstance(rug, dict) and rug.get("scoreNormalised") is not None:
            lines.append("RugCheck risk score: " + format_risk_score(rug.get("scoreNormalised")))
    lines.append("Scanned " + format_timestamp(result["scannedAt"]))
    if result["clones"]:
        c = result["clones"][0]
        lines.append("Top lookalike: %s %s" % (c["symbol"], c["mint"]))
    if result["officialReference"] and result.get("officialMint"):
        lines.append("Official Costco Cat mint: " + result["officialMint"])
    lines.append(result["plainEnglish"])
    lines.append("costcocat.com")
    lines.append("NFA \u00b7 Paper research aid only")
    return "\n".join(lines)
