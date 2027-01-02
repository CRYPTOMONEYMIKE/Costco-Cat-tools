"""Plain-English Telegram rendering for Portfolio Rug-Exposure Scan.

Uses the web app's plain-text summary (summaryText.ts) and adds a per-coin list. Label-safe: no @ mentions and no
links. Token symbols / names come from public APIs and are cleaned before display."""
import re
import unicodedata

from .jsnum import format_usd_portfolio
from .presets import DEMO_PRESETS
from .summary import build_plain_text_summary

ICON = "\U0001F6E1\uFE0F"
NFA = "NFA \u00b7 Research aid only. Not affiliated with Costco Wholesale."
BUCKET_ICON = {"safe": "\U0001F7E2", "caution": "\U0001F7E1", "high": "\U0001F534"}
GRADE_ICON = {"A": "\U0001F7E2", "B": "\U0001F7E2", "C": "\U0001F7E1", "D": "\U0001F7E0", "F": "\U0001F534"}
MAX_TOKENS_SHOWN = 15

WEB_LIVE_NOTE_PREFIX = "Live scans send the public wallet address to this app's read-only proxy"
TG_LIVE_NOTE = ("This scan sent the public wallet address to Solana RPC, and the token mints to DexScreener and "
                "RugCheck. Read-only: nothing is signed and no wallet is connected.")


def clean_label(value, limit=18):
    s = unicodedata.normalize("NFKC", str(value if value is not None else ""))
    s = re.sub(r"https?://\S+|www\.\S+", "", s, flags=re.I)
    s = s.replace("@", "").replace("/", " ")
    s = "".join(ch for ch in s if ch.isprintable())
    s = re.sub(r"\s+", " ", s).strip()
    if len(s) > limit:
        s = s[:limit - 1] + "\u2026"
    return s or "?"


def short_wallet(w):
    w = str(w or "")
    return "%s\u2026%s" % (w[:4], w[-4:]) if len(w) >= 12 else w


def lives_bar(lives):
    lives = max(0, min(9, int(lives)))
    return "\u2764\uFE0F" * lives + "\U0001F5A4" * (9 - lives)


def usage():
    lines = [
        ICON + " Portfolio Rug-Exposure Scan: how much of a wallet sits in rugged, dead or risky coins",
        "",
        "Send a PUBLIC Solana wallet address and the bot checks every coin it holds (up to 28, dust and spam "
        "skipped) for rug signs: rugged or dead coins, thin or unlocked liquidity, mint / freeze authority, "
        "Token-2022 traps (transfer fee, permanent delegate, transfer hook) and insider concentration. You get a "
        "Wallet Health Grade (A to F), Lives Left (out of 9) and what to check first.",
        "",
        "How to use:",
        "\u2022 /portscan <public wallet address>",
        "\u2022 A Solscan account link works too (alias /rugscan)",
        "\u2022 /portscan demo \u2014 see the 3 demo portfolios",
        "",
        "Never paste a seed phrase or private key. A public address is enough.",
        NFA,
    ]
    return "\n".join(lines)


def demo_list():
    lines = [ICON + " Portfolio Rug-Exposure Scan demos (simulated portfolios, no wallet needed):", ""]
    alias = {"degen-trench-survivor": "degen", "clean-blue-chip": "clean", "high-risk-red-flag": "risky"}
    for p in DEMO_PRESETS:
        lines.append("\u2022 /portscan demo %s \u2014 %s: %s" % (alias[p["id"]], p["name"], p["blurb"]))
    lines += ["", NFA]
    return "\n".join(lines)


def blocked():
    return ("\U0001F6D1 STOP. That looks like a seed phrase or private key. It was not saved or sent anywhere. "
            "This tool only needs a PUBLIC wallet address. Never paste a seed phrase, keypair file, or private key "
            "into any website, chat, or app. If you pasted a real secret in a chat, move your funds to a new wallet.")


def invalid():
    return (ICON + " That is not a public Solana wallet address. Send /portscan followed by a public wallet address "
            "or a Solscan account link, or try /portscan demo. " + NFA)


def error(msg):
    return ICON + " " + msg + " " + NFA


def _token_line(t):
    flags = [f["label"] for f in t.get("flags", []) if f.get("severity") != "info"]
    info = [f["label"] for f in t.get("flags", []) if f.get("severity") == "info"]
    label = clean_label(t.get("symbol"))
    val = format_usd_portfolio(t.get("valueUsd")) if t.get("valueUsd") is not None else "unpriced"
    tail = ", ".join(flags) if flags else (t.get("reasons") or [""])[0]
    if info:
        tail += " (" + ", ".join(info) + ")"
    return "%s %s \u00b7 %s \u00b7 %s" % (BUCKET_ICON.get(t.get("bucket"), "\u26AA"), label, val, tail)


def render_result(result, demo=False):
    text = build_plain_text_summary(result)
    lines = text.split("\n")
    # Header line -> Telegram title; wallet shown shortened.
    lines[0] = ICON + " " + lines[0]
    if result["source"] == "live":
        lines[1] = "Wallet: " + short_wallet(result["wallet"])
    grade_idx = 2
    lines[grade_idx] = "%s %s" % (GRADE_ICON.get(result["grade"], ""), lines[grade_idx])
    lines[3] = lines[3] + "  " + lives_bar(result["livesLeft"])
    notes = []
    for n in result.get("notes", []):
        notes.append(TG_LIVE_NOTE if n.startswith(WEB_LIVE_NOTE_PREFIX) else n)
    tokens = result.get("tokens", [])
    extra = []
    if tokens:
        extra += ["", "Coins checked:"]
        order = {"high": 0, "caution": 1, "safe": 2}
        shown = sorted(tokens, key=lambda t: order.get(t.get("bucket"), 3))[:MAX_TOKENS_SHOWN]
        extra += [_token_line(t) for t in shown]
        if len(tokens) > len(shown):
            extra.append("\u2026 and %d more." % (len(tokens) - len(shown)))
    if result["stats"].get("skippedOverflow"):
        notes.append("%d more coins past the 28-coin scan limit were not checked." % result["stats"]["skippedOverflow"])
    if notes:
        extra += [""] + ["\u2139\uFE0F " + n for n in notes]
    # Insert extras before the timestamp (third line from the end).
    out = lines[:-2] + extra + [""] + lines[-2:]
    return "\n".join(out)
