"""Plain-English output for sol-name-check (CLI and Telegram).

Kid-simple summary on top, technical details below.
Label-safe for Telegram: no @ mentions, no links (dots in names shown as [.]), control/odd characters escaped.
Wallet addresses are shown in FULL on purpose: the lesson is to compare the whole address.
"""
import re
import unicodedata

NFA = "Educational check only. Not financial advice. Not affiliated with Costco."
LESSON = ("Lesson: a .sol name is easier to read than a long address, but a name that is one letter different "
          "can belong to someone else (even a scammer). Always check the full wallet address behind a name before you send.")
TITLE = "\U0001F50E .SOL NAME CHECK"

VIA_TEXT = {
    "registry": "the name's owner on the Solana Name Service",
    "nft": "the wallet that holds this name as an NFT right now (the name was turned into an NFT)",
    "sol_record_v2": "a SOL record the owner set, which sends payments to a different address",
    "sol_record_v1": "a legacy SOL record the owner set, which sends payments to a different address",
}


def safe_name(s):
    """Make a name safe to show: escape invisible/odd chars, defang dots, drop @."""
    out = []
    for ch in str(s or "")[:80]:
        cat = unicodedata.category(ch)
        if ch == "@":
            continue
        if ch == ".":
            out.append("[.]")
        elif ch.isascii() and (ch.isalnum() or ch in "-_"):
            out.append(ch)
        elif cat[0] in ("L", "N") and ch.isprintable():
            out.append("%s(U+%04X)" % (ch, ord(ch)))
        else:
            out.append("[U+%04X]" % ord(ch))
    return "".join(out) or "(empty)"


def _short_err(e):
    return re.sub(r"[^A-Za-z0-9 ._:,;()'\-]", "", str(e or ""))[:160]


def usage():
    return (TITLE + "\n\n"
            "See which wallet a .sol name really pays, and spot lookalike names that pay someone else.\n\n"
            "Examples:\n"
            "/solname bonfida.sol  (a name -> the wallet it pays + lookalike check)\n"
            "/solname Fw1ETanDZafof7xEULsnq9UY6o71Tpds89tNwPkWLb1v  (a wallet -> its primary .sol name)\n\n"
            "Alias: /namecheck\n\n" + NFA)


def _lookalike_lines(la, base_known=True):
    lines = []
    if not la:
        return lines
    if la.get("error"):
        lines += ["", "Lookalike check: couldn't finish it right now (Solana lookup failed). Try again shortly."]
        return lines
    diff = la.get("different") or []
    same = la.get("same") or []
    unr = la.get("unresolved") or []
    lines.append("")
    if diff:
        lines.append("\u26A0\uFE0F LOOKALIKE WARNING: %d similar name%s exist%s and pay%s a DIFFERENT wallet:"
                     % (len(diff), "" if len(diff) == 1 else "s", "s" if len(diff) == 1 else "",
                        "s" if len(diff) == 1 else ""))
        for it in diff[:8]:
            addr = it.get("address") or "(could not fully resolve)"
            lines.append("\u2022 %s[.]sol (%s) pays %s" % (safe_name(it["name"]), it["why"], addr))
        if len(diff) > 8:
            lines.append("\u2022 \u2026and %d more" % (len(diff) - 8))
        lines.append("If someone sends you one of these spellings, it is NOT the same name.")
    else:
        lines.append("\u2705 Lookalike check: none of the %d similar spellings checked is registered to a different wallet."
                     % la.get("checked", 0))
    if same:
        lines.append("Similar names that pay the SAME wallet: " + ", ".join(safe_name(i["name"]) + "[.]sol" for i in same[:6]))
    if unr:
        lines.append("Similar names that exist but could not be fully resolved: "
                     + ", ".join(safe_name(i["name"]) + "[.]sol" for i in unr[:6]))
    return lines


def render(res, technical=True):
    if not res.get("ok"):
        if res.get("status") == "error":
            return (TITLE + "\n\nCouldn't reach Solana to check that right now. Please try again shortly.\n\n" + NFA)
        if res.get("reason") == "empty":
            return usage()
        return (TITLE + "\n\nThat doesn't look like a .sol name or a Solana wallet address.\n"
                "Type a name like bonfida.sol, or paste a wallet address to see its primary .sol name.\n\n" + NFA)

    if res["kind"] == "wallet":
        lines = [TITLE + " (wallet lookup)", "Wallet: " + res["wallet"], ""]
        st = res.get("status")
        if st == "ok":
            lines.append("\U0001F3F7\uFE0F This wallet's primary .sol name is: %s[.]sol" % safe_name(res["primary"]))
            if res.get("stale"):
                lines.append("\u26A0\uFE0F But this wallet no longer owns that name, so the primary name is out of date.")
            pr = res.get("primary_resolution") or {}
            if pr.get("status") == "resolved":
                if pr.get("address") == res["wallet"]:
                    lines.append("\u2705 That name pays back to this same wallet.")
                else:
                    lines.append("Note: that name currently pays %s (not this wallet)." % pr.get("address"))
            lines += _lookalike_lines(res.get("lookalikes"))
        elif st == "no_primary":
            lines.append("This wallet has not set a primary .sol name.")
            lines.append("That is normal. Many wallets never pick one.")
        else:
            lines.append("This wallet has a primary-name setting, but the name could not be read right now.")
        lines += ["", LESSON]
        if technical and res.get("notes"):
            lines += ["", "Technical details:"] + ["- " + n for n in res["notes"]]
        lines += ["", NFA]
        return "\n".join(lines)

    name = safe_name(res["domain"]) + "[.]sol"
    lines = [TITLE, "Name: " + name, ""]
    st = res.get("status")
    if st == "not_registered":
        lines.append("\u274C %s is NOT registered. Nobody owns it, so it does not pay any wallet." % name)
        lines.append("If someone gave you this name to send money to, stop and double-check the spelling.")
    elif st == "unresolved":
        lines.append("\u26A0\uFE0F %s is registered, but it could not be fully resolved, so the wallet it pays is not shown." % name)
        lines.append("Don't send to this name until you can confirm the full wallet address another way.")
    else:
        lines.append("\u2705 %s is registered." % name)
        lines.append("It pays this wallet:")
        lines.append(res["address"])
        lines.append("Where that comes from: " + VIA_TEXT.get(res.get("via"), res.get("via") or "unknown") + ".")
        if res.get("off_curve"):
            lines.append("\u26A0\uFE0F This address is a program address (not a normal wallet). Make sure that is what you expect.")
    lines += _lookalike_lines(res.get("lookalikes"))
    lines += ["", LESSON]
    if technical:
        tech = ["- Name account: %s" % res.get("domain_key")]
        tech.append("- Registered: %s" % ("yes" if res.get("registered") else "no"))
        if res.get("registry_owner"):
            tech.append("- Registry owner: %s" % res["registry_owner"])
        if res.get("registered"):
            tech.append("- Tokenized (NFT): %s" % ("yes" if res.get("tokenized") else "no"))
            tech.append("- Resolved via: %s" % (res.get("via") or "not resolved"))
        la = res.get("lookalikes") or {}
        if la and not la.get("error"):
            tech.append("- Lookalike spellings checked on chain: %d (registered: %d)"
                        % (la.get("checked", 0), len(la.get("registered") or [])))
        for n in res.get("notes") or []:
            tech.append("- Note: " + n)
        tech.append("- Source: public Solana RPC reads of the SNS name accounts (read-only).")
        lines += ["", "Technical details:"] + tech
    lines += ["", NFA]
    return "\n".join(lines)
