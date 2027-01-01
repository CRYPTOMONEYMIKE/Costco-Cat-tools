"""Telegram rendering and command flow for Poison Radar. Label-safe: no @ mentions, no clickable links."""
import re

from . import demos, diff as DF, inputs, rpc
from .addresses import shorten_address

ICON = "\u2620\ufe0f"
NFA = "NFA \u00b7 Research aid only. Not affiliated with Costco Wholesale."
VERDICT_ICON = {"HIGH RISK": "\U0001F534", "CAUTION": "\U0001F7E1", "CLEAN": "\U0001F7E2"}
HONEST_LIMIT = ("Poison Radar reads recent public history only (up to the last 40 transactions). A CLEAN result does "
                "not prove a wallet is safe. Always compare every character of an address before you send.")
DIFF_ICON = {
    "EXACT MATCH": "\U0001F7E2",
    "SPOOF ALERT": "\U0001F534",
    "DIFFERENT ADDRESS": "\U0001F7E1",
    "INVALID ADDRESS": "\u26AA",
}


def _safe(text, limit=300):
    s = str(text if text is not None else "")
    s = "".join(ch for ch in s if ch.isprintable() or ch == " ")
    s = s.replace("@", "[@]")
    s = re.sub(r"(?i)\bhttps://", "hxxps://", s)
    s = re.sub(r"(?i)\bhttp://", "hxxp://", s)
    s = re.sub(r"(?i)\b(www\.)?([a-z0-9-]+)\.(com|io|ag|org|app|net|xyz|bot|example|so|fm)\b",
               lambda m: (m.group(1) or "") + m.group(2) + "[.]" + m.group(3), s)
    return s[:limit]


def _msg(text):
    return ICON + " " + text + "\n\n" + NFA


def blocked():
    return "\n".join([
        ICON + " STOP. That looks like a seed phrase or private key.",
        "",
        "Poison Radar did not check it, did not save it, and did not send it anywhere.",
        "Never paste a seed phrase or private key into a chat, website, or checker.",
        "If this was a real seed, move funds to a new wallet from a trusted device.",
        "",
        "Poison Radar only needs PUBLIC wallet addresses.",
        "",
        NFA,
    ])


def usage():
    return "\n".join([
        ICON + " Poison Radar: address-poisoning check + before-you-paste address diff",
        "",
        "Address poisoning is a copy-paste trick. A stranger sends a tiny transfer from a lookalike address that "
        "starts and ends like someone you actually paid. Later, your wallet history can tempt you to copy the wrong "
        "one.",
        "",
        "How to use:",
        "\u2022 /poisonradar <public Solana wallet> \u2014 scan recent history for lookalike dust traps",
        "\u2022 /poisonradar <expected address> <pasted address> \u2014 compare two addresses before you send "
        "(Solana or EVM 0x, offline)",
        "\u2022 Solscan / explorer account links work too",
        "\u2022 Try a demo: /poisonradar demo poisoned | dust | clean | solana | evm",
        "",
        "Alias: /addrcheck. The older /poison check is unchanged.",
        "Read-only: no wallet connect, no signing, and it never asks for keys.",
        "",
        NFA,
    ])


def demo_list():
    return "\n".join([
        ICON + " Poison Radar demos (built-in, offline)",
        "",
        "\u2022 /poisonradar demo poisoned \u2014 poisoned active wallet (HIGH RISK, 3 lookalikes)",
        "\u2022 /poisonradar demo dust \u2014 dust-spammed wallet (CAUTION, 8 tiny pings)",
        "\u2022 /poisonradar demo clean \u2014 clean wallet (CLEAN)",
        "\u2022 /poisonradar demo solana \u2014 Solana before-you-paste spoof example",
        "\u2022 /poisonradar demo evm \u2014 EVM before-you-paste spoof example",
        "",
        NFA,
    ])


def _amount(t):
    a = t.get("amount")
    try:
        s = ("%.9f" % float(a)).rstrip("0").rstrip(".")
    except (TypeError, ValueError):
        s = str(a)
    return (s or "0") + " " + str(t.get("asset") or "")


def _diff_lines(expected, pasted, label_a, label_b):
    d = DF.compare_addresses(expected, pasted)
    lines = []
    if not d["expectedCells"] and not d["pastedCells"]:
        return lines
    lines.append(label_a + ": " + d["expected"])
    lines.append(label_b + ": " + d["pasted"])
    marks_a = "".join("^" if c["kind"] in ("prefix", "suffix") else ("x" if c["kind"] in ("diff", "missing") else " ")
                      for c in d["expectedCells"])
    marks_b = "".join("^" if c["kind"] in ("prefix", "suffix") else ("x" if c["kind"] in ("diff", "missing") else " ")
                      for c in d["pastedCells"])
    pad_a = " " * (len(label_a) + 2)
    pad_b = " " * (len(label_b) + 2)
    if marks_a.strip() or marks_b.strip():
        lines.append(pad_a + marks_a.rstrip())
        lines.append(pad_b + marks_b.rstrip())
        lines.append("^ = matching start/end, x = different character")
    return lines


def render_report(report, demo_label=None):
    title = ICON + " Poison Radar"
    if demo_label:
        title += " \u00b7 DEMO (built-in offline sample)"
    lines = [title, ""]
    lines.append("%s %s" % (VERDICT_ICON.get(report["verdict"], ""), report["verdict"]))
    lines.append(_safe(report["headline"], 400))
    lines.append("")
    lines.append("Wallet: %s \u00b7 %d transfers \u00b7 %d spoofs \u00b7 %d dust pings%s" % (
        report["wallet"], report["scannedCount"], len(report["spoofPairs"]), report["dustPingCount"],
        (" \u00b7 " + report["demoLabel"]) if report.get("demoLabel") else ""))
    if report["spoofPairs"]:
        lines += ["", "Spot the spoof (compare the middle characters):"]
        for pair in report["spoofPairs"][:5]:
            lines.append("")
            lines.append("Lookalike of %s \u00b7 %d start + %d end match" % (
                shorten_address(pair["realAddress"], 6), pair["match"]["prefixLength"], pair["match"]["suffixLength"]))
            lines += _diff_lines(pair["realAddress"], pair["spoofAddress"], "Real  ", "Spoof ")
    if report["transfers"]:
        lines += ["", "Scanned transfers:"]
        for t in report["transfers"][:15]:
            lines.append("\u2022 %s %s %s \u2014 %s" % (t.get("direction"), _amount(t),
                                                        shorten_address(str(t.get("counterparty") or ""), 6),
                                                        "dust / bait" if t.get("dust") else "real value"))
        if len(report["transfers"]) > 15:
            lines.append("\u2022 \u2026 and %d more" % (len(report["transfers"]) - 15))
    lines += ["", "Technical details:"]
    for t in report["technical"]:
        lines.append("    \u00b7 " + _safe(t, 300))
    lines += ["", "Before you send: /poisonradar <expected address> <pasted address> compares every character.",
              HONEST_LIMIT, "", NFA]
    return "\n".join(lines)


def render_diff(expected, pasted, demo_label=None):
    d = DF.compare_addresses(expected, pasted)
    if d["verdict"] == "SECRET BLOCKED":
        return blocked(), True
    title = ICON + " Poison Radar \u00b7 Before-You-Paste Diff"
    if demo_label:
        title += " \u00b7 DEMO"
    key = next((k for k in DIFF_ICON if d["verdict"].startswith(k)), "")
    lines = [title, "", "%s %s" % (DIFF_ICON.get(key, ""), d["verdict"]), _safe(d["explanation"], 500)]
    if d["verdict"] == "INVALID ADDRESS":
        lines += ["", "Expected: " + (_safe(d["expected"], 120) or "(empty)"),
                  "Pasted: " + (_safe(d["pasted"], 120) or "(empty)")]
    else:
        body = _diff_lines(d["expected"], d["pasted"], "Expected", "Pasted  ")
        if body:
            lines += [""] + body
        lines.append("Chain: " + d["chain"])
        if d["verdict"].startswith("SPOOF"):
            lines.append("Matching: %d start + %d end characters." % (d["prefixLength"], d["suffixLength"]))
    lines += ["", "Only send if every character matches an address you got from the recipient directly, never one "
              "copied from wallet history.", "", NFA]
    return "\n".join(lines), False


def run(rest, scan=None):
    """Return (text, secret_bool). scan(wallet) -> report; defaults to the live read-only RPC scan."""
    p = inputs.parse_input(rest)
    kind = p["kind"]
    if kind == "secret":
        return blocked(), True
    if kind == "empty":
        return usage(), False
    if kind in ("demo_list", "demo_unknown"):
        return demo_list(), False
    if kind == "too_long":
        return _msg("That is too long. Send one public wallet, or two addresses to compare."), False
    if kind == "invalid":
        return _msg(p["error"]), False
    if kind == "demo":
        demo = p["demo"]
        if demo in ("poisoned", "dust", "clean"):
            return render_report(demos.scan_demo_wallet(demo), demo_label=demo), False
        if demo == "solana":
            return render_diff(demos.PASTE_FIXTURES["solanaReal"], demos.PASTE_FIXTURES["solanaSpoof"], "solana")
        return render_diff(demos.PASTE_FIXTURES["evmReal"], demos.PASTE_FIXTURES["evmSpoof"], "evm")
    if kind == "diff":
        return render_diff(p["expected"], p["pasted"])
    wallet = p["wallet"]
    if inputs.is_secret(wallet):
        return blocked(), True
    scan = scan or rpc.scan_wallet_live
    try:
        report = scan(wallet)
    except rpc.RpcError as e:
        if e.code == "invalid":
            if "secret" in str(e).lower():
                return blocked(), True
            return _msg("Enter a valid public Solana wallet address. Demo wallets work offline: /poisonradar demo"), \
                False
        return _msg("Couldn't read that wallet's public history right now (the public Solana RPC did not answer). "
                    "Please try again shortly, or try /poisonradar demo poisoned."), False
    except Exception:  # noqa: BLE001
        return _msg("Couldn't read that wallet's public history right now. Please try again shortly."), False
    return render_report(report), False
