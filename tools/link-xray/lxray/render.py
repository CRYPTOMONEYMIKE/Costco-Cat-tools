"""Telegram rendering for Link X-Ray. Every inspected URL is defanged. No @ mentions."""
import re

from .analyze import DEMO_PRESETS, analyze_url
from .defang import defang_url
from .secret_guard import detect_secret

ICON = "\U0001F517"
NFA = "NFA. Read-only check. A clean score is not a promise that a site is safe. Not financial advice."

GRADE_ICON = {"A": "\U0001F7E2", "B": "\U0001F7E2", "C": "\U0001F7E1", "D": "\U0001F7E0", "F": "\U0001F534"}

TELEGRAM_DEMOS = {
    "clean": DEMO_PRESETS[0]["url"],
    "typosquat": DEMO_PRESETS[1]["url"],
    "homoglyph": DEMO_PRESETS[1]["url"],
    "fake-airdrop": DEMO_PRESETS[2]["url"],
    "fakeairdrop": DEMO_PRESETS[2]["url"],
    "subdomain": DEMO_PRESETS[2]["url"],
    "shortener": "https://bit.ly/not-a-real-drop",
}

_SCHEME_URL = re.compile(r"(?i)\b(?:https?|hxxps?|ftp|file)://[^\s)]+")
_HOSTISH = re.compile(
    r"(?<![\w@])(?:[\w-]+\.)+[\w-]{2,}(?![\w-])",
    re.UNICODE,
)


def blocked():
    return "\n".join([
        ICON + " STOP. That looks like a seed phrase or private key.",
        "",
        "Link X-Ray did not check it, did not save it, and did not send it anywhere.",
        "Never paste a seed phrase or private key into a chat, website, or checker.",
        "If this was a real seed, move funds to a new wallet from a trusted device.",
        "",
        NFA,
    ])


def usage():
    return "\n".join([
        ICON + " Link X-Ray: check a link before you open it or connect a wallet",
        "",
        "Paste a suspicious link and Link X-Ray looks for lookalike domains, fake airdrop bait, shorteners, IP addresses, and @ tricks. It gives a score from 0 to 100 and a grade from A to F.",
        "",
        "How to use:",
        "\u2022 /linkxray <link>",
        "\u2022 Defanged links work too, like hxxps://example[.]com",
        "\u2022 Try a demo: /linkxray demo clean | typosquat | fake-airdrop | shortener",
        "",
        "Alias: /checklink. Read-only: it never opens the page in your browser, never runs JavaScript, and never asks for keys.",
        "Links in the answer are defanged (hxxps://example[.]com) so nobody taps a bad link by accident.",
        "Never paste a seed phrase or private key.",
        "",
        NFA,
    ])


def demo_list():
    lines = [ICON + " Link X-Ray demos (made-up examples)", ""]
    lines.append("\u2022 /linkxray demo clean \u2014 official Jupiter site")
    lines.append("\u2022 /linkxray demo typosquat \u2014 lookalike letters on a fake airdrop")
    lines.append("\u2022 /linkxray demo fake-airdrop \u2014 subdomain drainer trap")
    lines.append("\u2022 /linkxray demo shortener \u2014 shortened link that hides the destination")
    lines += ["", NFA]
    return "\n".join(lines)


def _chat_safe(text):
    """Defanged URL, with @ shown as [@] so Telegram does not treat the decoy as a mention."""
    return (text or "").replace("@", "[@]")


def _safe_piece(text):
    """Defang URLs and bare domains inside a detail string, including Unicode lookalike domains."""
    if not text:
        return ""

    def repl_scheme(m):
        return defang_url(m.group(0))

    def repl_host(m):
        return m.group(0).replace(".", "[.]")

    out = _SCHEME_URL.sub(repl_scheme, str(text))
    return _HOSTISH.sub(repl_host, out)


def render_report(report, demo=False):
    grade = report.get("grade") or "F"
    lines = [
        ICON + " Link X-Ray" + (" (demo)" if demo else ""),
        "Link: " + _chat_safe(report.get("defanged") or defang_url(report.get("input") or "")),
        "",
        "%s Grade %s \u00b7 %s/100" % (GRADE_ICON.get(grade, ""), grade, report.get("score")),
        report.get("verdict") or "",
        report.get("kidSummary") or "",
    ]
    reds = report.get("redFlags") or []
    greens = report.get("greenSignals") or []
    if reds:
        lines += ["", "Red flags:"]
        for f in reds:
            lines.append("\u2022 %s \u2014 %s" % (f.get("title") or "", _safe_piece(f.get("detail") or "")))
    if greens:
        lines += ["", "Good signs:"]
        for f in greens:
            lines.append("\u2022 %s \u2014 %s" % (f.get("title") or "", _safe_piece(f.get("detail") or "")))
    advice = report.get("advice") or []
    if advice:
        lines += ["", "What to do:"]
        for a in advice:
            lines.append("\u2022 " + _safe_piece(a))
    backend = report.get("backend") or {}
    redirs = (backend.get("redirects") or {}) if isinstance(backend, dict) else {}
    final = redirs.get("finalUrl")
    if final and report.get("parsed") and final != report["parsed"].get("href"):
        lines += ["", "Final destination after redirects: " + _chat_safe(defang_url(final))]
    lines += ["", "Read-only. The page was not opened in a browser and no JavaScript was run.", NFA]
    return "\n".join(lines)


def _demo_name(rest):
    parts = rest.strip().split()
    if not parts or parts[0].lower() != "demo":
        return None
    if len(parts) == 1:
        return ""
    return parts[1].lower().strip("|").strip()


def run(rest, live=True, backend_runner=None):
    """Return (text, secret_refused)."""
    rest = (rest or "").strip()
    if not rest:
        return usage(), False
    if detect_secret(rest):
        return blocked(), True
    demo = _demo_name(rest)
    if demo is not None:
        if demo == "":
            return demo_list(), False
        url = TELEGRAM_DEMOS.get(demo)
        if not url:
            return demo_list(), False
        report = analyze_url(url)
        return render_report(report, demo=True), False
    if len(rest) > 2048:
        return "\n".join([ICON + " That input is too long to inspect.", "", usage()]), False

    backend = None
    if live:
        from .parse_url import parse_link
        parsed = parse_link(rest)
        if parsed["ok"]:
            try:
                if backend_runner is not None:
                    backend = backend_runner(parsed["parsed"]["href"])
                else:
                    from .backend import run_backend_metadata
                    backend = run_backend_metadata(parsed["parsed"]["href"])
            except Exception:
                backend = {
                    "attempted": True,
                    "ok": False,
                    "skippedReason": "Live metadata check failed. Showing the local X-Ray only.",
                }
    report = analyze_url(rest, backend)
    return render_report(report), False
