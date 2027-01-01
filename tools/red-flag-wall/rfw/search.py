"""Search and filters ported from the Red-Flag Wall web app src/lib/search.ts."""
from .jsutil import JS_WS_CHARS, js_lower
from .sanitize import sanitize_display_text, sanitize_search_query


def haystack_for(study):
    parts = [
        study["title"],
        study["pattern"],
        study["category"],
        study["chain"],
        study["fictionalTicker"],
        study["summary"],
        study["lesson"],
        study["severity"],
        *study["redFlags"],
        *study["spotChecks"],
        *[v for step in study["timeline"] for v in (step["title"], step["detail"])],
    ]
    return " ".join(js_lower(sanitize_display_text(part)) for part in parts)


def matches_query(study, raw_query):
    query = js_lower(sanitize_search_query(raw_query))
    if not query:
        return True
    haystack = haystack_for(study)
    return all(token in haystack for token in query.split(" "))


def filter_cases(studies, raw_query, category, severity):
    out = []
    for study in studies:
        if category != "All" and study["category"] != category:
            continue
        if severity != "All" and study["severity"] != severity:
            continue
        if matches_query(study, raw_query):
            out.append(study)
    return out


def find_case_by_id(studies, raw_id):
    cid = js_lower(raw_id.strip(JS_WS_CHARS))
    for study in studies:
        if study["id"] == cid:
            return study
    return None
