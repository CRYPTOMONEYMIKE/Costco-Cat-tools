"""Faithful port of the Rug-Check Scorecard web app src/lib/summary.ts."""
from .base58 import shorten_mint
from .format import format_timestamp
from .scoring import js_string

DISCLAIMER = "NFA \u00b7 Research aid only"
PNG_DISCLAIMER = DISCLAIMER
AFFILIATION = "Not affiliated with Costco Wholesale."


def build_share_summary(card):
    checks = "\n".join(
        "\u2022 %s: %s/20 \u2014 %s" % (js_string(c.get("title")), js_string(c.get("score")), js_string(c.get("plain")))
        for c in card["checks"])
    demo_label = card.get("demoLabel")
    return "\n".join([
        "Costco Cat Rug-Check",
        "%s ($%s)" % (js_string(card.get("name")), js_string(card.get("symbol"))),
        "CA: " + shorten_mint(card["mint"], 4),
        "Grade %s \u00b7 %s/100" % (js_string(card.get("grade")), js_string(card.get("score"))),
        "Mode: " + js_string(demo_label) if demo_label else "Mode: %s public scan" % js_string(card.get("source")),
        "",
        checks,
        "",
        js_string(card.get("takeaway")),
        "Scanned: " + format_timestamp(card.get("fetchedAt")),
        DISCLAIMER,
        "costcocat.com",
    ])
