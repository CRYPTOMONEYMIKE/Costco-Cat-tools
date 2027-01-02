"""Share summary and receipt-card model ported from the Red-Flag Wall web app src/lib/share.ts."""
from .sanitize import sanitize_display_text

NFA_LINE = "NFA \u00b7 Research aid only"
CASE_BADGE = "EDUCATIONAL CASE STUDY"
SITE_MARK = "costcocat.com"


def format_share_summary(study):
    flags = ["%d. %s" % (i + 1, sanitize_display_text(f)) for i, f in enumerate(study["redFlags"][:3])]
    checks = ["%d. %s" % (i + 1, sanitize_display_text(c)) for i, c in enumerate(study["spotChecks"][:4])]
    return "\n".join([
        CASE_BADGE,
        "%s (%s)" % (sanitize_display_text(study["title"]), sanitize_display_text(study["fictionalTicker"])),
        "Pattern: " + sanitize_display_text(study["pattern"]),
        "Severity: %s \u00b7 Chain: %s" % (sanitize_display_text(study["severity"]), sanitize_display_text(study["chain"])),
        "",
        sanitize_display_text(study["summary"]),
        "",
        "Top red flags:",
        *flags,
        "",
        "How to spot it in 15 seconds:",
        *checks,
        "",
        NFA_LINE,
        SITE_MARK,
    ])


def build_receipt_card_model(study):
    return {
        "width": 1200,
        "height": 675,
        "badge": CASE_BADGE,
        "title": sanitize_display_text(study["title"], 80),
        "severity": sanitize_display_text(study["severity"], 16),
        "chain": sanitize_display_text(study["chain"], 24),
        "ticker": sanitize_display_text(study["fictionalTicker"], 16),
        "flags": [sanitize_display_text(f, 90) for f in study["redFlags"][:3]],
        "nfa": NFA_LINE,
        "site": SITE_MARK,
        "brand": "Costco Cat Red-Flag Wall",
    }
