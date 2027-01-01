"""Static-ready SEO page bundles for costcocat.com (Receipts Ledger Phase 2).

Label-safe: callers named without @, contract addresses shortened, no buy/DEX links, NFA on every page.
"""
import html
import json
import os
import re

from . import db as D
from . import fmt as F
from . import query as Q
from . import scoring as S


def scrub(text):
    """Label-safe cleanup without the Telegram 3900-character cap."""
    text = re.sub(r"@(?=[A-Za-z0-9_])", "", text)
    text = F.MINT_RE.sub(lambda m: F.short_ca(m.group(0)), text)
    lines = [ln for ln in text.split("\n") if not any(h in ln.lower() for h in F.BANNED_HOSTS)]
    return "\n".join(lines)


SITE = "https://costcocat.com"
BOT = "https://t.me/CostcopussycatCCAT_bot"
SLUG_RE = re.compile(r"[^a-z0-9_-]+")


def slug(s):
    s = SLUG_RE.sub("-", str(s or "").strip().lower()).strip("-")
    return s[:60] or "item"


def _pct(v):
    return F.pct(v)


def _risk(v):
    return "n/a" if v is None else "%.0f" % v


def caller_page(conn, row):
    summary = Q.get_caller_summary(conn, row["handle"], receipts=6) or {}
    handle = row["handle"]
    n = row.get("total_calls") or 0
    rugs = row.get("rug_count") or 0
    rate = (100.0 * rugs / n) if n else 0
    label = S.risk_label(row.get("risk_score"))
    title = "%s caller receipts | Costco Cat" % handle
    desc = ("Saved receipts for %s: %d logged token calls, %d crashed (%.0f%%), risk score %s. "
            "Paper research from public posts, not financial advice.") % (handle, n, rugs, rate, _risk(row.get("risk_score")))
    faqs = [
        {"q": "What does the %s caller ledger show?" % handle,
         "a": "It counts saved public posts that named a token, then shows how those tokens moved over 1 hour, 24 hours and 7 days."},
        {"q": "Does a high crash count mean %s is a scammer?" % handle,
         "a": "No. The ledger is a factual record of calls and later prices. It does not say anyone was paid or acted with intent."},
        {"q": "How can I look up this caller in Telegram?",
         "a": "In the Costco Cat Telegram group, type /ledger %s. For a token, type /receipts and the ticker." % handle},
    ]
    receipts = []
    for r in summary.get("receipts") or []:
        receipts.append({
            "ticker": r.get("ticker"),
            "ca": F.short_ca(r.get("mint")),
            "posted_at": r.get("posted_at"),
            "claim_kind": r.get("claim_kind"),
            "crashed": bool(r.get("crashed")),
            "r1": r.get("r1"), "r24": r.get("r24"), "r7": r.get("r7"),
        })
    return {
        "kind": "caller",
        "slug": slug(handle),
        "handle": handle,
        "title": title,
        "meta_description": desc,
        "risk_label": label,
        "stats": {
            "total_calls": n,
            "total_posts": row.get("total_posts"),
            "rug_count": rugs,
            "crash_rate_pct": round(rate, 1),
            "post_crash_claims": row.get("post_crash_claims"),
            "coordinated_cluster_count": row.get("coordinated_cluster_count"),
            "avg_1h_return": row.get("avg_1h_return"),
            "avg_24h_return": row.get("avg_24h_return"),
            "avg_7d_return": row.get("avg_7d_return"),
            "risk_score": row.get("risk_score"),
            "first_seen": row.get("first_seen"),
        },
        "receipts": receipts,
        "faqs": faqs,
        "links": {
            "site": SITE,
            "telegram_bot": BOT,
            "ledger_command": "/ledger %s" % handle,
            "leaderboard_command": "/leaderboard",
            "index": "index.html",
        },
        "nfa": F.NFA,
    }


def token_page(conn, row):
    rec = Q.get_token_receipts(conn, row["mint"], max_calls=8) or {}
    ticker = row.get("ticker") or rec.get("ticker") or "token"
    ca = F.short_ca(row["mint"])
    title = "$%s token receipts | Costco Cat" % re.sub(r"[^A-Za-z0-9_.-]", "", str(ticker))[:16]
    desc = ("Red Flags receipts for $%s (%s): %s logged posts from %s callers. "
            "Crash timeline and coordinated-push notes. Not financial advice.") % (
        ticker, ca, row.get("total_posts") or rec.get("total_posts") or 0, row.get("callers") or rec.get("callers") or 0)
    callers = []
    for c in rec.get("first_calls") or []:
        callers.append({
            "handle": c.get("caller_handle"),
            "posted_at": c.get("posted_at"),
            "claim_kind": c.get("claim_kind"),
            "r24": c.get("r24"),
            "r7": c.get("r7"),
        })
    faqs = [
        {"q": "What are the receipts for $%s?" % ticker,
         "a": "They list saved public posts that pushed this token and what the pool did afterward, including a verified crash when one was recorded."},
        {"q": "Where is the contract address?",
         "a": "Only a shortened contract address is shown (%s). Full addresses and buy links are left off on purpose." % ca},
        {"q": "How do I check this token in Telegram?",
         "a": "In the Costco Cat Telegram group, type /receipts $%s." % ticker},
    ]
    return {
        "kind": "token",
        "slug": slug("%s-%s" % (ticker, (row["mint"] or "")[:6])),
        "ticker": ticker,
        "ca": ca,
        "title": title,
        "meta_description": desc,
        "redflag_posted_at": row.get("redflag_posted_at"),
        "crash_at": row.get("crash_at"),
        "crash_drop_pct": row.get("crash_drop_pct"),
        "total_posts": row.get("total_posts") or rec.get("total_posts") or 0,
        "callers_count": row.get("callers") or rec.get("callers") or 0,
        "post_crash_claims": rec.get("post_crash_claims") or 0,
        "callers": callers,
        "clusters": [{"caller_count": c.get("caller_count"), "window_start": c.get("window_start"),
                      "notes": c.get("notes")} for c in (rec.get("clusters") or [])],
        "faqs": faqs,
        "links": {
            "site": SITE,
            "telegram_bot": BOT,
            "receipts_command": "/receipts $%s" % ticker,
            "ledger_command": "/ledger",
            "index": "../index.html",
        },
        "nfa": F.NFA,
    }


def _faq_html(faqs):
    bits = ["<section><h2>FAQ</h2>"]
    for f in faqs:
        bits.append("<h3>%s</h3><p>%s</p>" % (html.escape(f["q"]), html.escape(f["a"])))
    bits.append("</section>")
    return "\n".join(bits)


def _faq_md(faqs):
    bits = ["## FAQ", ""]
    for f in faqs:
        bits.append("### %s" % f["q"])
        bits.append("")
        bits.append(f["a"])
        bits.append("")
    return "\n".join(bits)


def _links_html(links, prefix=""):
    return (
        "<p>More: <a href=\"%s\">costcocat.com</a> · "
        "<a href=\"%s\">Costco Cat Telegram bot</a> · "
        "<a href=\"%sindex.html\">Receipts index</a></p>"
        "<p>Telegram: <code>%s</code> · <code>%s</code></p>"
        % (html.escape(links["site"]), html.escape(links["telegram_bot"]), prefix,
           html.escape(links.get("ledger_command") or "/ledger"),
           html.escape(links.get("receipts_command") or links.get("leaderboard_command") or "/receipts"))
    )


def render_html(page):
    prefix = "" if page["kind"] == "caller" else "../"
    # caller pages live in seo/callers/, token pages in seo/tokens/, index at seo/index.html
    if page["kind"] == "caller":
        prefix = "../"
    body = []
    if page["kind"] == "caller":
        st = page["stats"]
        body.append("<h1>Caller receipts: %s</h1>" % html.escape(page["handle"]))
        body.append("<p>Risk label: %s. Logged calls: %s tokens. Crashed: %s (%.0f%%). Post-crash claims: %s. Coordinated-push clusters: %s.</p>" % (
            html.escape(str(page.get("risk_label") or "n/a")), st["total_calls"], st["rug_count"], st["crash_rate_pct"],
            st.get("post_crash_claims") or 0, st.get("coordinated_cluster_count") or 0))
        body.append("<p>Average move after the first logged call: 1h %s, 24h %s, 7d %s.</p>" % (
            html.escape(_pct(st.get("avg_1h_return"))), html.escape(_pct(st.get("avg_24h_return"))), html.escape(_pct(st.get("avg_7d_return")))))
        body.append("<h2>Notable receipts</h2><ul>")
        for r in page["receipts"]:
            body.append("<li>%s %s — 24h %s, 7d %s%s</li>" % (
                html.escape(F.tick(r.get("ticker"))), html.escape(r.get("ca") or ""),
                html.escape(_pct(r.get("r24"))), html.escape(_pct(r.get("r7"))),
                " — crashed" if r.get("crashed") else ""))
        body.append("</ul>")
    else:
        body.append("<h1>Token receipts: %s</h1>" % html.escape(F.tick(page.get("ticker"))))
        body.append("<p>Short contract address: %s. Logged posts: %s from %s callers. Red Flag posted: %s.</p>" % (
            html.escape(page.get("ca") or ""), page.get("total_posts"), page.get("callers_count"),
            html.escape(str(page.get("redflag_posted_at") or "not recorded"))))
        if page.get("crash_at"):
            body.append("<p>Crash recorded %s%s.</p>" % (
                html.escape(str(page["crash_at"])),
                (" (%.0f%%)" % page["crash_drop_pct"]) if isinstance(page.get("crash_drop_pct"), (int, float)) else ""))
        body.append("<h2>Callers (first post each)</h2><ul>")
        for c in page["callers"]:
            body.append("<li>%s — 24h %s, 7d %s</li>" % (
                html.escape(str(c.get("handle") or "")), html.escape(_pct(c.get("r24"))), html.escape(_pct(c.get("r7")))))
        body.append("</ul>")
    body.append(_faq_html(page["faqs"]))
    body.append(_links_html(page["links"], prefix))
    body.append("<p>%s</p>" % html.escape(page["nfa"]))
    doc = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>%s</title>
<meta name="description" content="%s">
<link rel="canonical" href="%s/receipts/%s/%s">
<meta name="robots" content="index,follow">
</head>
<body>
%s
</body>
</html>
""" % (html.escape(page["title"]), html.escape(page["meta_description"]), SITE,
       "callers" if page["kind"] == "caller" else "tokens", html.escape(page["slug"]),
       "\n".join(body))
    return scrub(doc)


def render_md(page):
    lines = ["# %s" % page["title"], "", page["meta_description"], ""]
    if page["kind"] == "caller":
        st = page["stats"]
        lines.append("Caller: %s" % page["handle"])
        lines.append("")
        lines.append("Logged calls: %s tokens. Crashed: %s (%.0f%%). Risk score: %s." % (
            st["total_calls"], st["rug_count"], st["crash_rate_pct"], _risk(st.get("risk_score"))))
        lines.append("")
        lines.append("## Notable receipts")
        lines.append("")
        for r in page["receipts"]:
            lines.append("- %s %s — 24h %s, 7d %s%s" % (
                F.tick(r.get("ticker")), r.get("ca") or "", _pct(r.get("r24")), _pct(r.get("r7")),
                " — crashed" if r.get("crashed") else ""))
    else:
        lines.append("Token: %s. Short contract address: %s." % (F.tick(page.get("ticker")), page.get("ca")))
        lines.append("")
        lines.append("## Callers")
        lines.append("")
        for c in page["callers"]:
            lines.append("- %s — 24h %s, 7d %s" % (c.get("handle"), _pct(c.get("r24")), _pct(c.get("r7"))))
    lines += ["", _faq_md(page["faqs"]),
              "More: [costcocat.com](%s) · [Costco Cat Telegram bot](%s)" % (SITE, BOT),
              "",
              "Telegram commands: `%s` and `%s`." % (
                  page["links"].get("ledger_command") or "/ledger",
                  page["links"].get("receipts_command") or "/receipts"),
              "",
              page["nfa"], ""]
    return scrub("\n".join(lines))


def export_seo(conn, out_dir, caller_limit=25, token_limit=40):
    os.makedirs(os.path.join(out_dir, "callers"), exist_ok=True)
    os.makedirs(os.path.join(out_dir, "tokens"), exist_ok=True)
    callers = [caller_page(conn, r) for r in Q.seo_callers(conn, caller_limit)]
    tokens = [token_page(conn, r) for r in Q.seo_redflag_tokens(conn, token_limit)]
    written = []

    def write(path, text):
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(text)
        os.replace(tmp, path)
        written.append(path)

    for page in callers:
        base = os.path.join(out_dir, "callers", page["slug"])
        write(base + ".json", json.dumps(page, ensure_ascii=False, indent=2))
        write(base + ".html", render_html(page))
        write(base + ".md", render_md(page))
    for page in tokens:
        base = os.path.join(out_dir, "tokens", page["slug"])
        write(base + ".json", json.dumps(page, ensure_ascii=False, indent=2))
        write(base + ".html", render_html(page))
        write(base + ".md", render_md(page))

    index = {
        "generated_at": D.iso(D.utcnow().timestamp()),
        "site": SITE,
        "telegram_bot": BOT,
        "callers": [{"handle": p["handle"], "slug": p["slug"], "title": p["title"],
                     "meta_description": p["meta_description"], "risk_score": p["stats"]["risk_score"]} for p in callers],
        "tokens": [{"ticker": p["ticker"], "ca": p["ca"], "slug": p["slug"], "title": p["title"],
                    "meta_description": p["meta_description"]} for p in tokens],
        "nfa": F.NFA,
    }
    write(os.path.join(out_dir, "index.json"), json.dumps(index, ensure_ascii=False, indent=2))
    items = ["<!DOCTYPE html>", "<html lang=\"en\"><head><meta charset=\"utf-8\">",
             "<title>Costco Cat caller and token receipts</title>",
             "<meta name=\"description\" content=\"Saved caller receipts and Red Flags token receipts from the Costco Cat ledger. Not financial advice.\">",
             "</head><body>", "<h1>Costco Cat receipts</h1>",
             "<p><a href=\"%s\">costcocat.com</a> · <a href=\"%s\">Telegram bot</a>. Commands: <code>/ledger</code>, <code>/receipts</code>, <code>/leaderboard</code>.</p>" % (SITE, BOT),
             "<h2>Callers</h2><ul>"]
    for p in callers:
        items.append("<li><a href=\"callers/%s.html\">%s</a></li>" % (html.escape(p["slug"]), html.escape(p["handle"])))
    items.append("</ul><h2>Red Flags tokens</h2><ul>")
    for p in tokens:
        items.append("<li><a href=\"tokens/%s.html\">%s %s</a></li>" % (
            html.escape(p["slug"]), html.escape(F.tick(p["ticker"])), html.escape(p["ca"])))
    items += ["</ul>", "<p>%s</p>" % html.escape(F.NFA), "</body></html>", ""]
    write(os.path.join(out_dir, "index.html"), scrub("\n".join(items)))
    md = ["# Costco Cat receipts", "",
          "[costcocat.com](%s) · [Telegram bot](%s)" % (SITE, BOT), "",
          "Telegram: `/ledger`, `/receipts`, `/leaderboard`.", "", "## Callers", ""]
    for p in callers:
        md.append("- [%s](callers/%s.md)" % (p["handle"], p["slug"]))
    md += ["", "## Red Flags tokens", ""]
    for p in tokens:
        md.append("- [%s %s](tokens/%s.md)" % (F.tick(p["ticker"]), p["ca"], p["slug"]))
    md += ["", F.NFA, ""]
    write(os.path.join(out_dir, "index.md"), scrub("\n".join(md)))
    return {"out_dir": out_dir, "callers": len(callers), "tokens": len(tokens), "files": len(written)}
