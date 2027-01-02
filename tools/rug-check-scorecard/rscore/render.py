"""Telegram rendering and command flow for Rug-Check Scorecard. Label-safe: no @ mentions, no clickable links."""
import re
import time

from . import demos, inputs
from .base58 import USDC_MINT
from .format import format_timestamp
from .lookup import lookup_token
from .summary import AFFILIATION, DISCLAIMER

ICON = "\U0001F4CB"
NFA = DISCLAIMER + ". " + AFFILIATION
STATUS_MARK = {"pass": "\u2705", "warn": "\u26A0\uFE0F", "fail": "\u274C", "unknown": "\u2753"}  # nosec B105 - status emoji map, not a password
GRADE_ICON = {"A": "\U0001F7E2", "B": "\U0001F7E2", "C": "\U0001F7E1", "D": "\U0001F7E0", "F": "\U0001F534"}
HONEST_LIMIT = ("Rug-Check Scorecard grades public RugCheck and DexScreener data only (mint/freeze authority, top "
                "holders and insiders, liquidity and LP lock, pair age and trading, risk flags). It can miss brand-new "
                "tricks, so a good grade is not a guarantee.")


def _safe(text, limit=60):
    s = str(text if text is not None else "")
    s = "".join(ch for ch in s if ch.isprintable() or ch == " ")
    s = s.replace("@", "[@]")
    s = re.sub(r"(?i)\bhttps?://", "hxxp://", s)
    s = re.sub(r"(?i)\b(www\.)?(dexscreener|solscan|solana|solanabeach|rugcheck|birdeye)\.(com|io|fm|xyz|so)",
               lambda m: (m.group(1) or "") + m.group(2) + "[.]" + m.group(3), s)
    return s[:limit]


def _msg(text):
    return ICON + " " + text + "\n\n" + NFA


def blocked():
    return "\n".join([
        ICON + " STOP. That looks like a seed phrase or private key.",
        "",
        "Rug-Check Scorecard did not check it, did not save it, and did not send it anywhere.",
        "Never paste a seed phrase or private key into a chat, website, or checker.",
        "If this was a real seed, move funds to a new wallet from a trusted device.",
        "",
        "Rug-Check Scorecard only needs a PUBLIC token mint address or a RugCheck / DexScreener / Solscan link.",
        "",
        NFA,
    ])


def usage():
    return "\n".join([
        ICON + " Rug-Check Scorecard: plain-English A\u2013F token safety grade",
        "",
        "Send a Solana token mint and it reads public RugCheck and DexScreener data and gives a 0\u2013100 score and an "
        "A\u2013F grade from 5 checks (20 points each): mint & freeze authority, top holders & insiders, liquidity & LP "
        "lock, token age & trading, and creator & risk flags.",
        "",
        "How to use:",
        "\u2022 /rugscore <mint>",
        "\u2022 A RugCheck, DexScreener, Solscan or Birdeye link works too",
        "\u2022 Try a demo: /rugscore demo usdc | mid | high",
        "",
        "Alias: /ruggrade. /scorecard stays the Caller Receipts alias of /ledger; /rugscan stays Portfolio Rug Scan.",
        "Read-only: public data only. No wallet connect, and it never asks for keys.",
        HONEST_LIMIT,
        "",
        NFA,
    ])


def demo_list():
    lines = [ICON + " Rug-Check Scorecard demos", ""]
    for p in demos.DEMO_PRESETS:
        kind = "live lookup" if p["live"] else "fictional, offline"
        lines.append("\u2022 /rugscore demo %s \u2014 %s (%s). %s" % (p["id"], p["label"], kind, p["hint"]))
    lines += ["", NFA]
    return "\n".join(lines)


def render_card(card):
    title = ICON + " Rug-Check Scorecard"
    if card.get("source") == "demo":
        title += " \u00b7 " + _safe(card.get("demoLabel") or "FICTIONAL DEMO", 80)
    elif card.get("source") == "partial":
        title += " \u00b7 Partial public scan"
    lines = [title, "%s ($%s)" % (_safe(card.get("name")), _safe(card.get("symbol"), 20)), "CA: %s" % card["mint"]]
    lines += ["", "%s Grade %s \u00b7 %s/100" % (GRADE_ICON.get(card["grade"], ""), card["grade"], card["score"]), ""]
    lines.append("Checks:")
    for c in card["checks"]:
        lines.append("%s %s %s/%s \u2014 %s" % (STATUS_MARK.get(c["status"], ""), c["title"], c["score"], c["max"],
                                              _safe(c["plain"], 400)))
        for t in c.get("technical") or []:
            lines.append("    \u00b7 " + _safe(t, 160))
    lines += ["", _safe(card.get("takeaway"), 400)]
    for n in card.get("notes") or []:
        lines.append("\u2139\uFE0F " + _safe(n, 220))
    lines += ["", "Scanned: %s" % format_timestamp(card.get("fetchedAt")), HONEST_LIMIT, "", NFA]
    return "\n".join(lines)


def _friendly_error(err):
    if "did not return data" in err:
        return ("Public scanners did not return data for this mint. Try again in a moment, or try "
                "/rugscore demo high.")
    return err


def run(rest, fetch_impl=None, now=None):
    """Return (text, secret_bool)."""
    now = now if now is not None else time.time() * 1000.0
    p = inputs.parse_input(rest)
    kind = p["kind"]
    if kind == "secret":
        return blocked(), True
    if kind == "empty":
        return usage(), False
    if kind in ("demo_list", "demo_unknown"):
        return demo_list(), False
    if kind == "demo":
        if p["demo"] == "usdc":
            mint = USDC_MINT
        else:
            return render_card(demos.demo_scorecard(p["demo"], now)), False
    elif kind == "invalid":
        return _msg(p.get("error") or "That does not look like a Solana mint."), False
    else:
        mint = p["mint"]
    if inputs.is_secret(mint):
        return blocked(), True
    try:
        result = lookup_token(mint, fetch_impl=fetch_impl, now=now)
    except Exception:  # noqa: BLE001
        return _msg("Couldn't read the public scanners right now. Please try again shortly."), False
    if not result["ok"]:
        return _msg(_friendly_error(result["error"])), False
    return render_card(result["card"]), False
