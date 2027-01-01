"""Plain-English, label-safe output for lend-health (CLI and Telegram)."""
import math
import unicodedata

from . import mathx as M
from .health import correlated_explainer

NFA = "Educational check only. Not financial advice. Not affiliated with Costco."
TITLE = "\U0001F3E6 LEND HEALTH CHECK (Jupiter Lend)"
PRIVACY = "Read-only: only a PUBLIC wallet address is used. Never share your seed phrase or private key with anyone."
LESSON = ("Lesson: borrowing against crypto can force-sell your coins in a crash. "
          "Looping (borrowing and re-depositing) makes liquidation come faster.")
BAND_ICON = {"safe": "\U0001F7E2", "watch": "\U0001F7E1", "danger": "\U0001F7E0", "liquidatable": "\U0001F6A8"}
OVERALL_LABEL = {"safe": "Safe Cushion", "watch": "Watch Closely", "danger": "Danger Zone",
                 "liquidatable": "Liquidatable / Liquidated"}
MAX_POSITIONS = 6


def safe_text(s, limit=40):
    out = []
    for ch in str(s or "")[:limit]:
        cat = unicodedata.category(ch)
        if ch == "@":
            continue
        if ch == ".":
            out.append("[.]")
        elif ch.isascii() and (ch.isalnum() or ch in "-_$ ()'/&+"):
            out.append(ch)
        elif cat[0] in ("L", "N") and ch.isprintable():
            out.append("%s(U+%04X)" % (ch, ord(ch)))
        elif ch.isspace():
            out.append(" ")
        else:
            out.append("[U+%04X]" % ord(ch))
    return " ".join("".join(out).split()) or "?"


def usage():
    return "\n".join([
        TITLE, "",
        "How close is a wallet to being liquidated on Jupiter Lend?",
        "Type: /lendhealth <public wallet address>",
        "Example: /lendhealth HQYw7QyYPgx89KpQCPQpMqxacJbMfyyekx6hcTLsR91T",
        "Alias: /liquidation", "",
        "It shows each loan's health (green / yellow / orange / red), the liquidation price, "
        "how far the price can fall before liquidation, the penalty, and a what-if table.", "",
        PRIVACY, "", NFA])


def _bar(h):
    band = h["verdict"]["band"]
    if band == "liquidatable":
        fill = 1
    else:
        lt = h["liquidation_threshold_pct"]
        used = (h["ltv_pct"] / lt) if lt > 0 and math.isfinite(h["ltv_pct"]) else 1.0
        fill = int(round(max(0.0, min(1.0, used)) * 10))
    return BAND_ICON[band] + " [" + "#" * fill + "-" * (10 - fill) + "]"


def _position_lines(h, idx, total):
    col, debt = safe_text(h["collateral_symbol"]), safe_text(h["debt_symbol"])
    band = h["verdict"]["band"]
    head = "%s%s %s collateral / %s loan (vault %s): %s" % (
        ("%d. " % idx) if total > 1 else "", _bar(h), col, debt, safe_text(h["vault"].get("id"), 10), h["verdict"]["label"])
    lines = [head, h["summary"].replace(h["collateral_symbol"], col).replace(h["debt_symbol"], debt)
             if (col != h["collateral_symbol"] or debt != h["debt_symbol"]) else h["summary"]]
    if h["correlated"]:
        lines.append(correlated_explainer(col, debt))
    if band == "liquidatable":
        dist = h["verdict"]["label"]
    else:
        dist = M.format_pct(max(0.0, h["drop_buffer"] * 100))
    if h["correlated"]:
        liq = ("n/a" if h["liquidation_oracle"] is None else
               "%s %s per %s" % (M.format_amount(h["liquidation_oracle"], 6), debt, col))
        liq_label = "Liquidation ratio"
    else:
        liq = "n/a" if h["liquidation_price_usd"] is None else M.format_usd(h["liquidation_price_usd"])
        liq_label = "Liquidation price"
    lines.append("Loan vs collateral %s | Distance to liquidation %s | %s %s | Penalty %s | Max borrow line %s" % (
        M.format_pct(h["ltv_pct"]), dist, liq_label, liq, M.format_pct(h["liquidation_penalty_pct"]),
        M.format_pct(h["collateral_factor_pct"])))
    what = "ratio" if h["correlated"] else col
    parts = []
    for row in h["stress"]:
        parts.append("%s down %s -> loan %s of collateral (%s)" % (
            what, M.format_pct(row["drop_pct"], 0), M.format_pct(row["projected_ltv_pct"]),
            "LIQUIDATED" if row["crosses"] else "still ok"))
    lines.append("What if: " + "; ".join(parts))
    return lines


def render(res):
    status = res.get("status")
    if status == "usage":
        return usage()
    if status == "bad_input":
        return "\n".join([TITLE, "", res["reason"], "", "Type /lendhealth <public wallet address>", "", PRIVACY, "", NFA])
    if status == "upstream_error":
        return "\n".join([TITLE, "", "Couldn't read Jupiter Lend right now. Please try again shortly.", "", NFA])
    lines = [TITLE, "", "Wallet %s" % res["wallet"], "as of %s" % res["as_of"], ""]
    if status == "no_borrows":
        lines += [res["empty_message"] + ".",
                  "That means this wallet has no open Jupiter Lend loan, so there is nothing to be liquidated there. "
                  "(Loans on other lenders like Kamino are not checked yet.)", "", LESSON, "", NFA]
        return "\n".join(lines)
    overall = res.get("overall")
    hs = res["positions"]
    if overall:
        lines.append("%s Overall: %s (%d loan%s)" % (BAND_ICON[overall], OVERALL_LABEL[overall], len(hs), "" if len(hs) == 1 else "s"))
        lines.append("")
    for i, h in enumerate(hs[:MAX_POSITIONS], 1):
        lines += _position_lines(h, i, len(hs))
        lines.append("")
    if len(hs) > MAX_POSITIONS:
        lines += ["...and %d more loan(s) not shown." % (len(hs) - MAX_POSITIONS), ""]
    lines += [LESSON, "", PRIVACY, "", NFA]
    text = "\n".join(lines)
    return text[:4000] if len(text) > 4096 else text
