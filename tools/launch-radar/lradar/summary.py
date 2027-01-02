"""Faithful port of the Launch Radar web app v2 src/lib/summary.ts, checklist.ts and copyRules.ts."""
import re

from .format import format_timestamp, shorten_ca

DISCLAIMER = "NFA \u00b7 Research aid only"
AFFILIATION = "Not affiliated with Costco Wholesale."
SITE = "costcocat.com"

FORBIDDEN_COPY = [re.compile(r"\$CCAT\b", re.I), re.compile(r"\bdoxxed\b", re.I), re.compile(r"\bdoxed\b", re.I),
                  re.compile(r"zero minimum", re.I)]

FIFTEEN_SECOND_CHECKLIST = [
    "Confirm the full contract address from a source you already trust. Names and tickers collide.",
    "Read pool liquidity and pair age before the first 5 minutes of hype.",
    "Check whether sells are keeping up with buys. A buy-only chart can be a trap.",
    "Look at FDV versus liquidity. Thin pools make exits expensive.",
    "Never paste a seed phrase or private key into any scanner, including this one.",
    "A high Safety Score is not a promise. This is a research aid, not financial advice.",
]


def find_forbidden_copy(text):
    return [p.pattern for p in FORBIDDEN_COPY if p.search(text)]


def build_share_summary(card):
    checks = "\n".join("\u2022 %s: %s/%s \u2014 %s" % (c["title"], _n(c["score"]), _n(c["max"]), c["plain"])
                       for c in card["checks"])
    return "\n".join([
        "Costco Cat Launch Radar",
        "%s ($%s)" % (card["name"], card["symbol"]),
        "CA: %s" % shorten_ca(card["mint"], 4),
        "Safety Score: %s/100 \u00b7 %s" % (_n(card["score"]), card["verdict"]),
        ("Mode: %s" % (card.get("demoLabel") if card.get("demoLabel") is not None else "FICTIONAL DEMO"))
        if card["source"] == "demo" else "Mode: live public DexScreener scan",
        "",
        checks,
        "",
        card["takeaway"],
        "Scanned: %s" % format_timestamp(card["fetchedAt"]),
        DISCLAIMER,
        AFFILIATION,
        SITE,
    ])


def _n(v):
    from .jsutil import js_number_to_string
    if isinstance(v, float):
        return js_number_to_string(v)
    return str(v)
