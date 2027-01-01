"""Plain-English Telegram rendering for Wallet Radar (from web lib/summary.ts, adapted for chat).

Label-safe: no @ mentions and no links in the text. Explorer / revoke sites are named without a URL.
"""
from .score import EVM_CHAINS
from .secret_guard import shorten_address

NFA = "NFA. Read-only research aid. Not financial advice."
ICON = "\U0001F4E1"
MAX_FINDINGS = 8

SEVERITY_ICON = {"danger": "\U0001F534", "caution": "\U0001F7E1", "info": "\u2139\uFE0F"}
GRADE_ICON = {"A": "\U0001F7E2", "B": "\U0001F7E2", "C": "\U0001F7E1", "D": "\U0001F7E0", "F": "\U0001F534"}

EVM_CHECKERS = {
    "1": "the Etherscan token approval checker",
    "8453": "the Basescan token approval checker",
    "42161": "the Arbiscan token approval checker",
    "56": "the BscScan token approval checker",
    "137": "the Polygonscan token approval checker",
}


def usage():
    return "\n".join([
        ICON + " Wallet Radar: check a PUBLIC wallet for risky token delegates and approvals",
        "",
        "What it looks for:",
        "\u2022 Solana: token delegates that can spend your tokens, a close authority that is not you, and "
        "Token-2022 permanent-delegate / mint close traps",
        "\u2022 EVM (Ethereum, Base, Arbitrum, BSC, Polygon): unlimited or risky token approvals",
        "",
        "How to use:",
        "\u2022 /walletradar <Solana wallet>",
        "\u2022 /walletradar <0x wallet> [chain]  (chain: eth, base, arbitrum, bsc, polygon; default eth)",
        "\u2022 Solscan account links and Etherscan-family address links work too",
        "\u2022 Try a fictional demo: /walletradar demo clean | demo risky | demo evm",
        "",
        "Alias: /delegates. Read-only: no wallet connect, nothing is signed.",
        "Never paste a seed phrase or private key.",
        "",
        NFA,
    ])


def revoke_steps(result):
    if result["chainKind"] == "solana":
        return "How to revoke safely on Solana", [
            "Open Phantom or Solflare from the official app you already installed. Do not use a link from a DM, "
            "email, or ad.",
            "Look in the wallet settings for token approvals, active approvals, or connected apps.",
            "Revoke any delegate you do not recognize. Only approve the exact amount a trusted app needs.",
            "If a Token-2022 mint has a permanent delegate, you usually cannot switch that off yourself. Treat "
            "unknown tokens with that setting as unsafe.",
            "Never paste a seed phrase or private key into a revoke page. A real revoke asks your wallet to sign a "
            "transaction you can read.",
        ]
    checker = EVM_CHECKERS.get(result.get("chainId"), EVM_CHECKERS["1"])
    return "How to revoke safely on EVM", [
        "Type revoke.cash yourself, or open %s for %s. Do not use a random DM link." % (checker, result["chainLabel"]),
        "Check the site twice. A revoke site should never ask for a seed phrase or private key.",
        "Revoke unlimited approvals you no longer need, starting with unknown spenders.",
        "After revoking, scan the same public address again to confirm the allowance is gone.",
    ]


def _receipt_lines(finding):
    out = []
    for r in finding.get("receipts") or []:
        v = str(r.get("value", ""))
        if len(v) > 90:
            v = v[:87] + "..."
        out.append("   %s: %s" % (r.get("label", ""), v))
    return out


def render_result(result):
    sol = result["chainKind"] == "solana"
    n = result["riskyDelegateCount"] if sol else result["riskyApprovalCount"]
    risky = ("%d risky delegate/trap%s" % (n, "" if n == 1 else "s")) if sol else (
        "%d risky approval%s" % (n, "" if n == 1 else "s"))
    lines = [
        ICON + " Wallet Radar" + (" (fictional demo)" if result.get("source") == "demo" else ""),
        "Wallet: %s (%s)" % (shorten_address(result["address"]), result["chainLabel"]),
        "%s Grade %s \u00B7 Score %s/100" % (GRADE_ICON.get(result["grade"], ""), result["grade"], result["score"]),
        risky,
    ]
    if result.get("status") == "partial":
        lines.append("\u26A0\uFE0F Partial result: some checks could not finish, so this grade may look better than "
                     "reality.")
    findings = result.get("findings") or []
    if not findings:
        lines += ["", "\u2705 No risky delegates or approvals found."]
    else:
        lines.append("")
        order = {"danger": 0, "caution": 1, "info": 2}
        shown = sorted(findings, key=lambda f: order.get(f.get("severity"), 3))
        for f in shown[:MAX_FINDINGS]:
            lines.append("%s %s" % (SEVERITY_ICON.get(f.get("severity"), "\u2022"), f.get("title", "")))
            lines.append("   " + f.get("plainEnglish", ""))
            lines += _receipt_lines(f)
        if len(shown) > MAX_FINDINGS:
            lines.append("\u2026 and %d more finding%s not shown here." % (len(shown) - MAX_FINDINGS,
                                                                        "" if len(shown) - MAX_FINDINGS == 1 else "s"))
    notes = result.get("notes") or []
    if notes:
        lines.append("")
        for note in notes:
            lines.append("\u2139\uFE0F " + note)
    if findings:
        title, steps = revoke_steps(result)
        lines += ["", title + ":"]
        for i, s in enumerate(steps, 1):
            lines.append("%d. %s" % (i, s))
    lines += ["", NFA]
    return "\n".join(lines)


def render_failure(outcome):
    msg = outcome.get("message") or "The lookup failed."
    return "\n".join([ICON + " Wallet Radar could not finish that check.", "", msg, "",
                      "Try a fictional demo meanwhile: /walletradar demo risky", "", NFA])


def render_blocked(message):
    return "\U0001F6D1 " + message + "\n\n" + NFA


def render_invalid(message):
    return "\n".join([ICON + " " + message, "", "Type /walletradar to see how to use it.", "", NFA])


__all__ = ["usage", "render_result", "render_failure", "render_blocked", "render_invalid", "NFA", "EVM_CHAINS"]
