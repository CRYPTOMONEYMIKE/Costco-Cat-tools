"""Plain-English output for honest-bags (CLI and Telegram).

Kid-simple summary on top, coin-by-coin details below.
Label-safe for Telegram: no @ mentions, no links, dots shown as [.], odd/invisible characters shown as [U+XXXX].
Token symbols and names are chosen by anyone, so they are cleaned and crude names are hidden.
"""
import re
import unicodedata

NFA = "Educational check only. Not financial advice. Not affiliated with Costco."
TITLE = "\U0001F392 HONEST BAGS"
WALLET_READ_ERROR = "Couldn't read this wallet right now, try again"
MAX_ROWS = 12

_CRUDE = re.compile(r"(?i)(slut|\banal\b|footjob|porn|\bsex|nude|hentai|\bdick|\bcock|\bpussy|\bfuck|\bshit|\bbitch|"
                    r"nigga|nigger|\bcum\b|boob|penis|vagina|whore)")

LABEL_ICON = {"Cash": "\U0001F4B5", "Easy Exit": "\u2705", "Costly Exit": "\u26A0\uFE0F", "Trapped": "\U0001F6A8",
              "Quote failed": "\u2753", "Unpriced": "\u2753"}


def safe_text(s, limit=24):
    out = []
    for ch in str(s or "")[:limit]:
        cat = unicodedata.category(ch)
        if ch == "@":
            continue
        if ch == ".":
            out.append("[.]")
        elif ch.isascii() and (ch.isalnum() or ch in "-_$ ()'/&+"):
            out.append(ch)
        elif ch.isspace():
            out.append(" ")
        elif cat[0] in ("L", "N") and ch.isprintable():
            out.append("%s(U+%04X)" % (ch, ord(ch)))
        else:
            out.append("[U+%04X]" % ord(ch))
    txt = " ".join("".join(out).split()) or "?"
    txt = re.sub(r"(?i)http", "h_ttp", txt)
    return re.sub(r"(?i)www", "w_ww", txt)


def safe_symbol(h):
    sym = h.get("symbol") or ""
    if _CRUDE.search(str(sym)) or _CRUDE.search(str(h.get("name") or "")):
        return "[name hidden]"
    return safe_text(sym, 16)


def money(v):
    if v is None:
        return "?"
    a = abs(v)
    if a >= 1_000_000:
        return "$%.2fM" % (v / 1_000_000)
    if a >= 10_000:
        return "$%s" % format(round(v), ",")
    if a >= 1:
        return "$%s" % format(round(v, 2), ",.2f")
    if a == 0:
        return "$0.00"
    if a >= 0.01:
        return "$%.2f" % v
    return "$%.4f" % v


def short(addr):
    addr = str(addr or "")
    return addr[:4] + "..." + addr[-4:] if len(addr) > 12 else addr


def usage():
    return "\n".join([
        TITLE, "",
        "Your wallet says $X on paper. How much could you really walk away with if you sold? \U0001F50E",
        "Type /bags and paste a PUBLIC wallet address:",
        "  /bags <public wallet>",
        "",
        "You get: paper value vs real exit value (after liquidity and price impact), the gap, and a label for",
        "each coin: Cash, Easy Exit (under 3%), Costly Exit (3-15%), or Trapped (over 15% or no sell route).",
        "",
        "Aliases: /honestbags, /realvalue. A Solscan wallet link works too.",
        "Read-only. Never paste a seed phrase or private key anywhere.",
        "", NFA])


def _row(h):
    icon = LABEL_ICON.get(h["label"], "")
    sym = safe_symbol(h)
    if h["label"] == "Cash":
        return "%s %s: %s (cash)" % (icon, sym, money(h["paperUsd"]))
    if h["label"] in ("Quote failed",):
        return "%s %s: paper %s, sell quote did not come back (not $0)" % (icon, sym, money(h["paperUsd"]))
    if h["quoteState"] == "no_route":
        return "%s %s: paper %s, exit $0.00 (no sell route) - Trapped" % (icon, sym, money(h["paperUsd"]))
    loss = ""
    if h["paperUsd"] and h["exitUsd"] is not None and h["paperUsd"] > 0:
        pct = (h["paperUsd"] - h["exitUsd"]) / h["paperUsd"] * 100
        if pct >= 0.5:
            loss = ", %.0f%% less" % pct
    return "%s %s: paper %s, exit %s%s - %s" % (icon, sym, money(h["paperUsd"]), money(h["exitUsd"]), loss,
                                                h["label"])


def render(res):
    st = res.get("status")
    if st == "bad_input":
        if res.get("usage"):
            return usage()
        return "\n".join([TITLE, "", "\u26A0\uFE0F " + res["reason"], "", NFA])
    if st == "read_error":
        return "\n".join([TITLE, "", "\u2753 %s." % WALLET_READ_ERROR,
                          "This does NOT mean the wallet is empty. Nothing was counted as $0.", "", NFA])
    if st == "price_error":
        return "\n".join([TITLE, "", "\u2753 Could not load the SOL price right now, try again.", "", NFA])
    s = res["summary"]
    lines = [TITLE, "", "Wallet: %s" % short(res["wallet"]), ""]
    lines.append("\U0001F4C4 Paper value: %s" % money(s["paperUsd"]))
    if s["incomplete"]:
        lines.append("\U0001F4B0 Real exit value: %s counted so far (not final)" % money(s["exitUsd"]))
        lines.append("\U0001F4C9 Gap: not final yet")
    else:
        lines.append("\U0001F4B0 Real exit value: %s" % money(s["exitUsd"]))
        if s["gapPct"] is not None:
            g = s["gapUsd"]
            if g < -0.005:
                lines.append("\U0001F4C8 Exit quotes came back %s above paper (prices moved or paper price is stale)"
                             % money(-g))
            else:
                lines.append("\U0001F4C9 Gap: %s (%.1f%% less than paper)" % (money(max(g, 0)), max(s["gapPct"], 0)))
    lines += ["", "\U0001F449 " + s["takeaway"], ""]
    rows = res["holdings"]
    if rows:
        lines.append("Coins (biggest paper value first):")
        for h in rows[:MAX_ROWS]:
            lines.append("  " + _row(h))
        if len(rows) > MAX_ROWS:
            rest = rows[MAX_ROWS:]
            lines.append("  ...and %d more coin%s (paper %s)." % (
                len(rest), "s" if len(rest) != 1 else "", money(sum((h["paperUsd"] or 0) for h in rest))))
    junk = res.get("junk") or []
    if junk:
        lines += ["", "Hidden tiny or unpriced coins: %d (under $0.50 each or no price, left out of the totals)."
                  % len(junk)]
    notes = []
    if s["failedQuoteCount"]:
        notes.append("%d sell quote%s failed or got rate-limited. A failed quote is not $0." % (
            s["failedQuoteCount"], "s" if s["failedQuoteCount"] != 1 else ""))
    if s["top40Capped"]:
        notes.append("This wallet has more than 40 priced coins, so only the 40 biggest were quoted.")
    if s["noRouteCount"]:
        notes.append("%d coin%s ha%s no sell route right now (counted as $0 exit, labelled Trapped)." % (
            s["noRouteCount"], "s" if s["noRouteCount"] != 1 else "", "ve" if s["noRouteCount"] != 1 else "s"))
    if notes:
        lines += [""] + ["\u2139\uFE0F " + n for n in notes]
    lines += ["", "Labels: Cash = SOL/USDC/USDT. Easy Exit = under 3% lost to price impact. Costly Exit = 3-15%. "
              "Trapped = over 15%, dead pool, or no sell route.",
              "Exit value = live Jupiter sell quotes into SOL, right now. Real fills can differ.",
              "Read-only check of a public address. No wallet connect.", "", NFA]
    text = "\n".join(lines)
    if len(text) > 4000:
        text = text[:3900].rsplit("\n", 1)[0] + "\n...\n" + NFA
    return text
