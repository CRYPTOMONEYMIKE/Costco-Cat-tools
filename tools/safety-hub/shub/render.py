"""Telegram rendering and command flow for Safety Hub. Label-safe: no @ mentions, no clickable links."""
import re

from . import demos, inputs
from .detect import detect_input
from .quickcheck import OFFICIAL_CCAT_CA, run_quick_check

ICON = "\U0001F9ED"
NFA = "NFA \u00b7 Research aid only. Not affiliated with Costco Wholesale."
VERDICT_ICON = {"STOP": "\U0001F534", "CAUTION": "\U0001F7E1", "INFO": "\U0001F7E2"}
NEXT_STEP = {
    "rug-check": "Next step in this group: /rugscore <mint> for the full A\u2013F scorecard, or /walletradar <address> "
                 "if it is a wallet.",
    "copycat": "Next step in this group: /copycat <ticker or CA> to look for copycat clones.",
    "wallet": "Next step in this group: /walletradar <address> to review delegates and approvals (read-only).",
    "xray": "Next step in this group: /linkxray <link> for the full phishing-link check.",
}
HONEST_LIMIT = ("Safety Hub checks the shape of what you pasted and, for links, looks for fake-link tricks locally. "
                "It does not look anything up on the internet, so it cannot promise a token or site is safe.")


def _safe(text, limit=300):
    s = str(text if text is not None else "")
    s = "".join(ch for ch in s if ch.isprintable() or ch == " ")
    s = s.replace("@", "[@]")
    s = re.sub(r"(?i)\bhttps://", "hxxps://", s)
    s = re.sub(r"(?i)\bhttp://", "hxxp://", s)
    s = re.sub(r"(?i)\bftp://", "fxp://", s)
    s = re.sub(r"(?i)\b(www\.)?([a-z0-9-]+)\.(com|io|ag|org|app|net|xyz|bot|example|so|fm)\b",
               lambda m: (m.group(1) or "") + m.group(2) + "[.]" + m.group(3), s)
    return s[:limit]


def _msg(text):
    return ICON + " " + text + "\n\n" + NFA


def blocked():
    return "\n".join([
        ICON + " STOP. That looks like a seed phrase or private key.",
        "",
        "Safety Hub did not check it, did not save it, and did not send it anywhere.",
        "Never paste a seed phrase or private key into a chat, website, or checker.",
        "If this was a real seed, move funds to a new wallet from a trusted device.",
        "",
        "Safety Hub only needs a PUBLIC address, a $TICKER, or a link. A 64-hex transaction hash can trip this "
        "safely: paste the explorer transaction link instead.",
        "",
        NFA,
    ])


def usage():
    return "\n".join([
        ICON + " Safety Hub: paste anything, get sent to the right safety check",
        "",
        "Paste a Solana CA, a 0x wallet, a $TICKER, or a suspicious crypto link after the command. Safety Hub works "
        "out what it is and tells you which check to use. Links get a local fake-link check (punycode, lookalike "
        "letters, typosquats, @ tricks, shorteners, claim wording).",
        "",
        "How to use:",
        "\u2022 /safetyhub <Solana CA | 0x wallet | $TICKER | link>",
        "\u2022 Try a demo: /safetyhub demo phishing | solana | evm",
        "\u2022 /safetyhub tools \u2014 the 5 safety tools",
        "\u2022 /safetyhub checklist \u2014 30-second crypto safety checklist",
        "",
        "Alias: /safetycheck.",
        "Read-only and local-only: no wallet connect, nothing is fetched, and it never asks for keys.",
        HONEST_LIMIT,
        "",
        NFA,
    ])


def demo_list():
    lines = [ICON + " Safety Hub demos (fictional, offline)", ""]
    for d in demos.DEMOS:
        lines.append("\u2022 /safetyhub demo %s \u2014 %s" % (d["id"], d["label"].replace("Try ", "")))
    lines += ["", NFA]
    return "\n".join(lines)


def checklist():
    lines = [ICON + " 30-Second Crypto Safety Checklist", ""]
    for i, item in enumerate(demos.CHECKLIST):
        lines.append("%d. %s \u2014 %s" % (i + 1, item["title"], _safe(item["detail"], 300)))
    lines += ["", NFA]
    return "\n".join(lines)


TG_COMMAND = {"rug-check": "/rugscore", "copycat": "/copycat", "wallet": "/walletradar", "xray": "/linkxray",
              "academy": "/learn"}


def tools():
    lines = [ICON + " Safety Hub: 5-tool launchpad", ""]
    for t in demos.TOOLS:
        lines.append("\u2022 %s (%s) \u2014 %s. In this group: %s" % (
            t["name"], t["badge"], t["bestFor"], TG_COMMAND.get(t["id"], "")))
    lines += ["", "Official Costco Cat contract: " + OFFICIAL_CCAT_CA, "", NFA]
    return "\n".join(lines)


def render_result(result, demo_label=None):
    title = ICON + " Safety Hub"
    if demo_label:
        title += " \u00b7 FICTIONAL DEMO"
    lines = [title, ""]
    lines.append("%s %s \u00b7 Detected: %s" % (VERDICT_ICON.get(result["verdict"], ""), result["verdict"],
                                               result["detected"]["label"]))
    lines.append("Input: " + _safe(result["displayValue"], 400))
    lines.append("Routed to: " + result["routeLabel"])
    lines += ["", _safe(result["kidSummary"], 500), ""]
    for b in result["bullets"]:
        lines.append("\u2022 " + _safe(b, 400))
    if result.get("technical"):
        lines += ["", "Technical details:"]
        for t in result["technical"]:
            lines.append("    \u00b7 " + _safe(t, 200))
    nxt = NEXT_STEP.get(result.get("tool") or "")
    if nxt:
        lines += ["", nxt]
    lines += ["", "Checked: " + result["checkedAt"], HONEST_LIMIT, "", NFA]
    return "\n".join(lines)


def run(rest, now=None):
    """Return (text, secret_bool)."""
    p = inputs.parse_input(rest)
    kind = p["kind"]
    if kind == "secret":
        return blocked(), True
    if kind == "empty":
        return usage(), False
    if kind in ("demo_list", "demo_unknown"):
        return demo_list(), False
    if kind == "checklist":
        return checklist(), False
    if kind == "tools":
        return tools(), False
    if kind == "too_long":
        return _msg("That is too long. Send one address, one $TICKER, or one link."), False
    demo = kind == "demo"
    value = p["value"]
    if inputs.is_secret(value):
        return blocked(), True
    result = run_quick_check(value, demo, now=now)
    if result is None:
        if detect_input(value)["kind"] == "secret" or inputs.is_secret(value):
            return blocked(), True
        return usage(), False
    return render_result(result, demo_label=p.get("demo") if demo else None), False
