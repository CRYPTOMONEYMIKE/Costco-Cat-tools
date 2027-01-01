"""Plain-English Telegram rendering for Sign Decoder. Label-safe: no @ mentions, no links."""
import re

from .explain import format_token_amount, lamports_to_sol
from .scenarios import SCENARIOS

NFA = "NFA. Read-only research aid. Not financial advice."
ICON = "\U0001F50D"
VERDICT_ICON = {"stop": "\U0001F6D1", "caution": "\u26A0\uFE0F", "standard": "\U0001F7E2"}
SEVERITY_ICON = {"critical": "\U0001F534", "high": "\U0001F7E0", "info": "\u2139\uFE0F"}
MAX_IX = 12
MAX_FLAGS = 8
MAX_CHANGES = 6


def clean(text, limit=220):
    """Make untrusted on-chain text (memos, RPC strings) safe for a group chat."""
    text = str(text if text is not None else "")
    text = "".join(ch if (ch.isprintable() or ch == " ") else " " for ch in text)
    text = text.replace("@", "(at) ")
    text = re.sub(r"(?i)h\s*t\s*t\s*p\s*s?\s*:\s*/\s*/", "[link] ", text)
    text = re.sub(r"(?i)\b(www\.|t\.me/|discord\.gg/)", "[link] ", text)
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) > limit:
        text = text[:limit - 3] + "..."
    return text


def short(key, size=4):
    key = str(key or "")
    if len(key) <= size * 2 + 1:
        return key
    return key[:size] + "\u2026" + key[-size:]


def usage():
    lines = [
        ICON + " Sign Decoder: see what a Solana transaction really does BEFORE you sign",
        "",
        "It explains each instruction in plain English and warns about wallet takeovers, durable nonce traps, "
        "token delegates, authority changes, account closes and hidden drains.",
        "",
        "How to use:",
        "\u2022 /signdecoder <base64 or base58 transaction>  (unsigned or signed)",
        "\u2022 /signdecoder <transaction signature>  or a Solscan transaction link (already-landed transactions)",
        "\u2022 Try a demo: /signdecoder demo fake-airdrop | demo wallet-takeover | demo unlimited-delegate | "
        "demo clean-jupiter",
        "",
        "Alias: /decode. Works for legacy, v0 and v1 transactions. Read-only: no wallet connect, nothing is signed "
        "or sent.",
        "Never paste a seed phrase or private key. Only ever paste the transaction itself.",
        "",
        NFA,
    ]
    return "\n".join(lines)


def demo_list():
    lines = [ICON + " Sign Decoder demos (practice transactions, not real):", ""]
    for s in SCENARIOS:
        lines.append("\u2022 /signdecoder demo %s \u2014 %s: %s" % (s["id"], s["title"], s["blurb"]))
    lines += ["", NFA]
    return "\n".join(lines)


def blocked(message):
    return "\U0001F6D1 " + message + "\n\n" + NFA


def error(message):
    return ICON + " " + message + "\n\n" + NFA


def _ix_line(ix):
    if ix.get("inner"):
        label = "Inner %s.%s" % ((ix.get("parentIndex") or 0) + 1, ix["index"] + 1)
    else:
        label = "#%d" % (ix["index"] + 1)
    risk = ix.get("risk")
    mark = "\U0001F534 " if risk == "critical" else ("\U0001F7E0 " if risk == "high" else "")
    title = clean(ix.get("title"), 80)
    explanation = ix.get("explanation") or ""
    if ix.get("kind") == "memo":
        explanation = ("On-chain note: \u201c%s\u201d. A memo cannot give you tokens by itself. Scams often hide a "
                       "drain behind a friendly memo." % clean(ix.get("fields", {}).get("memo"), 120))
    return "%s %s%s\n   %s" % (label, mark, title, clean(explanation, 260))


def _signed_sol(delta):
    s = lamports_to_sol(abs(delta))
    return ("+" if delta > 0 else "\u2212") + s


def _signed_token(change):
    delta = change["deltaAmount"]
    amt = format_token_amount(abs(delta), int(change.get("decimals") or 0), change.get("symbol"))
    return ("+" if delta > 0 else "\u2212") + amt


def render_analysis(a, simulation=None, notes=None):
    verdict = a["verdict"]
    lines = ["%s %s %s" % (ICON, VERDICT_ICON.get(verdict, ""), a["verdictTitle"])]
    if a.get("scenarioTitle"):
        lines.append("Demo: %s (practice transaction, not real)" % a["scenarioTitle"])
    src = {"raw": "pasted transaction", "signature": "landed transaction (signature lookup)",
           "scenario": "built-in demo"}.get(a.get("source"), a.get("source"))
    meta = "Type: %s \u00b7 Source: %s \u00b7 Instructions: %d" % (
        a.get("versionLabel"), src, sum(1 for ix in a["instructions"] if not ix.get("inner")))
    lines.append(meta)
    if a.get("source") == "signature":
        status = "succeeded" if a.get("success") else ("failed" if a.get("success") is False else "unknown")
        extra = "Result: %s" % status
        if a.get("feeLamports") is not None:
            extra += " \u00b7 Fee: %s" % lamports_to_sol(a["feeLamports"])
        if a.get("slot") is not None:
            extra += " \u00b7 Slot: %s" % a["slot"]
        lines.append(extra)
    lines.append("Fee payer: %s" % short(a.get("feePayer"), 6))
    lines += ["", a["kidSummary"]]

    flags = a.get("flags") or []
    if flags:
        lines += ["", "Warnings:"]
        for f in flags[:MAX_FLAGS]:
            where = ""
            if f.get("instructionIndex") is not None:
                where = " (instruction #%d)" % (f["instructionIndex"] + 1)
            lines.append("%s %s%s\n   %s" % (SEVERITY_ICON.get(f["severity"], ""), clean(f["title"], 80), where,
                                             clean(f["detail"], 260)))
        if len(flags) > MAX_FLAGS:
            lines.append("\u2026and %d more warning(s)." % (len(flags) - MAX_FLAGS))

    lines += ["", "What it does:"]
    ixs = a["instructions"]
    for ix in ixs[:MAX_IX]:
        lines.append(_ix_line(ix))
    if len(ixs) > MAX_IX:
        lines.append("\u2026and %d more instruction(s)." % (len(ixs) - MAX_IX))

    if a.get("usesAddressLookupTables"):
        lines += ["", "Uses address lookup tables: some accounts are stored in a lookup table, so their real "
                  "addresses are only known once the table is read. Double-check the addresses in your wallet."]

    v1 = a.get("v1Config")
    if v1:
        bits = []
        if v1.get("priorityFeeLamports") is not None:
            bits.append("priority fee %s" % lamports_to_sol(v1["priorityFeeLamports"]))
        if v1.get("computeUnitLimit") is not None:
            bits.append("compute unit limit %s" % v1["computeUnitLimit"])
        if bits:
            lines += ["", "v1 settings: " + ", ".join(bits)]

    sol = a.get("solChanges") or []
    tok = a.get("tokenChanges") or []
    if sol or tok:
        lines += ["", "Balance changes:"]
        for c in sol[:MAX_CHANGES]:
            lines.append("\u2022 %s: %s" % (short(c["account"], 6), _signed_sol(c["deltaLamports"])))
        for c in tok[:MAX_CHANGES]:
            lines.append("\u2022 %s: %s (mint %s)" % (short(c["account"], 6), _signed_token(c), short(c["mint"], 4)))
        if len(sol) > MAX_CHANGES or len(tok) > MAX_CHANGES:
            lines.append("\u2026more balance changes not shown.")

    if simulation is not None:
        lines.append("")
        if simulation.get("ok"):
            units = simulation.get("unitsConsumed")
            lines.append("Simulation (read-only, nothing signed): succeeded%s." % (
                " \u00b7 compute units %s" % units if units is not None else ""))
        else:
            lines.append("Simulation (read-only, nothing signed): the network returned an error: %s." %
                         clean(simulation.get("errText") or "unknown error", 120))
        hidden = simulation.get("hiddenFlags") or []
        for f in hidden[:4]:
            lines.append("%s Hidden inner instruction: %s\n   %s" % (
                SEVERITY_ICON.get(f["severity"], ""), clean(f["title"], 80), clean(f["detail"], 220)))

    for n in notes or []:
        lines += ["", clean(n, 300)]

    lines += ["", "Tip: if a site or DM rushes you to sign, stop. Real claims never need to change who owns your "
              "wallet or tokens.", NFA]
    return "\n".join(lines)
