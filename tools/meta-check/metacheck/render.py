"""Plain-English Telegram rendering for Name & Logo Change Check.

Plain-English verdict first (clear for a 13-year-old), technical evidence below. Label-safe: no @ mentions and
no clickable links (metadata links are shown defanged, hxxps://example[.]com). Addresses are truncated.
Information only: never a buy or sell signal."""
import time

from .demos import DEMO_BLURB, DEMO_ORDER
from .scan import clean_text, short_addr_fallback

ICON = "\U0001F3F7\uFE0F"
NFA = "NFA. Read-only check of public data. Not financial advice, and not a buy or sell signal."
SAFE = ("Read-only: it only looks at public blockchain data and the coin's public metadata file. No wallet connect, "
        "nothing is signed, and it never asks for keys or your wallet.")
LIMITS = ("How to read it: \"locked\" means nobody can change the name, symbol or metadata link stored on Solana. "
          "If that link points to a normal website (not IPFS or Arweave), whoever runs the website can still swap "
          "the logo, description or links inside the file. \"Can still be changed\" is a caution, not proof of a "
          "scam: some big legitimate coins keep editable metadata for branding. The history check only reads the "
          "latest transactions of the metadata account, so an older change can be missed. Links are checked against "
          "our local scam-site list only; we never open them.")


def short_addr(value):
    return short_addr_fallback(value)


def _when(ts):
    try:
        return time.strftime("%b %d %H:%M UTC", time.gmtime(float(ts)))
    except (TypeError, ValueError, OverflowError):
        return "?"


def usage():
    return "\n".join([
        ICON + " Name & Logo Change Check: can this coin be renamed or given a new logo or links?",
        "",
        "Paste a coin's contract address, a pool address, a $TICKER, or a DexScreener / Solscan / Pump.fun link. "
        "It checks whether anyone can still change the coin's name, logo, website or social links, who controls "
        "that, and whether the metadata was changed recently.",
        "",
        "How to use:",
        "\u2022 /metacheck <token mint / contract address>",
        "\u2022 A pool address, a $TICKER, or a DexScreener, Solscan or Pump.fun link works too",
        "\u2022 Try a demo: /metacheck demo immutable | demo mutable-dev | demo mutable-other | "
        "demo token2022-null | demo changed",
        "",
        "Alias: /namechange. " + SAFE,
        "Never paste a seed phrase or private key.",
        "",
        NFA,
    ])


def demo_list():
    lines = [ICON + " Name & Logo Change Check demos (made-up data, no network lookup)", ""]
    for d in DEMO_ORDER:
        lines.append("\u2022 /metacheck demo %s \u2014 %s" % (d, DEMO_BLURB[d]))
    lines += ["", NFA]
    return "\n".join(lines)


def blocked():
    return "\n".join([
        "\U0001F6D1 STOP. That looks like a seed phrase or private key.",
        "",
        "Name & Logo Change Check never needs it. Do not paste your seed phrase or private key anywhere, "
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
    t = str(ticker or "").replace("@", "")[:15]
    if kind == "ambiguous":
        lines = [ICON + " More than one coin uses the ticker $%s, so I can't tell which one you mean. "
                 "Send the contract address instead." % t]
        for mint, sym, _liq in options or []:
            lines.append("\u2022 %s (%s)" % (short_addr(mint), clean_text(sym, 16)))
        return "\n".join(lines) + "\n\n" + NFA
    if kind == "lookup_failed":
        return ICON + " The ticker lookup did not answer. Send the contract address instead.\n\n" + NFA
    return ICON + " I couldn't find a coin with the ticker $%s. Send the contract address instead.\n\n" % t + NFA


def _who(rep):
    rel = rep.get("controller_relation")
    ctrls = rep.get("controllers") or []
    if not ctrls:
        return "nobody"
    who = short_addr(ctrls[0])
    prog = " (a program or multisig account, not a normal wallet)" if rep.get("controller_is_program") else ""
    if rel == "creator":
        return "the creator wallet %s%s" % (who, prog)
    if rep.get("creator"):
        return "a different wallet %s%s, not the creator %s" % (who, prog, short_addr(rep.get("creator")))
    return "wallet %s%s (the creator is not recorded)" % (who, prog)


def _file_note(rep):
    st = rep.get("uri_storage")
    if st == "web":
        return ("The metadata link points to a normal website, so whoever runs that website could still swap the "
                "logo, description or links inside the file.")
    return ""


def verdict_lines(rep):
    v = rep.get("verdict")
    if v == "no_metadata":
        return ["\u26AA NO METADATA FOUND. I couldn't find a name or logo record on Solana for this coin. "
                "This is not an all-clear."]
    if v == "risky_links":
        bad = [lk for lk in rep.get("links") or [] if lk.get("blocklisted")]
        names = ", ".join(lk["shown"] for lk in bad[:3])
        return ["\U0001F534 LINKS LOOK RISKY. The coin's metadata lists a link that is on our scam / drainer site "
                "list: %s. Do not open it or connect your wallet there." % names]
    if v == "changed":
        ch = (rep.get("history") or {}).get("changes") or []
        last = ch[-1] if ch else {}
        still = "" if rep.get("locked") else " It can still be changed again."
        recent = bool(last.get("time")) and (time.time() - float(last.get("time"))) < 30 * 86400
        head = "🔴 CHANGED RECENTLY. " if recent else "🔴 CHANGED AFTER LAUNCH. "
        return [head + "The coin's name, logo or links were changed after launch "
                "(%d change%s found, latest %s).%s Check that it is still the coin you think it is."
                % (len(ch), "" if len(ch) == 1 else "s", _when(last.get("time")), still)]
    if v == "locked":
        note = _file_note(rep)
        if note:
            return ["\U0001F7E1 ON-CHAIN NAME LOCKED, BUT THE FILE CAN CHANGE. Nobody can change the name stored on "
                    "Solana. " + note]
        return ["\U0001F7E2 NAME & LOGO LOCKED. Nobody can change this coin's name, logo or links."]
    # mutable
    return ["\U0001F7E1 CAN STILL BE CHANGED. %s can still rename this coin or change its logo and links. "
            "This is a caution, not proof of a scam." % (_who(rep)[:1].upper() + _who(rep)[1:])]


def _storage_label(st):
    return {"ipfs": "IPFS (content-addressed: the file can't be swapped)",
            "arweave": "Arweave (permanent storage)",
            "web": "a normal website (the file can be edited later)",
            "none": "no metadata link", "other": "an unknown storage type"}.get(st, "?")


def render_report(rep, demo=False):
    title = ICON + " Name & Logo Change Check"
    if demo:
        title += " \u2014 DEMO (made-up data)"
    name = rep.get("name") or "?"
    lines = [title, "%s ($%s) \u00b7 %s" % (name, rep.get("symbol") or "?", short_addr(rep.get("mint"))), ""]
    lines += verdict_lines(rep)
    if rep.get("verdict") == "no_metadata":
        lines += ["", "\u2022 Token program: %s" % ("Token-2022" if rep.get("program") == "token2022" else "classic SPL Token"),
                  "", SAFE, "", NFA]
        return "\n".join(lines)
    lines += ["", "Details:"]
    lines.append("\u2022 Name on Solana: %s ($%s)" % (rep.get("name") or "?", rep.get("symbol") or "?"))
    lines.append("\u2022 Metadata standard: %s \u00b7 token program: %s" % (
        rep.get("metadata_standard") or "?", "Token-2022" if rep.get("program") == "token2022" else "classic SPL Token"))
    ua = rep.get("update_authority")
    ua_txt = "none (given up)" if ua in (None, "", "11111111111111111111111111111111") else short_addr(ua)
    if rep.get("metadata_standard") == "Metaplex":
        mut = rep.get("is_mutable")
        lines.append("\u2022 Update authority: %s \u00b7 is_mutable: %s" % (
            ua_txt, "yes" if mut is True else ("no (permanent)" if mut is False else "unknown")))
    else:
        lines.append("\u2022 Metadata update authority: %s" % ua_txt)
        if "pointer_authority" in rep:
            pa = rep.get("pointer_authority")
            lines.append("\u2022 Metadata pointer authority: %s" % (
                "none (given up)" if pa in (None, "", "11111111111111111111111111111111") else short_addr(pa)))
    if rep.get("controllers") and not rep.get("locked"):
        lines.append("\u2022 Who can change it: %s" % _who(rep))
    elif rep.get("controllers"):
        lines.append("• Update authority still listed: %s (it cannot change the metadata because it is locked)"
                     % short_addr(rep["controllers"][0]))
    if rep.get("creator"):
        srcs = sorted({s for s, a in rep.get("creators") or [] if a == rep.get("creator")})
        lines.append("\u2022 Creator: %s%s" % (short_addr(rep["creator"]), (" (per %s)" % ", ".join(srcs)) if srcs else ""))
    lines.append("\u2022 Mint authority: %s \u00b7 freeze authority: %s" % (
        "none" if not rep.get("mint_authority") else short_addr(rep["mint_authority"]),
        "none" if not rep.get("freeze_authority") else short_addr(rep["freeze_authority"])))
    if rep.get("uri"):
        lines.append("\u2022 Metadata file: %s \u00b7 stored on %s" % (
            clean_text(rep["uri"], 70).replace(".", "[.]") if "://" in rep["uri"] or "." in rep["uri"] else
            clean_text(rep["uri"], 70), _storage_label(rep.get("uri_storage"))))
    js = rep.get("json_status")
    if js == "ok":
        if rep.get("image"):
            lines.append("\u2022 Logo image: %s" % rep["image"])
        if rep.get("name_mismatch"):
            lines.append("\u2022 Note: the name inside the metadata file (%s) is different from the name on Solana."
                         % (rep.get("json_name") or "?"))
        links = rep.get("links") or []
        if links:
            lines.append("\u2022 Links listed in the metadata (shown as plain text, not opened):")
            for lk in links[:8]:
                lines.append("   - %s: %s%s" % (clean_text(lk["label"], 20), lk["shown"],
                                                " \u2014 ON THE SCAM SITE LIST" if lk.get("blocklisted") else ""))
            if not rep.get("blocklist_loaded"):
                lines.append("   - (scam-site list was not available, links not checked)")
        else:
            lines.append("\u2022 Links listed in the metadata: none")
    elif js == "failed":
        lines.append("\u2022 Links: the metadata file could not be downloaded, so links were not checked.")
    elif js in ("skipped", "not_json"):
        lines.append("\u2022 Links: the metadata file could not be read as JSON, so links were not checked.")
    h = rep.get("history")
    if isinstance(h, dict):
        if h.get("failed"):
            lines.append("\u2022 Change history: could not be read right now.")
        else:
            ch = h.get("changes") or []
            base = "\u2022 Change history: checked the last %d transactions of the metadata account" % h.get("checked", 0)
            if h.get("listed", 0) > h.get("checked", 0) or not h.get("reached_oldest"):
                base += " (older history not checked)"
            if ch:
                base += ". Changes found: " + "; ".join("%s on %s" % (c["label"], _when(c.get("time"))) for c in ch[:5])
            else:
                base += ". No metadata changes found."
            lines.append(base)
    for n in rep.get("notes") or []:
        lines.append("\u2022 Note: %s" % n)
    if rep.get("ticker"):
        lines.append("\u2022 Ticker $%s matched this coin on Jupiter." % clean_text(rep["ticker"], 15))
    if rep.get("pasted_pair"):
        lines.append("\u2022 You pasted a pool address; checked its coin %s." % short_addr(rep.get("mint")))
    src = rep.get("sources") or {}
    missing = [n for k, n in (("rugcheck", "RugCheck"), ("jupiter", "Jupiter"), ("geckoterminal", "GeckoTerminal"))
               if not src.get(k)]
    if missing and not demo:
        lines.append("\u2022 Data sources that did not answer: %s." % ", ".join(missing))
    lines += ["", LIMITS, "", SAFE, "", NFA]
    return "\n".join(lines)
