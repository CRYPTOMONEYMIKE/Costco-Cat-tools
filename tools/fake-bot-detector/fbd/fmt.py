#!/usr/bin/env python3
"""Plain-English output for the Fake AI Trading-Bot Detector (CLI and Telegram).

Label-safe: no @ mentions, links defanged (example[.]com), contract-like addresses shortened, NFA footer.
Never repeats the user's pasted text back, so a pasted seed phrase or private key is never echoed.
"""
import re

NFA = "Educational check only. Not financial advice. Not affiliated with Costco."
SEV_LABEL = {"critical": "\U0001F6A8 Critical", "high": "\U0001F534 Serious", "medium": "\U0001F7E0 Warning", "low": "\U0001F7E1 Minor"}
GROUP_LABEL = {"profit": "profit promises", "theft": "wallet theft", "source": "website/repo", "social": "social tricks"}
KIND_LABEL = {"url": "website link", "github": "GitHub repo", "telegram": "Telegram link", "x": "X link",
              "handle": "handle", "text": "pasted text"}


def safe(text):
    t = str(text or "")
    t = t.replace("@", "")
    t = re.sub(r"(?i)https?://", "", t)
    t = re.sub(r"(?i)\b([a-z0-9-]+)\.(com|io|xyz|net|org|app|ai|me|gg|co|finance|site|online|top|live|fun)\b", r"\1[.]\2", t)
    t = re.sub(r"\b(0x[0-9a-fA-F]{6})[0-9a-fA-F]{28,}\b", lambda m: m.group(1) + "\u2026", t)
    t = re.sub(r"\b([1-9A-HJ-NP-Za-km-z]{4})[1-9A-HJ-NP-Za-km-z]{28,44}\b", lambda m: m.group(1) + "\u2026", t)
    return t


def target_label(result):
    t = result.get("target")
    if not t:
        return KIND_LABEL.get(result.get("kind"), "input")
    try:
        from urllib.parse import urlsplit
        host = urlsplit(t).hostname or ""
    except ValueError:
        host = ""
    return "%s (%s)" % (KIND_LABEL.get(result.get("kind"), "link"), safe(host))


def render(result, technical=True, max_flags=8):
    if not result.get("ok"):
        return usage()
    lines = ["\U0001F916 FAKE AI TRADING-BOT CHECK",
             "Checked: " + target_label(result),
             "",
             "%s Scam risk: %d/100 (%s)" % (result["icon"], result["score"], result["band"]),
             safe(result["verdict"])]
    flags = result.get("flags") or []
    if flags:
        lines += ["", "Red flags found:"]
        shown = 0
        for sev in ("critical", "high", "medium", "low"):
            group = [f for f in flags if f["severity"] == sev]
            if not group:
                continue
            lines.append(SEV_LABEL[sev] + ":")
            for f in group:
                if shown >= max_flags:
                    break
                lines.append("\u2022 %s" % f["title"])
                shown += 1
        if len(flags) > shown:
            lines.append("\u2022 \u2026and %d more" % (len(flags) - shown))
    else:
        lines += ["", "Red flags found: none in what could be checked."]
    lines += ["", "What to verify before touching it:"]
    for i, c in enumerate(result.get("checklist") or [], 1):
        lines.append("%d. %s" % (i, c))
    notes = result.get("notes") or []
    if technical and (flags or notes):
        lines += ["", "Technical details:"]
        for f in flags[:max_flags]:
            lines.append("- [%s | %s] %s" % (f["severity"], GROUP_LABEL.get(f["group"], f["group"]), f["detail"]))
        for n in notes:
            lines.append("- Note: " + safe(n))
    lines += ["", NFA]
    return "\n".join(lines)


def usage():
    return ("\U0001F916 FAKE AI TRADING-BOT DETECTOR\n\n"
            "Paste a trading-bot pitch, website link, GitHub link, handle, or bot code and get a 0-100 scam risk score.\n\n"
            "Example: /botcheck guaranteed 10% daily profit AI bot, deposit 0.5 SOL to activate\n"
            "Example: /botcheck https://example.com/ai-bot\n"
            "Alias: /scambot works the same way.\n\n"
            "Never paste your seed phrase or private key anywhere, including here.\n\n" + NFA)
