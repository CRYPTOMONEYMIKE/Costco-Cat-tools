"""Telegram rendering for Red Flag Wall (list, case study, checklist, share text).
Label-safe: no @ mentions and no clickable links (domains are shown with a word joiner)."""
from .data import CASE_STUDIES, CATEGORIES, SEVERITIES
from .sanitize import sanitize_display_text
from .search import filter_cases
from .share import CASE_BADGE, NFA_LINE, format_share_summary

ICON = "\U0001F6A9"
NFA = NFA_LINE + "."
SEV_ICON = {"Critical": "\U0001F534", "High": "\U0001F7E0", "Medium": "\U0001F7E1"}
PAGE = 5


def label_safe(text):
    """Break @ mentions and bare domains so Telegram does not turn text into mentions or links."""
    s = str(text)
    s = s.replace("@", "@\u2060")
    for tld in (".example", ".com", ".app", ".io", ".xyz", ".net", ".org"):
        s = s.replace(tld, ".\u2060" + tld[1:])
    return s


def d(text):
    return label_safe(sanitize_display_text(text))


def case_number(study):
    for i, c in enumerate(CASE_STUDIES):
        if c["id"] == study["id"]:
            return i + 1
    return 0


def results_for(view):
    return filter_cases(CASE_STUDIES, view.get("query", ""), view.get("category", "All"), view.get("severity", "All"))


def _filters_line(view):
    bits = []
    if view.get("query"):
        bits.append('search "%s"' % d(view["query"]))
    if view.get("category", "All") != "All":
        bits.append("category " + view["category"])
    if view.get("severity", "All") != "All":
        bits.append("severity " + view["severity"])
    return ("Filters: " + " \u00b7 ".join(bits)) if bits else "Filters: none (all cases)"


def list_text(view):
    res = results_for(view)
    pages = max(1, (len(res) + PAGE - 1) // PAGE)
    page = min(max(0, int(view.get("page", 0))), pages - 1)
    lines = [
        ICON + " Red Flag Wall: rug-pull & scam case studies",
        "",
        "Fictionalized, anonymized breakdowns of real crypto scam patterns: the setup, the bait, the on-chain tells",
        "and the exit. Every case is an EDUCATIONAL CASE STUDY.",
        "",
        _filters_line(view),
        "Showing %d of %d educational case studies%s" % (len(res), len(CASE_STUDIES),
                                                        (" \u00b7 page %d/%d" % (page + 1, pages)) if pages > 1 else ""),
        "",
    ]
    if not res:
        lines.append("No case studies match that search. Try a pattern, red flag, or chain name.")
    for st in res[page * PAGE:(page + 1) * PAGE]:
        n = case_number(st)
        lines.append("%d. %s %s (%s)" % (n, SEV_ICON.get(st["severity"], ""), d(st["title"]), d(st["fictionalTicker"])))
        lines.append("    %s \u00b7 %s \u00b7 %s" % (d(st["pattern"]), d(st["chain"]), d(st["severity"])))
        lines.append("    " + d(st["summary"]))
        lines.append("    \U0001F6A9 " + " | ".join(d(f) for f in st["redFlags"][:3]))
        lines.append("")
    if res:
        lines.append("Tap a case number below to open it (timeline, 15-second checklist, share text, PNG receipt card).")
    lines.append("Search: /redflagwall <words> \u00b7 Open: /redflagwall <number> \u00b7 Help: /redflagwall help")
    lines.append("")
    lines.append(NFA)
    return "\n".join(lines)


def case_text(study):
    n = case_number(study)
    lines = [
        "%s Case %d \u00b7 %s" % (ICON, n, CASE_BADGE),
        "",
        d(study["title"]),
        "%s \u00b7 %s \u00b7 %s \u00b7 %s %s" % (d(study["pattern"]), d(study["chain"]), d(study["fictionalTicker"]),
                                              SEV_ICON.get(study["severity"], ""), d(study["severity"])),
        "",
        d(study["summary"]),
        "",
        "How This Rug Worked",
    ]
    for i, step in enumerate(study["timeline"]):
        lines.append("%d. %s: %s" % (i + 1, d(step["title"]), d(step["detail"])))
    lines += ["", "\u2705 How to Spot It in 15 Seconds"]
    for c in study["spotChecks"]:
        lines.append("\u2610 " + d(c))
    lines += ["", "\U0001F6A9 Red flags"]
    for f in study["redFlags"]:
        lines.append("\u2022 " + d(f))
    lines += ["", "\U0001F4A1 Lesson: " + d(study["lesson"]), "", NFA]
    return "\n".join(lines)


def checklist_text(study):
    lines = ["\u2705 15-second checklist \u00b7 Case %d: %s (%s)" % (case_number(study), d(study["title"]), CASE_BADGE), ""]
    lines += ["\u2610 " + d(c) for c in study["spotChecks"]]
    lines += ["", "\U0001F6A9 Red flags"]
    lines += ["\u2022 " + d(f) for f in study["redFlags"]]
    lines += ["", "\U0001F4A1 " + d(study["lesson"]), "", NFA]
    return "\n".join(lines)


def share_text(study):
    return label_safe(format_share_summary(study))


def usage():
    cats = ", ".join(CATEGORIES)
    return "\n".join([
        ICON + " Red Flag Wall: searchable archive of rug-pull & scam case studies.",
        "",
        "Browse %d fictionalized EDUCATIONAL CASE STUDY breakdowns. Each case has a timeline (How This Rug Worked)," % len(CASE_STUDIES),
        "a 15-second checklist, red flags, a lesson, a plain-text share summary and a 1200x675 PNG receipt card.",
        "",
        "Commands:",
        "/redflagwall - show the wall (or your last search)",
        "/redflagwall <words> - search by title, pattern, red flag or chain (e.g. /redflagwall freeze authority)",
        "/redflagwall <number> - open a case (1-%d)" % len(CASE_STUDIES),
        "/redflagwall case <number or id> - open a case",
        "/redflagwall checklist <number> - 15-second checklist for a case",
        "/redflagwall share <number> - plain-text X / Telegram summary",
        "/redflagwall card <number> - 1200x675 PNG receipt card",
        "/redflagwall cat <category> - filter: " + cats,
        "/redflagwall sev <severity> - filter: " + ", ".join(SEVERITIES),
        "/redflagwall all - clear search and filters",
        "Alias: /flagwall",
        "",
        "Read-only. Never connects a wallet, never asks you to sign, never wants a seed phrase.",
        NFA,
    ])


def blocked():
    return ("\U0001F6D1 That looks like a seed phrase or private key, so I did not use it. Never share those with "
            "anyone, anywhere. If you pasted a real one, move funds to a new wallet. Red Flag Wall never needs "
            "a wallet, seed phrase or key. Type /redflagwall to browse. " + NFA)


def not_found(arg):
    return ICON + " No case matches \"%s\". Use a number from 1 to %d, or type /redflagwall to see the list." % (
        d(str(arg))[:40], len(CASE_STUDIES))
