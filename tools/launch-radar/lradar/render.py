"""Telegram rendering and command flow for Launch Radar. Label-safe: no @ mentions, no clickable links."""
import re
import time

from . import dexscreener as DX
from . import inputs
from .base58 import decode_base58
from .demos import DEMO_PRESETS, demo_card
from .format import format_timestamp, format_usd, shorten_ca
from .scoring import top_metrics
from .summary import AFFILIATION, DISCLAIMER, build_share_summary

ICON = "\U0001F680"
NFA = DISCLAIMER + ". " + AFFILIATION
STATUS_MARK = {"pass": "\u2705", "warn": "\u26A0\uFE0F", "fail": "\u274C", "unknown": "\u2753"}  # nosec B105 - status emoji map, not a password
VERDICT_ICON = {"LOW RISK SIGNALS": "\U0001F7E2", "CAUTION": "\U0001F7E1", "HIGH RISK": "\U0001F534"}
HONEST_LIMIT = ("Launch Radar reads public DexScreener market data only (liquidity, pair age, FDV, volume, buys/sells, "
                "price swings, pool count). It does not check mint/freeze authority, holders, or LP locks, so pair it "
                "with /check or /scan.")


def _safe(text, limit=60):
    s = str(text if text is not None else "")
    s = "".join(ch for ch in s if ch.isprintable() or ch == " ")
    s = s.replace("@", "[@]")
    s = re.sub(r"(?i)\bhttps?://", "hxxp://", s)
    s = re.sub(r"(?i)\b(www\.)?(dexscreener|solscan|solana|solanabeach)\.(com|io|fm)",
               lambda m: (m.group(1) or "") + m.group(2) + "[.]" + m.group(3), s)
    return s[:limit]


def _msg(text):
    return ICON + " " + text + "\n\n" + NFA


def blocked():
    return "\n".join([
        ICON + " STOP. That looks like a seed phrase or private key.",
        "",
        "Launch Radar did not check it, did not save it, and did not send it anywhere.",
        "Never paste a seed phrase or private key into a chat, website, or checker.",
        "If this was a real seed, move funds to a new wallet from a trusted device.",
        "",
        "Launch Radar only needs a PUBLIC token contract address (mint) or a Solscan / DexScreener link.",
        "",
        NFA,
    ])


def usage():
    return "\n".join([
        ICON + " Launch Radar: first-5-minutes launch safety score",
        "",
        "Send a Solana token contract and it reads the top pool's public market data and gives a 0\u2013100 Safety Score from 7 checks: liquidity, pair age, FDV vs liquidity, volume vs liquidity, buy vs sell pressure, price swings, and copycat pools.",
        "",
        "How to use:",
        "\u2022 /launchradar <mint>",
        "\u2022 A Solscan or DexScreener link works too",
        "\u2022 Try a demo: /launchradar demo healthy | thin | high",
        "",
        "Alias: /firstradar. /launchcheck stays the Daily Launch Check list.",
        "Read-only: public DexScreener data only. No wallet connect, and it never asks for keys.",
        HONEST_LIMIT,
        "",
        NFA,
    ])


def demo_list():
    lines = [ICON + " Launch Radar demos (fictional, offline)", ""]
    cmds = {"healthy": "healthy", "thin": "thin", "high": "high"}
    for p in DEMO_PRESETS:
        lines.append("\u2022 /launchradar demo %s \u2014 %s. %s" % (cmds[p["id"]], p["label"], p["hint"]))
    lines += ["", NFA]
    return "\n".join(lines)


def _bar(score, mx):
    if not mx:
        return ""
    n = int(round(10.0 * max(0, score) / mx))
    n = max(0, min(10, n))
    return "\u2588" * n + "\u2591" * (10 - n)


def render_card(card, pair_note=None):
    snap = card["snapshot"]
    title = ICON + " Launch Radar"
    if card["source"] == "demo":
        title += " \u00b7 " + _safe(card.get("demoLabel") or "FICTIONAL DEMO", 80)
    lines = [title, "%s ($%s)" % (_safe(card["name"]), _safe(card["symbol"], 20)), "CA: %s" % card["mint"]]
    if pair_note:
        lines.append("(DexScreener pair %s resolved to this token.)" % shorten_ca(pair_note, 4))
    lines += ["", "%s Safety Score: %s/100 \u00b7 %s" % (VERDICT_ICON.get(card["verdict"], ""), card["score"],
                                                       card["verdict"]), ""]
    for m in top_metrics(card):
        lines.append("%s: %s" % (m["label"], m["value"]))
    lines.append("Top pool: %s / %s \u00b7 24h volume %s" % (_safe(snap["dexId"], 24), _safe(snap["quoteSymbol"], 16),
                                                           format_usd(snap["volumeH24"])))
    lines += ["", "Checks:"]
    for c in card["checks"]:
        lines.append("%s %s %s/%s \u2014 %s" % (STATUS_MARK.get(c["status"], ""), c["title"], c["score"], c["max"],
                                              _safe(c["plain"], 400)))
    lines += ["", card["takeaway"]]
    for n in card.get("notes") or []:
        lines.append("\u2139\uFE0F " + _safe(n, 200))
    lines += ["", "Scanned: %s" % format_timestamp(card["fetchedAt"]), HONEST_LIMIT, "", NFA]
    return "\n".join(lines)


def _is_pubkey(addr):
    try:
        d = decode_base58(addr)
        return d is not None and len(d) == 32 and inputs.is_mint(addr)
    except Exception:  # noqa: BLE001
        return False


def _resolve_dex_pair(address, fetch_impl):
    """A DexScreener link can point at a pair. If the address is not a token mint, look the pair up."""
    f = fetch_impl or DX.live_fetch
    try:
        payload = f(DX.DEXSCREENER_TOKEN_URL + "/" + address)
    except Exception:  # noqa: BLE001
        payload = None
    pairs = payload.get("pairs") if isinstance(payload, dict) else None
    if isinstance(pairs, list) and any(
            isinstance(p, dict) and address in (
                p["baseToken"].get("address") if isinstance(p.get("baseToken"), dict) else None,
                p["quoteToken"].get("address") if isinstance(p.get("quoteToken"), dict) else None) for p in pairs):
        return address, None
    try:
        payload = f("https://api.dexscreener.com/latest/dex/pairs/solana/" + address)
    except Exception:  # noqa: BLE001
        return address, None
    plist = payload.get("pairs") if isinstance(payload, dict) else None
    if not isinstance(plist, list) or not plist:
        if isinstance(payload, dict) and isinstance(payload.get("pair"), dict):
            plist = [payload["pair"]]
        else:
            plist = []
    for p in plist:
        if not isinstance(p, dict):
            continue
        base = p.get("baseToken")
        if isinstance(base, dict) and isinstance(base.get("address"), str) and _is_pubkey(base["address"]):
            return base["address"], address
    return address, None


def _friendly_error(err):
    if "rate-limited" in err:
        return "DexScreener is rate-limiting right now. Wait a moment, then try again."
    if "timed out" in err:
        return "The live scan timed out after 10 seconds. Please try again in a moment."
    if "offline" in err:
        return "DexScreener could not be reached right now. No score was computed. Please try again shortly."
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
        return render_card(demo_card(p["demo"], now)), False
    if kind == "bad_link":
        if p.get("reason") == "not-solana":
            return _msg("That link is not a Solana token. Launch Radar only scores Solana tokens."), False
        return _msg("I couldn't find a Solana contract in that link. Paste the token's Solscan or DexScreener link, or the mint."), False
    if kind == "too_long":
        return _msg("That is too long. Send one token mint or one Solscan / DexScreener link."), False
    if kind == "invalid":
        return _msg("That does not look like a Solana contract address. Addresses are 32\u201344 base58 characters. Try /launchradar demo to see examples."), False

    pair_note = None
    if kind == "link":
        mint = p["address"]
        if p["dexscreener"]:
            mint, pair_note = _resolve_dex_pair(mint, fetch_impl)
    else:
        mint = p["mint"]

    if inputs.is_secret(mint):
        return blocked(), True
    result = DX.scan_contract(mint, now, fetch_impl=fetch_impl)
    if not result["ok"]:
        if result.get("stopped"):
            return blocked(), True
        return _msg(_friendly_error(result["error"])), False
    return render_card(result["card"], pair_note), False


__all__ = ["run", "usage", "blocked", "demo_list", "render_card", "build_share_summary"]
