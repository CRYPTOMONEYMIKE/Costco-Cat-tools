"""Plain-English output for stock-check (CLI and Telegram).

Kid-simple summary on top, technical details below.
Label-safe for Telegram: no @ mentions, no links, dots shown as [.], odd/invisible characters shown as [U+XXXX].
Mint addresses are shown in full so people can compare the exact token.
Avoids words that trip the group's moderation filters.
"""
import re
import unicodedata

NFA = "Educational check only. Not financial advice. Not affiliated with Costco."
TITLE = "\U0001F4C8 TOKENIZED STOCK CHECK"
LESSON = ("Lesson: lots of tokens copy a tokenized stock's ticker and even its name. "
          "The ticker can be copied, the mint address cannot. Compare the full mint with the real one before buying.")
ISSUER_NOTE = ("Note: a real issuer token can keep mint, freeze, pause or permanent-delegate controls on purpose, "
               "so the issuer can back it with real shares and follow the rules. On the verified token that is expected.")


def safe_text(s, limit=60):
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
    txt = re.sub(r"(?i)www", "w_ww", txt)
    return txt


# Token names are chosen by anyone, so hide crude names before posting in the group.
_CRUDE = re.compile(r"(?i)(slut|\banal\b|footjob|porn|\bsex|nude|hentai|\bdick|\bcock|\bpussy|\bfuck|\bshit|\bbitch|"
                    r"nigga|nigger|\bcum\b|boob|penis|vagina|whore)")


def safe_name(s, limit=40):
    if _CRUDE.search(str(s or "")):
        return "[name hidden]"
    return safe_text(s, limit)


def big(n):
    if n is None:
        return "unknown"
    for div, suf in ((1e9, "B"), (1e6, "M"), (1e3, "K")):
        if abs(n) >= div:
            return "$%.1f%s" % (n / div, suf)
    return "$%.0f" % n


def price(p):
    if p is None:
        return "no price"
    return "$%.2f" % p if p >= 0.01 else "$%.8f" % p


def usage():
    return "\n".join([
        TITLE, "",
        "Is this tokenized stock the real one? \U0001F50E",
        "Type a ticker or paste a token mint:",
        "  /stock TSLAx      see the real Tesla xStock mint and the copies using its ticker",
        "  /stock NVDAx      same for NVIDIA",
        "  /stock <mint>     check one exact token",
        "",
        "Tickers like TSLA also work (it also checks TSLAx). Alias: /stockcheck",
        "", NFA])


def _tok_line(s, idx=None):
    bits = []
    if s.get("liquidity") is not None:
        bits.append("liquidity " + big(s["liquidity"]))
    if s.get("holders") is not None:
        bits.append("%s holders" % format(s["holders"], ","))
    if s.get("price") is not None:
        bits.append(price(s["price"]))
    head = ("%d. " % idx) if idx else ""
    odd = "  \u26A0\uFE0F odd/hidden characters in ticker" if s.get("odd_symbol") else ""
    return ["%s%s (%s)%s" % (head, safe_text(s.get("symbol"), 24), safe_name(s.get("name"), 40), odd),
            "   mint: %s" % s.get("mint")] + (["   " + " \u00B7 ".join(bits)] if bits else [])


def render_ticker(res, technical=True):
    q = safe_text(res["query"], 24)
    lines = [TITLE, "", "Search: %s" % q, ""]
    v, copies = res["verified"], res["copies"]
    if res["unavailable"] and not v:
        lines += ["\u2753 Couldn't check right now: the public token list did not answer. Please try again in a minute."]
        return "\n".join(lines + ["", NFA])
    if v:
        lines.append("\u2705 REAL issuer token%s:" % ("s" if len(v) > 1 else ""))
        for s in v:
            lines += _tok_line(s)
            if s.get("from_list"):
                lines.append("   (from the saved known-issuer list)")
    else:
        lines.append("\u2753 No verified issuer token found for %s." % q)
        if len(res.get("searched") or []) > 1:
            lines.append("   (also searched %s)" % safe_text(res["searched"][1], 24))
    lines.append("")
    if copies:
        lines.append("\U0001F6A8 %d other token%s use%s the same ticker but %s NOT verified:" % (
            len(copies), "s" if len(copies) != 1 else "", "" if len(copies) != 1 else "s",
            "are" if len(copies) != 1 else "is"))
        for i, s in enumerate(copies[:8], 1):
            lines += _tok_line(s, i)
        if len(copies) > 8:
            lines.append("   ...and %d more." % (len(copies) - 8))
        lines.append("")
        lines.append("\U0001F449 Only trust the real mint above. A copy can have the same name and ticker.")
    elif not res["unavailable"]:
        lines.append("\u2705 No unverified copies with this exact ticker showed up in the search results.")
    if res.get("similar"):
        lines += ["", "Other verified stock tokens with similar tickers:"]
        for s in res["similar"][:4]:
            lines.append("  \u2022 %s (%s): %s" % (safe_text(s["symbol"], 24), safe_text(s["name"], 40), s["mint"]))
    if res.get("note"):
        lines += ["", "\u2139\uFE0F " + res["note"]]
    if res["unavailable"]:
        lines += ["", "\u2139\uFE0F Live search was unavailable, so copies could not be listed."]
    lines += ["", LESSON]
    if technical and v:
        lines += ["", ISSUER_NOTE]
    lines += ["", NFA]
    return "\n".join(lines)


CONTROL_LABELS = [
    ("mint_authority", "Mint authority (can create more tokens)"),
    ("freeze_authority", "Freeze authority (can freeze holders)"),
    ("permanent_delegate", "Permanent delegate (can move/burn tokens)"),
]


def _control_lines(c):
    out = ["Token program: %s" % {"spl-token": "SPL Token", "token-2022": "Token-2022"}.get(c["program"], "unknown")]
    for key, label in CONTROL_LABELS:
        out.append("%s: %s" % (label, "ON" if c.get(key) else "off"))
    if c.get("pausable"):
        out.append("Pausable: yes%s" % (" (PAUSED right now)" if c.get("paused") else ""))
    if c.get("transfer_hook"):
        out.append("Transfer hook: yes%s" % (" (program set)" if c.get("transfer_hook_program") else " (no program set)"))
    if c.get("has_transfer_fee"):
        bps = c.get("transfer_fee_bps")
        out.append("Transfer fee: %s" % ("%s bps" % bps if bps is not None else "configured"))
    if c.get("default_account_state"):
        out.append("Default account state: %s" % safe_text(c["default_account_state"], 20))
    if c.get("scaled_ui"):
        out.append("Scaled UI amount (share splits/dividends style): yes")
    if c.get("confidential"):
        out.append("Confidential transfers extension: yes")
    if c.get("metadata_name") or c.get("metadata_symbol"):
        out.append("On-chain name: %s (%s)" % (safe_name(c.get("metadata_name"), 40), safe_text(c.get("metadata_symbol"), 24)))
    return out


def render_mint(res, technical=True):
    v = res["verdict"]
    lines = [TITLE, "", "Mint: %s" % res["mint"]]
    if res.get("symbol") or res.get("name"):
        lines.append("Token: %s (%s)" % (safe_text(res.get("symbol"), 24), safe_name(res.get("name"), 40)))
    lines.append("")
    head = {
        "verified": "\u2705 REAL: this is a verified tokenized-stock issuer token.",
        "copy": "\U0001F6A8 NOT THE REAL ONE: this token copies a tokenized-stock ticker or name and is not verified.",
        "not_stock": "\u2139\uFE0F This token is not a verified tokenized-stock issuer token.",
        "could_not_verify": "\u2753 Couldn't verify this mint right now. Please try again in a minute.",
        "not_found": "\u2753 No token mint was found at that address.",
        "not_mint": "\u2753 That address is not a token mint.",
    }.get(v, "\u2753 Couldn't verify.")
    lines += [head, res["reason"], ""]
    if v == "copy":
        if res.get("real"):
            lines.append("\u2705 The real issuer token with this ticker:")
            for s in res["real"][:3]:
                lines.append("   %s (%s): %s" % (safe_text(s["symbol"], 24), safe_text(s["name"], 40), s["mint"]))
        else:
            lines.append("\U0001F449 Run /stock %s to see the real issuer mint." % safe_text(
                re.sub(r"[^A-Za-z0-9]", "", res.get("symbol") or "")[:20] or "TSLAx", 20))
        lines.append("")
    t = res.get("jup_hit")
    if t:
        bits = []
        if t.get("liquidity") is not None:
            bits.append("liquidity " + big(t["liquidity"]))
        if t.get("holders") is not None:
            bits.append("%s holders" % format(t["holders"], ","))
        if t.get("price") is not None:
            bits.append(price(t["price"]))
        if bits:
            lines += ["Market: " + " \u00B7 ".join(bits), ""]
    c = res.get("controls")
    if technical and c:
        lines.append("On-chain controls:")
        lines += ["  \u2022 " + x for x in _control_lines(c)]
        lines.append("")
        if v == "verified":
            lines.append(ISSUER_NOTE)
        elif v == "copy" and res.get("issuer_style_controls"):
            lines.append("This unverified copy also has issuer-style controls switched on, so its creator can still "
                         "change the rules after you buy.")
        elif v == "copy":
            lines.append("Even with mint and freeze off, a copied ticker is not the real tokenized stock.")
        lines.append("")
    elif technical and res.get("rpc_unavailable"):
        lines += ["On-chain controls: couldn't read the mint account right now.", ""]
    lines += [LESSON, "", NFA]
    return "\n".join(lines)


def render(res, technical=True):
    if res.get("kind") == "error":
        if res.get("reason") == "usage":
            return usage()
        return "\n".join([TITLE, "", "\u26A0\uFE0F " + res["reason"], "", NFA])
    if res.get("kind") == "mint":
        return render_mint(res, technical)
    return render_ticker(res, technical)
