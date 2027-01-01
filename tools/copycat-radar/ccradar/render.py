"""Telegram rendering for Copycat & Serial-Rugger Radar. Label-safe: no @ mentions, no links."""
import re

from . import api, inputs, scan
from .format import format_age, format_risk_score, format_timestamp, format_usd, short_addr
from .jsutil import js_number_to_string

ICON = "\U0001F46F"
NFA = "NFA \u00b7 Paper research aid only. Read-only check, never a buy or sell signal."
VERDICT_ICON = {"clean": "\U0001F7E2", "official": "\U0001F7E2", "caution": "\U0001F7E1", "warning": "\U0001F534",
                "empty": "\u26AA", "error": "\u26AA"}
ROLE_LABEL = {"original": "Likely original", "clone": "Lookalike", "related": "Related"}
MAX_TOKENS_SHOWN = 6


def _safe(text):
    s = str(text if text is not None else "")
    s = s.replace("@", "[@]")
    s = re.sub(r"(?i)\bhttps?://", "hxxp://", s)
    s = re.sub(r"(?i)\b(www\.)?(dexscreener|solscan)\.com", lambda m: (m.group(1) or "") + m.group(2) + "[.]com", s)
    return s


def blocked():
    return "\n".join([
        ICON + " STOP. That looks like a seed phrase or private key.",
        "",
        "Copycat Radar did not check it, did not save it, and did not send it anywhere.",
        "Never paste a seed phrase or private key into a chat, website, or checker.",
        "If this was a real seed, move funds to a new wallet from a trusted device.",
        "",
        "Copycat Radar only needs a PUBLIC ticker, mint, or Solscan / DexScreener link.",
        "",
        NFA,
    ])


def usage():
    return "\n".join([
        ICON + " Copycat & Serial-Rugger Radar: spot lookalike clone tokens",
        "",
        "Send a ticker or mint and the radar finds other Solana tokens using the same name or ticker, picks the likely original, and flags creator wallets that launched more than one token (the serial-rugger pattern).",
        "",
        "How to use:",
        "\u2022 /copycat <ticker>  (example: /copycat BONK)",
        "\u2022 /copycat <mint>",
        "\u2022 A Solscan or DexScreener link works too",
        "\u2022 Try a demo: /copycat demo bonk | serial | usdc",
        "",
        "Alias: /copycatradar. Read-only: public DexScreener and RugCheck data only. No wallet connect, and it never asks for keys.",
        "Same ticker does not mean same coin. Always compare the full mint address.",
        "",
        NFA,
    ])


def demo_list():
    return "\n".join([
        ICON + " Copycat Radar demos",
        "",
        "\u2022 /copycat demo bonk \u2014 live ticker clone scan (BONK)",
        "\u2022 /copycat demo serial \u2014 fictional serial-rugger chain ($FAKECAT / $FAKECAT2)",
        "\u2022 /copycat demo usdc \u2014 live clean original token (USDC)",
        "",
        NFA,
    ])


def _msg(text):
    return ICON + " " + text + "\n\n" + NFA


def _resolve_dex_pair(address, fetch_impl):
    """A DexScreener link can point at a pair. If the address is not a token mint, look the pair up."""
    try:
        pairs = api.fetch_dex_token(address, fetch_impl)
    except Exception:  # noqa: BLE001
        pairs = []
    if any(isinstance(p, dict) and address in (
            (p.get("baseToken") or {}).get("address") if isinstance(p.get("baseToken"), dict) else None,
            (p.get("quoteToken") or {}).get("address") if isinstance(p.get("quoteToken"), dict) else None) for p in pairs):
        return address, None
    try:
        payload = (fetch_impl or api.live_fetch)(api.dex_pair_url(address), 12000)
    except Exception:  # noqa: BLE001
        return address, None
    plist = api.parse_dex_pairs(payload)
    if not plist and isinstance(payload, dict) and isinstance(payload.get("pair"), dict):
        plist = [payload["pair"]]
    for p in plist:
        if not isinstance(p, dict):
            continue
        base = p.get("baseToken")
        if isinstance(base, dict) and isinstance(base.get("address"), str) and inputs.is_mint(base["address"]):
            return base["address"], address
    return address, None


def _token_line(t, now, fictional):
    role = t.get("role")
    label = ROLE_LABEL.get(role, "Related")
    if fictional and role == "original":
        label = "Oldest mint in cluster"
    bits = ["%s %s" % (_safe(t["symbol"]), t["mint"])]
    line = "\u2022 %s: %s" % (label, bits[0])
    if _safe(t["name"]) and t["name"] != t["symbol"]:
        line += " (%s)" % _safe(t["name"])
    details = ["liquidity %s" % format_usd(t["liquidityUsd"]), "24h volume %s" % format_usd(t["volume24h"]),
               format_age(t.get("pairCreatedAt"), now)]
    rug = t.get("rug")
    if isinstance(rug, dict):
        if rug.get("scoreNormalised") is not None:
            details.append("RugCheck %s" % format_risk_score(rug.get("scoreNormalised")))
        if rug.get("creator"):
            details.append("creator %s" % short_addr(rug.get("creator"), 4))
    out = [line, "   " + " \u00b7 ".join(details)]
    if t.get("warnings"):
        out.append("   \u26A0\uFE0F " + _safe(", ".join(t["warnings"])))
    return out


def render_result(result, pair_note=None):
    now = result["scannedAt"]
    icon = VERDICT_ICON.get(result["verdict"], "\u26AA")
    q = result["query"]
    lines = [ICON + " Copycat & Serial-Rugger Radar",
             "Search: " + _safe(q.get("display") or q.get("normalized") or "(none)")]
    if pair_note:
        lines.append("DexScreener pair %s is for token mint %s." % (short_addr(pair_note, 4),
                                                                   result["query"].get("normalized")))
    lines += ["", "%s %s" % (icon, _safe(result["headline"])), _safe(result["plainEnglish"])]
    if result.get("officialReference") and result.get("officialMint"):
        lines += ["", "\u2705 Official Costco Cat mint: " + result["officialMint"]]
    tokens = result.get("tokens") or []
    if tokens:
        lines += ["", "Lookalikes found: %d" % result["cloneCount"]]
        for t in tokens[:MAX_TOKENS_SHOWN]:
            lines += _token_line(t, now, result.get("fictional"))
        if len(tokens) > MAX_TOKENS_SHOWN:
            lines.append("\u2026 and %d more token(s) not shown." % (len(tokens) - MAX_TOKENS_SHOWN))
    serial = [g for g in result.get("creatorGroups") or [] if g.get("serial")]
    if serial:
        lines += ["", "\U0001F9F6 Shared creator wallets:"]
        for g in serial[:3]:
            lines.append("\u2022 %s launched %d of these mints: %s%s" % (
                short_addr(g["creator"], 4), len(g["mints"]), ", ".join(_safe(s) for s in g["symbols"][:5]),
                " \u26A0\uFE0F danger/insider flag" if g.get("danger") else ""))
    gap = result.get("gap")
    if gap:
        lg = gap.get("liquidityGap")
        if lg is None:
            gap_txt = "n/a"
        elif lg == float("inf"):
            gap_txt = "top lookalike has no liquidity"
        else:
            gap_txt = "%sx" % (js_number_to_string(round(lg, 1)) if lg < 1000 else format_usd(lg)[1:])
        age = gap.get("ageGapDays")
        if age is None:
            age_txt = "age unknown"
        elif age >= 0:
            age_txt = "%s is %dd older" % ("oldest mint" if result.get("fictional") else "likely original", round(age))
        else:
            age_txt = "lookalike is %dd older" % round(abs(age))
        lines += ["", "Liquidity gap (original vs top lookalike): %s vs %s (%s) \u00b7 %s" % (
            format_usd(gap.get("originalLiquidity")), format_usd(gap.get("cloneLiquidity")), gap_txt, age_txt)]
    if result.get("spoofWarnings"):
        lines += ["", "Spoof warnings:"]
        lines += ["\u2022 " + _safe(w) for w in result["spoofWarnings"][:6]]
    notes = list(result.get("notices") or [])
    if result.get("fictional"):
        notes = [n for n in notes if n != result["plainEnglish"]]
    if notes:
        lines += [""] + ["Note: " + _safe(n) for n in notes[:3]]
    src = result.get("sources") or {}
    lines += ["", "Sources: DexScreener %s \u00b7 RugCheck %s \u00b7 scanned %s" % (
        src.get("dexscreener"), src.get("rugcheck"), format_timestamp(now))]
    lines += ["", NFA]
    return "\n".join(lines)


def run(rest, fetch_impl=None, now=None):
    """Return (text, secret_bool)."""
    p = inputs.parse_input(rest)
    kind = p["kind"]
    if kind == "secret":
        return blocked(), True
    if kind == "empty":
        return usage(), False
    if kind == "demo_list" or kind == "demo_unknown":
        return demo_list(), False
    if kind == "bad_link":
        if p.get("reason") == "not-solana":
            return _msg("That DexScreener link is not a Solana token. Copycat Radar only checks Solana tokens."), False
        return _msg("I couldn't find a Solana mint in that link. Paste the token's Solscan or DexScreener link, the mint, or a ticker."), False
    if kind == "too_long":
        return _msg("That is too long. Send one ticker, mint, or Solscan / DexScreener link."), False
    pair_note = None
    demo = None
    if kind == "demo":
        if p["demo"] == "serial":
            demo = "serial"
            query = "$FAKECAT"
        else:
            query = {"bonk": "BONK", "usdc": "USDC"}[p["demo"]]
    elif kind == "link":
        query = p["address"]
        if p["dexscreener"]:
            resolved, pair_note = _resolve_dex_pair(query, fetch_impl)
            query = resolved
    else:
        query = p["query"]
    result = scan.run_scan(query, fetch_impl=fetch_impl, now=now, demo=demo)
    if result["headline"] == "STOP":
        return blocked(), True
    if kind == "demo" and demo is None:
        text = render_result(result, pair_note)
        text = text.replace(ICON + " Copycat & Serial-Rugger Radar\n", ICON + " Copycat & Serial-Rugger Radar (live demo)\n", 1)
        return text, False
    return render_result(result, pair_note), False
