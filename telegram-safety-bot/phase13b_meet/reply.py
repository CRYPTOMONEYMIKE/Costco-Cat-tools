"""Telegram reply builder for Phase 13B /meet."""
from .analyze import MAX_REPLY_CHARS, analyze_meet
from .safety import STOP_TEXT, clean_text, defang_all_in_text, defang_url

NFA = "Not financial advice. Costco Cat is not affiliated with Costco, Zoom, Microsoft, Google or any meeting service."
USAGE = (
    "🎥 /meet — Meeting & Invite Link Check\n\n"
    "Paste a meeting link, or the whole invite message, after /meet.\n\n"
    "Examples:\n"
    "/meet https://zoom.us/j/1234567890\n"
    "/meet Hi! Join our podcast interview: zoom-meeting-update.com/download\n\n"
    "It checks for fake Zoom / Teams / Google Meet / Calendly / Webex pages, fake 'update' downloads, "
    "ClickFix 'paste into Run/Terminal' tricks, shortened links and brand-new websites. "
    "It never opens or downloads the link.\n\n" + NFA
)

SAFETY_TIPS = [
    "Real meeting apps never ask you to download an 'update' from a link in a message.",
    "Never press Windows + R, or paste anything into Terminal or PowerShell, because a website or caller told you to.",
    "Never type your seed phrase or private key to join a call.",
]


def _shown(f):
    u = f["input"]
    if f["kind"] == "official" and f["level"] == "ok":
        return clean_text(u, 160)
    return defang_url(u)


def _headline(res):
    links = res["links"]
    level = res["level"]
    look = [f for f in links if f["kind"] == "lookalike"]
    lure_keys = {l["key"] for l in res["lures"]}
    if level == "danger":
        if look:
            b = look[0]["brand"]
            real = {"Zoom": "zoom.us", "Microsoft Teams": "teams.microsoft.com or teams.live.com",
                    "Google Meet": "meet.google.com", "Calendly": "calendly.com", "Webex": "webex.com",
                    "Riverside": "riverside.fm", "Loom": "loom.com",
                    "Discord": "discord.com or discord.gg", "Telegram": "t.me or telegram.org",
                    "DocSend": "docsend.com", "LinkedIn": "linkedin.com"}.get(b, "its official website")
            return "🛑 STOP! This is NOT a real %s link. Real %s links are on %s. Don't open it and don't download anything." % (b, b, real)
        if lure_keys & {"clickfix_run", "clickfix_paste", "clickfix_shell"}:
            return "🛑 STOP! This message tries to make you paste and run a command on your computer. That can install wallet-stealing malware. Don't do it."
        if any(f["kind"] == "ip" for f in links):
            return "🛑 STOP! This link goes to a number address, not a real meeting website. Don't open it."
        if any(f.get("userinfo_trick") for f in links):
            return "🛑 STOP! This link is disguised with an '@' trick. Don't open it."
        if lure_keys & {"update_lure", "download_lure"}:
            return "🛑 STOP! This looks like a fake meeting 'update' or download trick. Don't download or install anything."
        if "seed_request" in lure_keys or "remote_access" in lure_keys:
            return "🛑 STOP! This message asks for wallet secrets or remote access to your computer. Don't do it."
        return "🛑 STOP! This link looks dangerous. Don't open it and don't download anything."
    if level == "caution":
        return "🟡 Needs a look. I found warning signs, so check carefully before you open anything."
    if level == "info":
        if links:
            return "🟡 I couldn't tell what this is."
        return "🟡 I didn't find a link in that message. Paste the meeting link itself so I can check it."
    # ok
    offs = [f for f in links if f["kind"] == "official"]
    if offs and len(offs) == len(links):
        names = sorted({f["brand"] for f in offs})
        return "🟢 This is on the official %s website. Still, only join meetings you were expecting." % " / ".join(names)
    return "🟢 No fake-meeting tricks found. That doesn't prove it is safe, so only open links from people you trust."


def _coverage_lines(res):
    cov = res["coverage"]
    out = []
    if res["coverage"].get("too_long"):
        out.append("⚠️ Your message was too long (%s characters, limit 4,000), so I could not verify it completely. "
                   "I will not give a green result for it. Send just the link or a shorter part of the invite." % format(res["input_chars"], ","))
    if cov.get("processing_capped"):
        out.append("⚠️ Only the first 200,000 characters were scanned.")
    if cov.get("links_skipped"):
        out.append("⚠️ Found %d links; only the first %d were checked." % (cov["links_found"], cov["links_found"] - cov["links_skipped"]))
    if cov.get("rdap") in ("partial", "unavailable"):
        out.append("ℹ️ Website-age check (RDAP) was %s, so domain age could not be fully checked." % (
            "only partly available" if cov["rdap"] == "partial" else "not available"))
    return out


def _details(res, max_links):
    lines = ["", "🔍 Technical Details"]
    links = res["links"]
    for i, f in enumerate(links[:max_links], 1):
        kind_label = {
            "official": "official %s" % (f.get("brand") or ""),
            "official_parent": "official company site, not a meeting link",
            "lookalike": "lookalike of %s" % (f.get("brand") or "a meeting service"),
            "shortener": "shortened link",
            "redirect": "redirect link",
            "ip": "number (IP) address",
            "weak_brand_word": "uses a meeting brand word",
            "benign": "known unrelated site",
            "other": "not a known meeting service",
            "bad": "unreadable",
            "dangerous_scheme": "code link",
        }.get(f["kind"], f["kind"])
        icon = {"danger": "🛑", "caution": "🟡"}.get(f["level"], "✅" if f["kind"] == "official" else "•")
        lines.append("%d. %s %s — %s" % (i, icon, _shown(f), kind_label))
        if f.get("unicode_host") and f.get("unicode_host") != f.get("host"):
            lines.append("   • Shown as: %s" % defang_url(f["unicode_host"]))
        for x in f["flags"]:
            lines.append("   • 🛑 " + clean_text(x, 300))
        for x in f["warn"]:
            lines.append("   • 🟡 " + clean_text(x, 300))
        for x in f["notes"][:3]:
            lines.append("   • ℹ️ " + clean_text(x, 300))
        a = f.get("rdap")
        if a and a.get("status") == "ok" and a["age_days"] >= 30:
            lines.append("   • ℹ️ Domain registered %s (%d days ago)." % (a["created"], a["age_days"]))
    if len(links) > max_links:
        lines.append("… %d more link(s) not shown here." % (len(links) - max_links))
    if res["lures"]:
        lines.append("")
        lines.append("Message wording:")
        for l in res["lures"]:
            icon = {"danger": "🛑", "caution": "🟡"}.get(l["level"], "ℹ️")
            lines.append("• %s The message %s (\"%s\")." % (icon, l["desc"], defang_all_in_text(l["match"])))
    return lines


def build_reply(res):
    if res["status"] == "secret":
        return STOP_TEXT
    if res["status"] == "empty":
        return USAGE
    head = _headline(res)
    if res["incomplete"] and head.startswith("🟢"):
        head = "🟡 Not fully checked. I won't give a green result for a message I could not check completely."
    cov = _coverage_lines(res)
    tips = []
    if res["level"] in ("danger", "caution"):
        tips = ["", "✅ What to do:"] + ["• " + t for t in SAFETY_TIPS]
    tail = cov + tips + ["", NFA]

    for max_links in (len(res["links"]), 12, 8, 5, 3, 1, 0):
        parts = [head] + ([""] + cov if cov else []) + _details(res, max_links) + tips + ["", NFA]
        text = "\n".join(parts)
        if len(text) <= MAX_REPLY_CHARS:
            return text
    # last resort: keep head, coverage and footer, hard-trim details
    core = "\n".join([head] + ([""] + cov if cov else []))
    foot = "\n".join(tips + ["", NFA])
    room = MAX_REPLY_CHARS - len(foot) - 40
    return core[:max(0, room)] + "\n… (details shortened)\n" + foot


def meet_reply(arg="", rdap=True, rdap_fetcher=None, now=None):
    """/meet <link or pasted invite text>"""
    try:
        res = analyze_meet(arg, rdap=rdap, rdap_fetcher=rdap_fetcher, now=now)
        text = build_reply(res)
    except Exception:
        text = "🟡 Sorry, I couldn't check that right now. Please try again with just the meeting link.\n\n" + NFA
    if len(text) > MAX_REPLY_CHARS:
        text = text[: MAX_REPLY_CHARS - 20] + "\n… (shortened)"
    return text
