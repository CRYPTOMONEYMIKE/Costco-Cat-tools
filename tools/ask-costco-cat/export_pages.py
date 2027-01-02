#!/usr/bin/env python3
"""Write local, unpublished Ask Costco Cat page files for costcocat.com.

Does not publish. Links to the Receipts Ledger SEO bundles already exported under
/workspace/tools/receipts-ledger/exports/seo/.
"""
import html
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from askcc import engine as E  # noqa: E402
from rledger import fmt as RF  # noqa: E402

SEO = "/workspace/tools/receipts-ledger/exports/seo"
OUT = os.path.join(HERE, "exports", "seo")

EXAMPLES = [
    "is belemradio reliable?",
    "what happened to $PQC",
    "who called $PQC",
    "who are the riskiest callers?",
    "receipts of the day",
    "how many calls are logged?",
]


def main():
    os.makedirs(OUT, exist_ok=True)
    callers = sorted(f[:-5] for f in os.listdir(os.path.join(SEO, "callers")) if f.endswith(".html")) if os.path.isdir(os.path.join(SEO, "callers")) else []
    tokens = sorted(f[:-5] for f in os.listdir(os.path.join(SEO, "tokens")) if f.endswith(".html")) if os.path.isdir(os.path.join(SEO, "tokens")) else []
    samples = [(q, E.answer(q)) for q in EXAMPLES]

    md = ["# Ask Costco Cat", "",
          "Ask a plain question about a saved caller or token. Answers come only from the Costco Cat Receipts Ledger.",
          "", "In Telegram: `/ask <question>` (alias `/askccat`).", "",
          "This page is a local draft for costcocat.com. It is not published.", "",
          "## Example questions", ""]
    for q, a in samples:
        md.append("### /ask %s" % q)
        md.append("")
        md.append("```")
        md.append(a)
        md.append("```")
        md.append("")
    md += ["## Caller receipt pages", ""]
    md += ["- %s" % c for c in callers]
    md += ["", "## Token receipt pages", ""]
    md += ["- %s" % t for t in tokens]
    md += ["", RF.NFA, ""]
    with open(os.path.join(OUT, "ask.md"), "w", encoding="utf-8") as f:
        f.write(RF.safe("\n".join(md)) if False else "\n".join(md))

    parts = ["<!doctype html><html lang=\"en\"><head><meta charset=\"utf-8\">",
             "<title>Ask Costco Cat</title>",
             "<meta name=\"description\" content=\"Ask Costco Cat answers plain questions about saved caller and token receipts.\">",
             "<meta name=\"robots\" content=\"noindex\">",
             "</head><body>",
             "<h1>Ask Costco Cat</h1>",
             "<p>Ask a plain question about a saved caller or token. Answers come only from the Costco Cat Receipts Ledger.</p>",
             "<p>In Telegram: <code>/ask &lt;question&gt;</code> (alias <code>/askccat</code>).</p>",
             "<p><strong>Local draft for costcocat.com. Not published.</strong></p>",
             "<h2>Example questions</h2>"]
    for q, a in samples:
        parts.append("<h3>/ask %s</h3><pre>%s</pre>" % (html.escape(q), html.escape(a)))
    parts.append("<h2>Caller receipt pages</h2><ul>")
    parts += ["<li>%s</li>" % html.escape(c) for c in callers]
    parts.append("</ul><h2>Token receipt pages</h2><ul>")
    parts += ["<li>%s</li>" % html.escape(t) for t in tokens]
    parts.append("</ul><p>%s</p></body></html>" % html.escape(RF.NFA))
    with open(os.path.join(OUT, "ask.html"), "w", encoding="utf-8") as f:
        f.write("\n".join(parts))
    print("wrote", OUT, "callers", len(callers), "tokens", len(tokens))


if __name__ == "__main__":
    main()
