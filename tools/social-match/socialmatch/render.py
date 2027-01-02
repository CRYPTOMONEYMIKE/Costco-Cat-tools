"""Plain-English Telegram rendering for Social Links Match Check.

Plain-English verdict first (clear for a 13-year-old), the links from each place side by side below.
Label-safe: no @ mentions and no clickable links (dots in links are shown as [.]). Addresses are truncated.
Information only: links that differ can mean a copycat, a swapped account, or a project that moved.
It never says "scam"."""

from .demos import DEMO_BLURB, DEMO_ORDER
from .scan import SRC_NAMES, SRC_ORDER, clean_text, defang_link, short_addr_fallback

ICON = "\U0001F517"
NFA = "NFA. Read-only check of public data. Not financial advice, and not a buy or sell signal."
SAFE = ("Read-only: it only looks at public coin info. No wallet connect, nothing is signed, and it never asks "
        "for keys or your wallet.")
LIMITS = ("How to read it: links can differ because a coin is a copycat using someone else's name, because the "
          "listed account was swapped, or simply because the project moved or added an X community. Differing links "
          "are a reason to double-check, not proof of anything. A post link counts as the account that wrote the "
          "post. Always check the full contract address before you trust a link.")

REASON_TEXT = {
    "one_x_only": "Only one place lists an X account for this coin.",
    "x_missing_somewhere": "Some places list an X account and others list none.",
    "community_vs_profile": "One place lists an X community while another lists an X profile.",
    "website_differs": "The X account matches, but the website is different in different places.",
    "website_page_differs": "The websites are on the same site, but they point to different pages.",
    "website_missing_somewhere": "Some places list a website and others list none.",
    "extra_x_posts": "One place lists more than one X account (for example two posts), but every place shares one.",
    "source_unavailable": "One of Jupiter or DexScreener did not answer, so not every place could be compared.",
}


def short_addr(value):
    return short_addr_fallback(value)


def usage():
    return "\n".join([
        ICON + " Social Links Match Check: do this coin's social links match everywhere?",
        "",
        "Paste a coin's contract address, a pool address, a $TICKER, or a DexScreener / Solscan / Pump.fun link. "
        "It compares the X account and website saved on the coin itself (on-chain) with the ones Jupiter and "
        "DexScreener show, and tells you if they point to different accounts.",
        "",
        "How to use:",
        "\u2022 /socialmatch <token mint / contract address>",
        "\u2022 A pool address, a $TICKER, or a DexScreener, Solscan or Pump.fun link works too",
        "\u2022 Try a demo: /socialmatch demo match | demo mismatch | demo community | demo no-socials | "
        "demo post-link | demo metadata-unreachable",
        "",
        "Alias: /linkmatch. " + SAFE,
        "Never paste a seed phrase or private key.",
        "",
        NFA,
    ])


def demo_list():
    lines = [ICON + " Social Links Match Check demos (made-up data, no network lookup)", ""]
    for d in DEMO_ORDER:
        lines.append("\u2022 /socialmatch demo %s \u2014 %s" % (d, DEMO_BLURB[d]))
    lines += ["", NFA]
    return "\n".join(lines)


def blocked():
    return "\n".join([
        "\U0001F6D1 STOP. That looks like a seed phrase or private key.",
        "",
        "Social Links Match Check never needs it. Do not paste your seed phrase or private key anywhere, "
        "including here. If you already pasted it somewhere else, treat that wallet as stolen: move your funds "
        "to a brand-new wallet on a clean device.",
        "",
        "Send only a coin's contract address, a pool address, or a DexScreener / Solscan / Pump.fun link.",
    ])


def invalid(message):
    return ICON + " " + message + "\n\n" + NFA


def error(message):
    return message + "\n\n" + NFA


def not_token(addr, kind):
    labels = {"wallet": "a wallet", "program": "a program", "missing": "an address that is not on Solana",
              "pool_unresolved": "a pool whose coin I could not find", "quote": "a stablecoin, not a coin to check"}
    labels["token" + "_account"] = "a token account"
    what = labels.get(kind, "not a coin")
    return (ICON + " %s looks like %s, not a coin. Send the coin's token mint (contract address), a pool address, "
            "or a DexScreener / Solscan / Pump.fun link.\n\n" % (short_addr(addr), what) + NFA)


def ticker_problem(ticker, kind, options=None):
    t = clean_text(ticker, 15)
    if kind == "ambiguous":
        lines = [ICON + " More than one coin uses the ticker $%s, so I can't tell which one you mean. "
                 "Send the contract address instead." % t]
        for mint, sym, _liq in options or []:
            lines.append("\u2022 %s (%s)" % (short_addr(mint), clean_text(sym, 16)))
        return "\n".join(lines) + "\n\n" + NFA
    if kind == "lookup_failed":
        return ICON + " The ticker lookup did not answer. Send the contract address instead.\n\n" + NFA
    return ICON + " I couldn't find a coin with the ticker $%s. Send the contract address instead.\n\n" % t + NFA


def _coin(rep):
    sym = rep.get("symbol")
    name = rep.get("name")
    if sym and name and name.lower() != sym.lower():
        return "%s (%s)" % (clean_text(name, 40), clean_text(sym, 16))
    return clean_text(sym or name or "", 40) or short_addr(rep.get("mint"))


def _names(keys):
    names = [SRC_NAMES[k] for k in keys or []]
    names = [n[0].upper() + n[1:] if i == 0 else n for i, n in enumerate(names)]
    if len(names) <= 1:
        return "".join(names)
    return ", ".join(names[:-1]) + " and " + names[-1]


def _handles(keys):
    return ", ".join("x[.]com/" + k[2:] for k in keys)


def verdict_lines(rep):
    v = rep.get("verdict")
    coin = _coin(rep)
    reasons = rep.get("reasons") or []
    lines = []
    if v == "match":
        if rep.get("website_only"):
            lines.append("\U0001F7E2 SOCIAL LINKS MATCH. The places that list a website for %s all show the same "
                         "website. No X account is listed anywhere." % coin)
        else:
            lines.append("\U0001F7E2 SOCIAL LINKS MATCH. The coin, Jupiter and DexScreener all point to the same "
                         "X account%s for %s." % (" and website" if rep.get("web_listed_by") else "", coin))
        lines.append("That is a good sign, but matching links alone do not make a coin safe.")
    elif v == "mismatch":
        if "community_differ" in reasons:
            lines.append("\U0001F534 SOCIAL LINKS DO NOT MATCH. Different places show different X communities "
                         "for %s." % coin)
        else:
            lines.append("\U0001F534 SOCIAL LINKS DO NOT MATCH. Different places show different X accounts for %s."
                         % coin)
        if rep.get("x_accounts"):
            lines.append("Accounts seen: %s." % _handles(rep["x_accounts"]))
        lines.append("Make sure you follow the real one, and check the full contract address.")
    elif v == "partial":
        lines.append("\U0001F7E1 SOME LINKS ARE MISSING OR DIFFERENT IN A SMALL WAY for %s." % coin)
        for r in reasons:
            txt = REASON_TEXT.get(r)
            if not txt:
                continue
            if r == "x_missing_somewhere" and rep.get("x_missing_in"):
                txt = "%s %s no X account, while other places do." % (
                    _names(rep["x_missing_in"]), "lists" if len(rep["x_missing_in"]) == 1 else "list")
            if r == "website_missing_somewhere" and rep.get("web_missing_in"):
                txt = "%s %s no website, while other places do." % (
                    _names(rep["web_missing_in"]), "lists" if len(rep["web_missing_in"]) == 1 else "list")
            if r == "source_unavailable" and rep.get("unavailable"):
                txt = "%s did not answer, so not every place could be compared." % _names(rep["unavailable"])
            lines.append("\u2022 " + txt)
        lines.append("Check the full contract address before you trust a link.")
    elif v == "stock":
        lines.append("\U0001F7E1 STOCK OR WRAPPED TOKEN. %s looks like a stock token or wrapped asset. These carry "
                     "the issuer's links, so links that differ here are not a warning sign by themselves." % coin)
    elif v == "no_socials":
        lines.append("\U0001F7E1 NO SOCIAL LINKS FOUND. Neither the coin itself, Jupiter nor DexScreener lists an "
                     "X account or website for %s." % coin)
        lines.append("With no official links listed, be extra careful with links people share in chats.")
    else:
        if rep.get("unknown_reason") == "sources":
            lines.append("\u26AA COULD NOT CHECK. Jupiter and DexScreener did not answer for %s right now." % coin)
        else:
            lines.append("\u26AA COULD NOT CHECK. I couldn't read the metadata file saved on %s, so I can't see "
                         "the links the coin itself carries." % coin)
        lines.append("No match result is given when data is missing. Try again in a minute.")
    return lines


def _side(rep, key):
    read = (rep.get("source_read") or {}).get(key)
    name = SRC_NAMES[key]
    if not read:
        if key == "onchain":
            st = rep.get("json_status")
            why = "metadata file could not be read" if st in ("failed", "not_json") else "could not be read"
            return "\u2022 %s: %s" % (name, why)
        return "\u2022 %s: did not answer" % name
    links = (rep.get("links_by_source") or {}).get(key) or {}
    xs = [defang_link(c) for c in links.get("x", [])]
    ws = [defang_link(c) for c in links.get("web", [])]
    tg = [defang_link(c) for c in links.get("tg", [])]
    parts = ["X: " + (", ".join(xs) if xs else "none listed"),
             "website: " + (", ".join(ws) if ws else "none listed")]
    if tg:
        parts.append("Telegram: " + ", ".join(tg))
    extra = ""
    if key == "onchain":
        if not rep.get("metadata_found"):
            extra = " (no on-chain metadata account)"
        elif rep.get("json_status") == "no_uri":
            extra = " (metadata has no file link)"
    return "\u2022 %s%s: %s" % (name, extra, "; ".join(parts))


def render_report(rep, demo=False):
    lines = []
    if demo:
        lines += ["DEMO (made-up data, no network lookup)", ""]
    lines.append(ICON + " Social Links Match Check: " + _coin(rep))
    lines.append("")
    lines += verdict_lines(rep)
    lines += ["", "Links side by side (plain text, not clickable):"]
    for key in SRC_ORDER:
        line = _side(rep, key)
        if key == "geckoterminal":
            line = line.replace("\u2022 GeckoTerminal", "\u2022 GeckoTerminal (cross-check)", 1)
        lines.append(line)
    lines += ["", "Details:"]
    lines.append("\u2022 Coin: %s" % short_addr(rep.get("mint")))
    if rep.get("metadata_standard"):
        lines.append("\u2022 On-chain metadata: %s%s" % (rep["metadata_standard"],
                                                     ", file stored on " + rep["uri_storage"]
                                                     if rep.get("uri_storage") not in (None, "none") else ""))
    if rep.get("main_pair"):
        lines.append("\u2022 DexScreener main pair: %s (%s)" % (short_addr(rep["main_pair"]),
                                                             rep.get("main_dex") or "?"))
    posts = []
    for key in SRC_ORDER:
        for c in ((rep.get("links_by_source") or {}).get(key) or {}).get("x", []):
            if c["kind"] == "x_post" and key not in posts:
                posts.append(key)
    if posts:
        lines.append("\u2022 %s links to an X post, not a profile. The post counts as the account that wrote it."
                     % _names(posts))
    if rep.get("ticker"):
        lines.append("\u2022 Ticker $%s matched this coin on Jupiter." % clean_text(rep["ticker"], 15))
    if rep.get("pasted_pair"):
        lines.append("\u2022 You pasted a pool address; checked its coin %s." % short_addr(rep.get("mint")))
    lines += ["", LIMITS, "", SAFE, "", NFA]
    return "\n".join(lines)
