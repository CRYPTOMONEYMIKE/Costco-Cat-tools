"""Ready-to-approve Telegram and X drafts for the weekly safety recap.

Voice: Mike's natural voice, 3+ emojis, plain 13-year-old summary on top, technical breakdown below, NFA.
Standing copy rules: no banned words (the bot's list includes the bot banned-word list, so drafts say
"high-risk traps" instead), and X drafts write handles without @.
"""
from .redact import count_emojis, find_banned_words, redact_secrets, scrub_label, x_weighted_length

NFA = "Not financial advice (NFA), always DYOR. 🐈"
APPROVE = "(Draft for Mike's 👍. Nothing posts until you approve.)"
X_LIMIT = 280

CMD_LABELS = {
    "scan": "/scan", "tx": "/tx", "wrapped": "/wrapped", "evm": "/evm", "pegs": "/pegs", "funding": "/funding",
    "fees": "/fees", "check": "/check",
}


def _n(v):
    return format(int(v or 0), ",")


def _plural(n, word, plural=None):
    return "%s %s" % (_n(n), word if int(n or 0) == 1 else (plural or word + "s"))


def _checks_phrase(m):
    return _plural(m["total_checks"], "safety check")


def format_telegram_draft(m):
    lines = ["🛡️ Costco Cat Weekly Safety Recap 🐾", "📅 " + m["window_label"], APPROVE, ""]
    if m["quiet"]:
        lines += [
            "😴 It was a quiet week. No safety checks were logged in this window. 🌙",
            "🔢 So the count is zero across the board. I'm not guessing or filling in numbers. ✅",
            "💬 Whenever someone runs /scan, /tx or another safety tool, it'll show up in next week's recap. 🐈",
        ]
    else:
        lines += [
            "Here's what the Costco Cat safety bot did this week, in plain words. 👇",
            "",
            "🔎 Safety checks run: %s" % _n(m["total_checks"]),
            "🚨 High-risk traps caught: %s" % _n(m["high_risk_caught"]),
            "🟡 Caution warnings: %s" % _n(m["yellow_cautions"]),
            "🟢 Lower-risk results: %s" % _n(m["green_lower_risk"]),
            "",
        ]
        if m["high_risk_caught"]:
            lines.append("👀 Those red flags are the bot waving a hand and saying \"look closer before you buy.\" ✋")
        else:
            lines.append("👍 No high-risk traps were caught this week. Still check every coin yourself before buying. 🔍")
        lines.append("💡 A green result doesn't mean a coin is safe. It just means fewer warning signs showed up. 🧠")

    lines += ["", "── Technical Stats Breakdown ──"]
    lines.append("• Total safety checks: %s (counted from %s)" % (_n(m["total_checks"]), m["count_source"]))
    lines.append("• High-risk caught: %s = 🔴 red verdicts %s + Red Flags queued %s" % (
        _n(m["high_risk_caught"]), _n(m["red_verdicts"]), _n(m["red_flags_queued"])))
    lines.append("• Verdicts read from bot replies: 🔴 %s · 🟡 %s · 🟢 %s · ⚪ no verdict in log %s" % (
        _n(m["red_verdicts"]), _n(m["yellow_cautions"]), _n(m["green_lower_risk"]), _n(m["verdicts_unknown"])))
    by = m["by_command"]
    if by:
        lines.append("• By command/tool: " + " · ".join("/%s %s" % (c, _n(n)) for c, n in by.items()))
    else:
        lines.append("• By command/tool: none logged")
    heads = ["/%s %s" % (c, _n(m["headline_commands"].get(c, 0))) for c in
             ("scan", "tx", "wrapped", "evm", "pegs", "funding", "fees")]
    lines.append("• Headline tools: " + " · ".join(heads) + " · Red Flags %s" % _n(m["red_flags_queued"]))
    if m["top_categories"]:
        lines.append("• Top risk categories: " + " · ".join("%s (%s)" % (scrub_label(c), _n(n))
                                                             for c, n in m["top_categories"]))
    else:
        lines.append("• Top risk categories: none logged")
    lines.append("• Unique tokens/wallets checked: %s (counted only, never listed)" % _n(m["unique_targets"]))
    if m["files_missing"]:
        lines.append("• Log files not found: " + ", ".join(m["files_missing"]))
    lines.append("• Log files read: %s · lines read %s · malformed lines skipped %s · lines without a time %s" % (
        ", ".join(m["files_read"]) or "none", _n(m["lines_total"]), _n(m["lines_skipped"]), _n(m["lines_no_time"])))
    if m["dry_run_skipped"]:
        lines.append("• Dry-run test entries left out: %s" % _n(m["dry_run_skipped"]))
    if m.get("test_red_flags_skipped"):
        lines.append("• Test Red Flags entries left out: %s" % _n(m["test_red_flags_skipped"]))
    lines.append("• Generated: " + m["generated_at"])
    lines += ["", NFA]
    return redact_secrets("\n".join(lines))


def format_x_draft(m):
    """Return {"main": str, "reply": str, "main_length": int, "ok": bool}."""
    if m["quiet"]:
        main = ("😴 Quiet week for the Costco Cat safety bot (%s). 🌙\n\n"
                "No safety checks were logged, so every count is zero. No made-up numbers. ✅\n\n"
                "🛡️ NFA, always DYOR. 🐈" % m["window_label"].replace(" (PT)", " PT"))
    else:
        main = ("🐾 Costco Cat weekly safety recap (%s) 🛡️\n\n"
                "🔎 %s safety checks run\n"
                "🚨 %s high-risk traps caught\n"
                "🟡 %s caution warnings\n\n"
                "👀 Check before you buy. NFA. 🐈" % (
                    m["window_label"].replace(" (PT)", " PT"), _n(m["total_checks"]),
                    _n(m["high_risk_caught"]), _n(m["yellow_cautions"])))
        if x_weighted_length(main) > X_LIMIT:
            main = ("🐾 Weekly safety recap 🛡️\n🔎 %s checks\n🚨 %s high-risk caught\n🟡 %s cautions\n"
                    "👀 NFA, DYOR. 🐈" % (_n(m["total_checks"]), _n(m["high_risk_caught"]), _n(m["yellow_cautions"])))
    reply = ["🧵 Technical breakdown (weekly safety recap)", "📅 " + m["window_label"],
             "• 🔴 Red verdicts: %s · Red Flags queued: %s" % (_n(m["red_verdicts"]), _n(m["red_flags_queued"])),
             "• 🟢 Lower-risk results: %s · ⚪ no verdict logged: %s" % (_n(m["green_lower_risk"]), _n(m["verdicts_unknown"]))]
    if m["by_command"]:
        reply.append("• Tools: " + " · ".join("/%s %s" % (c, _n(n)) for c, n in list(m["by_command"].items())[:8]))
    if m["top_categories"]:
        reply.append("• Top risks: " + " · ".join("%s (%s)" % (scrub_label(c), _n(n)) for c, n in m["top_categories"][:3]))
    reply.append("• Unique tokens/wallets checked: %s" % _n(m["unique_targets"]))
    reply.append("🛡️ " + NFA)
    reply = "\n".join(reply)
    main = redact_secrets(main).replace("@", "")
    reply = redact_secrets(reply).replace("@", "")
    return {"main": main, "reply": reply, "main_length": x_weighted_length(main),
            "ok": x_weighted_length(main) <= X_LIMIT and count_emojis(main) >= 3
            and not find_banned_words(main) and not find_banned_words(reply)}


def check_drafts(tg, x):
    problems = []
    for name, text in (("telegram", tg), ("x_main", x["main"]), ("x_reply", x["reply"])):
        bad = find_banned_words(text)
        if bad:
            problems.append("%s has banned words: %s" % (name, bad))
        if count_emojis(text) < 3:
            problems.append("%s has fewer than 3 emojis" % name)
        if redact_secrets(text) != text:
            problems.append("%s looks like it contains a secret" % name)
    if x["main_length"] > X_LIMIT:
        problems.append("x_main is %d chars (limit %d)" % (x["main_length"], X_LIMIT))
    if "@" in x["main"] or "@" in x["reply"]:
        problems.append("x draft contains @")
    return problems
