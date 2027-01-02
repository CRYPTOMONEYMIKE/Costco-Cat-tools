"""Telegram rendering and command flow for Copy-Trader Wallet Audit. Label-safe: no @ mentions, no clickable links."""
import math
import re
import time

from . import inputs
from . import solana_scan as SS
from .copy_replay import delay_seconds_for, simulate_copy_replay
from .detectors import collect_trap_flags
from .format import format_hold, format_pct, format_usd_signed, format_win_rate, short_address, utc_stamp
from .jsutil import js_round
from .pnl import build_audit, filter_trades_by_window
from .presets import PRESETS, load_preset
from .summary import build_plain_summary
from .verdict import build_verdict, format_best_share, window_label

ICON = "\U0001F575\uFE0F"
NFA = "NFA \u00b7 Research aid only. Not affiliated with Costco Wholesale."
DEFAULT_WINDOW = "all"
DEFAULT_DELAY = "2b"
DEFAULT_BUY_SIZE = 200
DEFAULT_FEE_PCT = 1.5
MAX_TRADE_ROWS = 8
HONEST_LIMIT = ("Copy-Trader Audit reads a recent slice of public history (up to 60 signatures / 50 token events). "
                "Copy results use the web app's modelled price path between each buy and sell, not tick-by-tick prices, "
                "so treat them as a warning check, not a backtest.")
DELAY_LABEL = {"1b": "1 block", "2b": "2 blocks", "5s": "5 seconds", "15s": "15 seconds"}
DEMO_CMD = {"exit-trap": "trap", "lottery": "lottery", "transfer-dump": "dump", "swing": "swing"}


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
        "Copy-Trader Audit did not check it, did not save it, and did not send it anywhere.",
        "Never paste a seed phrase or private key into a chat, website, or checker.",
        "If this was a real seed, move funds to a new wallet from a trusted device.",
        "",
        "Copy-Trader Audit only needs a PUBLIC wallet address or a Solscan wallet link.",
        "",
        NFA,
    ])


def usage():
    return "\n".join([
        ICON + " Copy-Trader Wallet Audit: would YOU have made money copying this wallet?",
        "",
        "Send a public Solana wallet and it checks whether the headline PnL is real and copyable, or a trap: one lucky trade, tokens that arrived by transfer and were sold as fake profit, or first-block snipes that turn copiers into exit liquidity. It replays the trades with a copy delay, buy size and fees.",
        "",
        "How to use:",
        "\u2022 /copyaudit <public wallet>",
        "\u2022 A Solscan or Solana Explorer wallet link works too",
        "\u2022 Add a window and copy delay: /copyaudit <wallet> 30d 5s (windows 7d, 30d, 90d, all \u00b7 delays 1b, 2b, 5s, 15s)",
        "\u2022 Try a demo: /copyaudit demo trap | lottery | dump | swing",
        "",
        "Alias: /whaleaudit.",
        "Read-only: public data only. No wallet connect, and it never asks for keys.",
        "",
        NFA,
    ])


def demo_list():
    lines = [ICON + " Copy-Trader Audit demos (educational reconstructions, offline)", ""]
    for p in PRESETS:
        lines.append("\u2022 /copyaudit demo %s \u2014 %s. %s" % (DEMO_CMD[p["id"]], p["name"], p["blurb"]))
    lines += ["", NFA]
    return "\n".join(lines)


def analyze(audit_data, window, delay_id):
    """Same computation as the web app's App.tsx memos."""
    now_sec = math.floor(audit_data["meta"]["scannedAt"] / 1000)
    days = {"7d": 7, "30d": 30, "90d": 90}.get(window)
    in_window = [t for t in audit_data["trades"] if window == "all" or t["sellTime"] >= now_sec - days * 86400]
    flags = collect_trap_flags(in_window)
    audit = build_audit(audit_data["trades"], window, now_sec, flags)
    sim = simulate_copy_replay([t for t in audit["trades"] if t["basisKnown"]], delay_seconds_for(delay_id),
                               DEFAULT_BUY_SIZE, DEFAULT_FEE_PCT)
    verdict = build_verdict(audit, sim, audit_data["meta"])
    return audit, sim, verdict


def _bought_label(t):
    if not t["basisKnown"]:
        return "buy not in window"
    if t["transferredIn"]:
        return "transferred in"
    return "bought"


def render_audit(audit_data, window, delay_id):
    meta = audit_data["meta"]
    audit, sim, verdict = analyze(audit_data, window, delay_id)
    title = ICON + " Copy-Trader Wallet Audit"
    if meta["source"] == "preset":
        title += " \u00b7 DEMO: " + _safe(meta["label"], 80)
        lines = [title, "Educational reconstruction, not a live wallet."]
    else:
        lines = [title, "Wallet: %s" % short_address(meta["address"])]
    lines += ["", "\U0001F4CB " + verdict["headline"], verdict["detail"], ""]
    lines.append("Window: %s \u00b7 %d closed trade%s" % (window_label(audit["window"]), len(audit["trades"]),
                                                        "" if len(audit["trades"]) == 1 else "s"))
    wr = audit["winRate"]
    lines.append("\U0001F4B5 Realized PnL: %s" % format_usd_signed(audit["headlinePnlUsd"]))
    lines.append("\U0001F3AF Win rate: %s (%d/%d)" % (format_win_rate(wr["winRate"]), wr["wins"], wr["closedCount"]))
    lines.append("\U0001F3AB PnL without best trade: %s" % format_usd_signed(audit["stripOut"]["pnlWithoutBestUsd"]))
    lines.append("\U0001F4CA Best trade share: %s" % _safe(format_best_share(audit), 120))
    if audit["adjustedPnlUsd"] != audit["headlinePnlUsd"]:
        lines.append("\U0001F9FE PnL excluding transferred-in tokens: %s" % format_usd_signed(audit["adjustedPnlUsd"]))
    lines += ["", "Trap flags:"]
    if audit["flags"]:
        for f in audit["flags"]:
            mark = "\U0001F6A9" if f["severity"] == "high" else "\u26A0\uFE0F"
            lines.append("%s %s \u2014 %s" % (mark, f["title"], f["detail"]))
    else:
        lines.append("\u2705 none")
    lines += ["", "Copy replay (delay %s \u00b7 $%d buys \u00b7 %s%% fees+slippage):" % (
        DELAY_LABEL.get(delay_id, delay_id), DEFAULT_BUY_SIZE, "1.5")]
    lines.append("Leader replay PnL: %s" % format_usd_signed(sim["leaderPnlUsd"]))
    lines.append("Your simulated copy PnL: %s" % format_usd_signed(sim["copierPnlUsd"]))
    lines.append("Median trade: leader %s \u00b7 copier %s" % (format_pct(sim["medianLeaderReturnPct"]),
                                                             format_pct(sim["medianCopierReturnPct"])))
    trades = sorted(audit["trades"], key=lambda t: t["sellTime"], reverse=True)
    if trades:
        lines += ["", "Recent closed trades:"]
        for t in trades[:MAX_TRADE_ROWS]:
            pnl = format_usd_signed(t["pnlUsd"]) if t["basisKnown"] else "unknown"
            lines.append("\u2022 %s \u00b7 held %s \u00b7 %s \u00b7 %s" % (_safe(t["symbol"], 16),
                                                                        format_hold(t["holdSeconds"]), pnl,
                                                                        _bought_label(t)))
        if len(trades) > MAX_TRADE_ROWS:
            lines.append("\u2026 and %d more" % (len(trades) - MAX_TRADE_ROWS))
    lines += ["", _safe(meta["windowNote"], 300), "Audited: %s" % utc_stamp(meta["scannedAt"])]
    if meta["source"] == "live":
        lines.append(HONEST_LIMIT)
    lines += ["", NFA]
    return "\n".join(lines)


def _friendly_scan_error(err):
    code = getattr(err, "code", "rpc")
    if code == "rate_limit":
        return "Public Solana RPC is rate-limited right now. Wait a few seconds and try again, or try /copyaudit demo."
    if code == "empty":
        return str(err) + " Try /copyaudit demo to see an example."
    if code == "invalid":
        return str(err)
    return "Public Solana RPC could not be reached right now. No audit was computed. Please try again shortly."


def run(rest, scan_impl=None, now_sec=None):
    """Return (text, secret_bool)."""
    p = inputs.parse_input(rest)
    kind = p["kind"]
    if kind == "secret":
        return blocked(), True
    if kind == "empty":
        return usage(), False
    if kind in ("demo_list", "demo_unknown"):
        return demo_list(), False
    window = p.get("window") or DEFAULT_WINDOW
    delay = p.get("delay") or DEFAULT_DELAY
    if kind == "demo":
        return render_audit(load_preset(p["demo"], now_sec), window, delay), False
    if kind == "bad_link":
        if p.get("reason") == "tx-link":
            return _msg("That is a transaction link. Send the wallet's Solscan account link or its public address."), False
        if p.get("reason") == "unsupported":
            return _msg("I can only read Solscan, Solana Explorer, SolanaFM or Solana Beach wallet links. Or send the public wallet address."), False
        return _msg("I couldn't find a wallet address in that link. Paste the wallet's Solscan link or the public address."), False
    if kind == "too_long":
        return _msg("That is too long. Send one public wallet address or one Solscan wallet link."), False
    if kind == "invalid":
        return _msg("That does not look like a public Solana wallet address. Addresses are 32\u201344 base58 characters. Try /copyaudit demo to see examples."), False

    addr = p["address"]
    if inputs.is_secret(addr):
        return blocked(), True
    if not inputs.is_solana_public_key(addr):
        return _msg("That does not look like a public Solana wallet address. Addresses are 32\u201344 base58 characters. Try /copyaudit demo to see examples."), False
    scan = scan_impl or SS.scan_wallet
    try:
        data = scan(addr)
    except SS.ScanError as e:
        return _msg(_friendly_scan_error(e)), False
    except Exception:  # noqa: BLE001 - network / bad JSON failures from the RPC layer
        return _msg(_friendly_scan_error(Exception("rpc"))), False
    return render_audit(data, window, delay), False


__all__ = ["run", "usage", "blocked", "demo_list", "render_audit", "analyze", "build_plain_summary",
           "filter_trades_by_window", "js_round", "time"]
