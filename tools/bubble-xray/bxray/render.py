"""Telegram rendering for Holder Bubble Map & Bundle X-Ray. Label-safe: no @ mentions, no links."""
import re

from . import inputs, presets, scan
from .base58 import decoded_byte_length
from .format import format_pct, format_usd, shorten_address, utc_stamp
from .jsutil import js_number_to_string
from .summary import build_plain_summary, parse_iso
from .verdict import HONEST_LIMIT, build_technical_notes, build_verdict

ICON = "\U0001FAE7"
NFA = "NFA \u00b7 Research aid only. Not affiliated with Costco Wholesale."
MAX_HOLDERS_SHOWN = 12
MAX_CLUSTERS_SHOWN = 4
MAX_CLUSTER_WALLETS = 6
CLUSTER_MARKS = ["\U0001F7E0", "\U0001F7E1", "\U0001F535", "\U0001F7E3", "\U0001F7E2", "\U0001F7E4"]


def _safe(text):
    s = str(text if text is not None else "")
    s = "".join(ch for ch in s if ch.isprintable() or ch == " ")
    s = s.replace("@", "[@]")
    s = re.sub(r"(?i)\bhttps?://", "hxxp://", s)
    s = re.sub(r"(?i)\b(www\.|app\.)?(dexscreener|solscan|bubblemaps)\.(com|io)",
               lambda m: (m.group(1) or "") + m.group(2) + "[.]" + m.group(3), s)
    return s[:60]


def _short(addr):
    return shorten_address(str(addr or ""), 6)


def blocked():
    return "\n".join([
        ICON + " STOP. That looks like a seed phrase or private key.",
        "",
        "Bubble X-Ray did not check it, did not save it, and did not send it anywhere.",
        "Never paste a seed phrase or private key into a chat, website, or checker.",
        "If this was a real seed, move funds to a new wallet from a trusted device.",
        "",
        "Bubble X-Ray only needs a PUBLIC token mint or a Solscan / DexScreener link.",
        "",
        NFA,
    ])


def usage():
    return "\n".join([
        ICON + " Holder Bubble Map & Bundle X-Ray: see linked holder clusters",
        "",
        "Send a token mint and it maps the top holders, labels pools, lockers, exchanges and burns, and shows wallets that look linked by direct on-chain transfers (the bundled-supply pattern).",
        "",
        "How to use:",
        "\u2022 /bubblexray <mint>",
        "\u2022 A Solscan or DexScreener link works too",
        "\u2022 Try a demo: /bubblexray demo bundle | jup | usdc",
        "",
        "Alias: /bubbles. Read-only: public RugCheck and DexScreener data only. No wallet connect, and it never asks for keys.",
        HONEST_LIMIT,
        "",
        NFA,
    ])


def demo_list():
    return "\n".join([
        ICON + " Bubble X-Ray demos",
        "",
        "\u2022 /bubblexray demo bundle \u2014 offline simulated bundled cluster (lesson)",
        "\u2022 /bubblexray demo jup \u2014 live scan of Jupiter (JUP)",
        "\u2022 /bubblexray demo usdc \u2014 live scan of USD Coin (USDC)",
        "",
        NFA,
    ])


def _msg(text):
    return ICON + " " + text + "\n\n" + NFA


def _mark(node):
    if node["role"] == "cluster":
        idx = node.get("clusterIndex") or 0
        return CLUSTER_MARKS[idx % len(CLUSTER_MARKS)] + " cluster %d" % (idx + 1)
    if node["role"] == "infra":
        label = node.get("label") or {}
        return "\u26AA " + _safe(label.get("name") or "pool / locker / exchange")
    return "\u26AB holder"


def _bar(pct, top):
    if not top or top <= 0:
        return ""
    n = int(round(10.0 * max(0.0, float(pct)) / float(top)))
    n = max(1, min(10, n)) if pct > 0 else 0
    return "\u2588" * n


def render_result(result, pair_note=None, demo_label=None):
    a = result["analysis"]
    verdict = build_verdict(a, {"holdersMissing": result["holdersMissing"], "graphEmpty": result["graphEmpty"],
                                "graphFailed": result["graphFailed"]})
    title = ICON + " Holder Bubble Map & Bundle X-Ray"
    if result["source"] == "demo":
        title += " (offline demo)"
    elif demo_label:
        title += " (live demo)"
    lines = [title, "%s (%s)" % (_safe(result["name"]), _safe(result["symbol"])), "Mint: %s" % result["mint"]]
    if pair_note:
        lines.append("(DexScreener pair %s resolved to this token.)" % _short(pair_note))
    lines += ["", verdict, ""]
    lines.append("Top-10 holders, raw: %s" % format_pct(a["top10RawPct"]))
    lines.append("Top-10 without labeled pools/lockers/exchanges/burns: %s" % format_pct(a["top10ExInfraPct"]))
    lines.append("Linked clusters: %s \u00b7 linked wallets: %s \u00b7 linked supply: %s" % (
        a["linkedClusterCount"], a["linkedWalletCount"], format_pct(a["linkedSupplyPct"])))

    if a["clusters"]:
        lines += ["", "Linked clusters (wallets tied by direct transfers):"]
        for c in a["clusters"][:MAX_CLUSTERS_SHOWN]:
            mark = CLUSTER_MARKS[c["index"] % len(CLUSTER_MARKS)]
            wallets = [_short(w) for w in c["walletIds"][:MAX_CLUSTER_WALLETS]]
            more = c["walletCount"] - len(wallets)
            lines.append("%s Cluster %d: %d wallets, %s of supply \u2014 %s%s" % (
                mark, c["index"] + 1, c["walletCount"], format_pct(c["supplyPct"]), ", ".join(wallets),
                (" +%d more" % more) if more > 0 else ""))
        if len(a["clusters"]) > MAX_CLUSTERS_SHOWN:
            lines.append("\u2026 and %d more smaller clusters." % (len(a["clusters"]) - MAX_CLUSTERS_SHOWN))

    nodes = a["nodes"]
    if nodes:
        top = max(float(n["pct"]) for n in nodes) if nodes else 0
        lines += ["", "Top holders (bubble size = share of supply):"]
        for i, n in enumerate(nodes[:MAX_HOLDERS_SHOWN], 1):
            flag = " \u00b7 insider flag" if n.get("insiderFlag") and n["role"] != "infra" else ""
            extra = " \u00b7 linked wallet outside top list" if n.get("fromGraphOnly") else ""
            lines.append("%d. %s %s  %s %s%s%s" % (i, _bar(n["pct"], top), format_pct(n["pct"]), _short(n["address"]),
                                                  _mark(n), flag, extra))
        if len(nodes) > MAX_HOLDERS_SHOWN:
            lines.append("\u2026 %d more mapped wallets not shown." % (len(nodes) - MAX_HOLDERS_SHOWN))

    m = result["market"]
    lines += ["", "Market: price %s \u00b7 liquidity %s \u00b7 24h volume %s" % (
        format_usd(m["priceUsd"], 6), format_usd(m["liquidityUsd"]) if m["liquidityUsd"] else "none reported",
        format_usd(m["volume24h"]) if m["volume24h"] is not None else "\u2014")]
    if m.get("marketCap") is not None:
        lines[-1] += " \u00b7 mcap %s" % format_usd(m["marketCap"])

    notes = build_technical_notes(a, result["report"], m)
    risk_notes = [x for x in notes if x.startswith("RugCheck")]
    if risk_notes:
        lines += ["", "Details:"] + ["\u2022 " + _safe_note(x) for x in risk_notes]

    warns = [w for w in result["warnings"]]
    if warns:
        lines += [""] + ["\u26A0\uFE0F " + _safe_note(w) for w in warns]
    lines += ["", HONEST_LIMIT]
    try:
        stamp = utc_stamp(parse_iso(result["scannedAt"]))
    except Exception:  # noqa: BLE001
        stamp = ""
    lines.append("Sources: RugCheck report + insider graph \u00b7 DexScreener%s" % ((" \u00b7 scanned " + stamp) if stamp else ""))
    lines += ["", NFA]
    return "\n".join(lines)


def _safe_note(text):
    s = str(text if text is not None else "")
    s = s.replace("@", "[@]")
    s = re.sub(r"(?i)\bhttps?://", "hxxp://", s)
    return s


def _resolve_dex_pair(address, fetch_impl):
    """A DexScreener link can point at a pair. If the address is not a token mint, look the pair up."""
    f = fetch_impl or scan.live_fetch
    try:
        payload = f(scan.dex_token_url(address))
    except Exception:  # noqa: BLE001
        payload = None
    pairs = payload.get("pairs") if isinstance(payload, dict) else None
    if isinstance(pairs, list) and any(
            isinstance(p, dict) and address in (
                p["baseToken"].get("address") if isinstance(p.get("baseToken"), dict) else None,
                p["quoteToken"].get("address") if isinstance(p.get("quoteToken"), dict) else None) for p in pairs):
        return address, None
    try:
        payload = f("https://api.dexscreener.com/latest/dex/pairs/solana/" + scan.encode_uri_component(address))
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
        if isinstance(base, dict) and isinstance(base.get("address"), str) and inputs.is_likely_mint(base["address"]):
            return base["address"], address
    return address, None


def _is_pubkey(addr):
    try:
        return decoded_byte_length(addr) == 32
    except Exception:  # noqa: BLE001
        return False


def run(rest, fetch_impl=None):
    """Return (text, secret_bool)."""
    p = inputs.parse_input(rest)
    kind = p["kind"]
    if kind != "secret" and str(rest or "").strip() == presets.DEMO_BUNDLE_MINT:
        return render_result(presets.build_demo_scan()), False
    if kind == "secret":
        return blocked(), True
    if kind == "empty":
        return usage(), False
    if kind in ("demo_list", "demo_unknown"):
        return demo_list(), False
    if kind == "bad_link":
        if p.get("reason") == "not-solana":
            return _msg("That link is not a Solana token. Bubble X-Ray only maps Solana tokens."), False
        return _msg("I couldn't find a Solana mint in that link. Paste the token's Solscan or DexScreener link, or the mint."), False
    if kind == "too_long":
        return _msg("That is too long. Send one token mint or one Solscan / DexScreener link."), False
    if kind == "invalid":
        return _msg("That does not look like a Solana mint. Addresses are 32\u201344 base58 characters. Try /bubblexray demo to see examples."), False

    pair_note = None
    demo_label = None
    if kind == "demo":
        if p["demo"] == "bundle":
            return render_result(presets.build_demo_scan()), False
        mint = {"jup": presets.LIVE_JUP_MINT, "usdc": presets.LIVE_USDC_MINT}[p["demo"]]
        demo_label = p["demo"]
    elif kind == "link":
        mint = p["address"]
        if p["dexscreener"]:
            mint, pair_note = _resolve_dex_pair(mint, fetch_impl)
    else:
        mint = p["mint"]

    if inputs.is_secret(mint):
        return blocked(), True
    if not _is_pubkey(mint):
        return _msg("That does not look like a Solana mint. Addresses are 32\u201344 base58 characters that decode to 32 bytes."), False
    try:
        result = scan.scan_live_mint(mint, fetch_impl=fetch_impl)
    except scan.ScanError:
        return _msg("Live scan failed. Try /bubblexray demo bundle, or retry in a moment if a free API is rate-limiting."), False
    return render_result(result, pair_note, demo_label), False


__all__ = ["run", "usage", "blocked", "js_number_to_string", "build_plain_summary"]
