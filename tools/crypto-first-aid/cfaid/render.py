"""Plain-English Telegram rendering for Crypto First-Aid.

Triage content comes from the ported web plans (triage.get_triage_plan) for Solana, Ethereum and Base. Arbitrum, BSC
and Polygon reuse the Ethereum plan with the chain name and native coin swapped. "fake-support" is a Telegram-only
plan built from the web kit's own rules (never share a seed, nobody in DMs can reverse a transaction).

Label-safe: sites are named without links, no @ mentions."""
import re

from .copy import ANTI_RECOVERY_BANNER
from .triage import get_triage_plan

ICON = "\U0001F691"
NFA = "NFA. Read-only research aid. Not financial advice."

CHAINS = {
    "solana": {"label": "Solana", "family": "solana", "coin": "SOL", "base": "solana"},
    "ethereum": {"label": "Ethereum", "family": "evm", "coin": "ETH", "base": "ethereum"},
    "base": {"label": "Base", "family": "evm", "coin": "ETH", "base": "base"},
    "arbitrum": {"label": "Arbitrum", "family": "evm", "coin": "ETH", "base": "ethereum"},
    "bsc": {"label": "BSC", "family": "evm", "coin": "BNB", "base": "ethereum"},
    "polygon": {"label": "Polygon", "family": "evm", "coin": "POL", "base": "ethereum"},
}
CHAIN_ALIASES = {
    "sol": "solana", "solana": "solana", "phantom": "solana", "solflare": "solana",
    "eth": "ethereum", "ethereum": "ethereum", "mainnet": "ethereum",
    "base": "base", "arbitrum": "arbitrum", "arb": "arbitrum",
    "bsc": "bsc", "bnb": "bsc", "bnbchain": "bsc", "binance": "bsc",
    "polygon": "polygon", "matic": "polygon", "pol": "polygon",
}
EVM_WORDS = {"evm", "eth-chain"}

INCIDENTS = ("seed", "signed", "clicked", "draining", "support")
INCIDENT_ALIASES = {
    "seed-leaked": "seed", "seed": "seed", "leaked": "seed", "seedphrase": "seed", "seed-phrase": "seed",
    "private-key": "seed", "key-leaked": "seed", "phrase": "seed",
    "bad-sign": "signed", "signed": "signed", "badsign": "signed", "bad-signature": "signed", "sign": "signed",
    "approval": "signed", "permit": "signed",
    "approval-drainer": "clicked", "connected": "clicked", "connect": "clicked", "clicked": "clicked",
    "drainer": "clicked", "fake-site": "clicked", "link": "clicked", "drainer-site": "clicked",
    "draining": "draining", "drained": "draining", "leaving": "draining", "stolen": "draining",
    "fake-support": "support", "support": "support", "recovery-scam": "support", "fake-help": "support",
    "dm": "support", "recovery": "support",
}
INCIDENT_SHORT = {
    "seed": "seed phrase / private key leaked",
    "signed": "signed a bad transaction or approval",
    "clicked": "clicked a scam link / connected to a drainer",
    "draining": "funds leaving right now",
    "support": "fake support / recovery scam",
}
INCIDENT_BUTTON = {
    "seed": "\U0001F511 Seed leaked",
    "signed": "\u270D\uFE0F Signed something bad",
    "clicked": "\U0001F517 Connected to a drainer",
    "draining": "\U0001F6A8 Funds leaving now",
    "support": "\U0001F3AD Fake support",
}
WEB_INCIDENT = {"seed": "seed", "signed": "signed", "clicked": "clicked", "draining": "draining"}

PLAIN = {
    "seed": "Someone else may know your secret words or key. That means they can control this wallet. "
            "The old wallet cannot be made safe again, so the fix is a brand-new wallet.",
    "signed": "You approved something you did not mean to. It may let a stranger move your tokens, now or later. "
              "Stop signing, then cancel the permission.",
    "clicked": "You opened a scam site or connected your wallet to it. It may have asked for a permission that lets "
               "it take your tokens. Disconnect it and cancel any permission you do not recognise.",
    "draining": "Money is leaving your wallet. Save what is left first, then cut off whatever is taking it.",
    "support": "Someone pretending to be support or a recovery helper is trying to get your secret words or get you "
               "to sign. Real support never needs your seed phrase.",
}


def _swap_chain(text, chain):
    info = CHAINS[chain]
    if info["base"] != "ethereum" or chain == "ethereum":
        return text
    label = info["label"]
    text = text.replace("On Ethereum, open revoke.cash", "On %s, open revoke.cash (switch the network to %s)"
                        % (label, label))
    text = text.replace("Ethereum", label)
    if info["coin"] != "ETH":
        text = re.sub(r"\bETH\b", info["coin"], text)
    return text


def support_plan(chain):
    info = CHAINS[chain]
    if info["family"] == "solana":
        cut = {"id": "f4", "title": "Disconnect dApps and revoke delegates",
               "detail": ("In Phantom or Solflare, open Connected Apps and disconnect every site you do not fully "
                          "trust. Then revoke token delegates so a leftover approval cannot keep moving funds.")}
    else:
        where = info["label"]
        cut = {"id": "f4", "title": "Revoke malicious approvals on revoke.cash",
               "detail": ("On %s, open revoke.cash%s with this wallet and revoke token, NFT, and Permit2 allowances "
                          "you do not recognize. Use only the official site. This kit never connects a wallet for you."
                          % (where, "" if chain == "ethereum" else " (switch the network to %s)" % where))}
    steps = [
        {"id": "f1", "title": "Stop talking to them",
         "detail": ("Do not reply, click their links, install anything, or share your screen. Block and report the "
                    "account. Real support never contacts you first in DMs.")},
        {"id": "f2", "title": "Never share your seed phrase or private key",
         "detail": ("No real support, admin, or recovery service will ever ask for it. If you already typed it "
                    "anywhere, treat the wallet as fully compromised and use /firstaid seed-leaked.")},
        {"id": "f3", "title": "Do not sign anything they send",
         "detail": ("A \"verification\", \"sync\", \"refund\" or \"cancel\" request is usually the theft itself. "
                    "Check any transaction first with /signdecoder.")},
        cut,
        {"id": "f5", "title": "Move remaining assets to a brand-new wallet if anything was shared or signed",
         "detail": ("Create a new wallet on a clean device with a new seed. NEVER reuse a compromised seed, and never "
                    "import the old seed into the new wallet.")},
        {"id": "f6", "title": "Save evidence, then report",
         "detail": ("Save screenshots, usernames, transaction hashes, and the site URL for an exchange ticket, "
                    "Chainabuse, IC3, or police. Never paste a seed phrase or private key.")},
        {"id": "f7", "title": "Ignore paid recovery offers",
         "detail": ("Nobody in DMs can reverse a blockchain transaction. Anyone offering paid recovery, a \"sync\", "
                    "or a refund after you share a seed is running a second scam.")},
    ]
    return {"chain": chain, "incident": "support",
            "headline": "%s: fake support or recovery scam" % info["label"],
            "urgency": "Stop contact first. Then check whether anything was shared or signed.",
            "steps": steps}


def plan_for(chain, incident):
    if incident == "support":
        return support_plan(chain)
    base = get_triage_plan(CHAINS[chain]["base"], WEB_INCIDENT[incident])
    plan = {"chain": chain, "incident": incident, "headline": _swap_chain(base["headline"], chain),
            "urgency": base["urgency"], "steps": []}
    for st in base["steps"]:
        s = dict(st)
        s["title"] = _swap_chain(s["title"], chain)
        s["detail"] = _swap_chain(s["detail"], chain).replace("into this page", "into this chat")
        if chain != "solana" and s["detail"].startswith("Copy transaction hashes"):
            s["detail"] = s["detail"].replace("into the incident log below", "into a private note")
        if chain == "solana" and "incident log below" in s["detail"]:
            s["detail"] = s["detail"].replace("into the incident log below", "into a private note")
        plan["steps"].append(s)
    return plan


def _clean(text):
    text = re.sub(r"@[A-Za-z0-9_]+", "", str(text))
    text = re.sub(r"https?://\S+", "", text)
    return text


def tools_lines(chain, incident):
    fam = CHAINS[chain]["family"] if chain else None
    lines = ["\U0001F6E0\uFE0F Check with our free tools (public info only, never your seed):"]
    if fam == "solana" or fam is None:
        lines.append("\u2022 /walletradar <public wallet> \u2014 leftover token delegates")
        lines.append("\u2022 /nonceguard <public wallet> \u2014 wallet takeover / durable nonce trap")
        lines.append("\u2022 /signdecoder <transaction> \u2014 what a transaction really does")
    if fam == "evm" or fam is None:
        lines.append("\u2022 /walletradar <0x public wallet> \u2014 risky token approvals")
        lines.append("\u2022 /approvals <0x public wallet> \u2014 approval list")
    if fam == "evm":
        lines.append("\u2022 /sweeper <0x public wallet> \u2014 sweeper bot check")
    elif fam == "solana":
        lines.append("\u2022 /sweeper <public wallet> \u2014 sweeper bot check")
    return lines


SCAM_WARNING = ("\U0001F6A8 Recovery-scam warning: people watch for hacked wallets and DM \"help\". Nobody in DMs can "
                "reverse a blockchain transaction. Costco Cat admins never DM first and never ask for your seed "
                "phrase. Ignore anyone who does.")

NEVER_SHARE_LINE = ("\U0001F512 Never paste your seed phrase or private key here or anywhere else. Public wallet "
               "addresses are fine.")


def render_plan(chain, incident, demo=False):
    plan = plan_for(chain, incident)
    label = CHAINS[chain]["label"]
    lines = []
    head = "%s Crypto First-Aid: %s — %s" % (ICON, label, INCIDENT_SHORT[incident])
    if demo:
        head = ICON + " DEMO (practice) · Crypto First-Aid: %s — %s" % (label, INCIDENT_SHORT[incident])
    lines.append(head)
    lines.append("")
    lines.append("In plain English: " + PLAIN[incident])
    lines.append("")
    lines.append("Do this, in order:")
    for i, st in enumerate(plan["steps"], 1):
        lines.append("%d. %s" % (i, st["title"]))
    lines.append("")
    lines.append("Details:")
    lines.append(plan["urgency"])
    for i, st in enumerate(plan["steps"], 1):
        lines.append("%d. %s: %s" % (i, st["title"], st["detail"]))
    lines.append("")
    lines += tools_lines(chain, incident)
    lines.append("")
    lines.append(SCAM_WARNING)
    lines.append(NEVER_SHARE_LINE)
    lines.append("")
    lines.append("Other cases: /firstaid \u00b7 " + NFA)
    return _clean("\n".join(lines))


def render_family(family):
    if family == "solana":
        title = "Solana"
        chains = ["solana"]
    else:
        title = "EVM (Ethereum, Base, Arbitrum, BSC, Polygon)"
        chains = ["ethereum", "base", "arbitrum", "bsc", "polygon"]
    lines = [ICON + " Crypto First-Aid: %s" % title, "",
             "What happened? Pick one:",
             "\u2022 /firstaid %s seed-leaked \u2014 seed phrase or private key leaked" % chains[0],
             "\u2022 /firstaid %s bad-sign \u2014 signed a bad transaction or approval" % chains[0],
             "\u2022 /firstaid %s approval-drainer \u2014 clicked a scam link / connected to a drainer" % chains[0],
             "\u2022 /firstaid %s draining \u2014 funds leaving right now" % chains[0],
             "\u2022 /firstaid %s fake-support \u2014 fake support / recovery scam" % chains[0],
             ""]
    if family == "evm":
        lines.append("Other EVM chains: swap ethereum for base, arbitrum, bsc or polygon.")
        lines.append("")
    lines += tools_lines(chains[0], None)
    lines += ["", SCAM_WARNING, NEVER_SHARE_LINE, "", NFA]
    return _clean("\n".join(lines))


def render_incident_pick_chain(incident):
    lines = [ICON + " Crypto First-Aid: %s" % INCIDENT_SHORT[incident], "",
             "In plain English: " + PLAIN[incident], "",
             "Which chain? Pick one:"]
    for c in ("solana", "ethereum", "base", "arbitrum", "bsc", "polygon"):
        lines.append("\u2022 /firstaid %s %s" % (c, incident_word(incident)))
    lines += ["", SCAM_WARNING, NEVER_SHARE_LINE, "", NFA]
    return _clean("\n".join(lines))


def incident_word(incident):
    return {"seed": "seed-leaked", "signed": "bad-sign", "clicked": "approval-drainer", "draining": "draining",
            "support": "fake-support"}[incident]


def usage():
    lines = [ICON + " Crypto First-Aid: what to do right after a wallet hack or scam", "",
             "Pick what happened:",
             "\u2022 /firstaid seed-leaked \u2014 you typed or shared your seed phrase / private key",
             "\u2022 /firstaid bad-sign \u2014 you signed a bad transaction or approval",
             "\u2022 /firstaid approval-drainer \u2014 you clicked a scam link or connected to a drainer",
             "\u2022 /firstaid draining \u2014 funds are leaving your wallet right now",
             "\u2022 /firstaid fake-support \u2014 someone posing as support or a recovery helper contacted you",
             "",
             "Add your chain for exact steps: /firstaid solana seed-leaked \u00b7 /firstaid base bad-sign",
             "Chains: solana \u00b7 ethereum \u00b7 base \u00b7 arbitrum \u00b7 bsc \u00b7 polygon (or /firstaid evm)",
             "Alias: /hacked \u00b7 Practice: /firstaid demo",
             "",
             SCAM_WARNING,
             NEVER_SHARE_LINE,
             "",
             NFA]
    return "\n".join(lines)


def demo_list():
    lines = [ICON + " Crypto First-Aid demos (practice):", "",
             "\u2022 /firstaid demo seed-leaked \u2014 Solana seed phrase leaked",
             "\u2022 /firstaid demo bad-sign \u2014 Ethereum bad signature",
             "\u2022 /firstaid demo approval-drainer \u2014 Base drainer connect",
             "\u2022 /firstaid demo draining \u2014 Solana funds leaving now",
             "\u2022 /firstaid demo fake-support \u2014 fake support scam",
             "", SCAM_WARNING,
             "", NFA]
    return "\n".join(lines)


DEMO_DEFAULT = {"seed": "solana", "signed": "ethereum", "clicked": "base", "draining": "solana", "support": "ethereum"}


def blocked():
    return "\n".join([
        "\U0001F6D1 STOP: that looked like a seed phrase or private key.",
        "",
        "It was NOT saved, checked or repeated, and your message was deleted if the bot has permission.",
        "If those words or that key belong to a wallet, treat that wallet as compromised:",
        "1. Do not type them anywhere again.",
        "2. Make a brand-new wallet on a clean device.",
        "3. Move what is left to the new wallet's PUBLIC address.",
        "Then type /firstaid seed-leaked for the full steps.",
        "",
        SCAM_WARNING,
        "",
        NFA,
    ])


def unknown():
    return ("\U0001F914 I didn't recognise that option. Your text was not repeated.\n\n" + usage())


def parse(rest):
    """Return dict: kind in usage|demo|demo_list|plan|family|incident|unknown, plus chain/incident/family."""
    words = [w for w in re.split(r"[\s,]+", (rest or "").strip().lower()) if w]
    words = [w.strip(".!?") for w in words]
    if not words:
        return {"kind": "usage"}
    demo = False
    if words[0] == "demo":
        demo = True
        words = words[1:]
        if not words:
            return {"kind": "demo_list"}
    chain = None
    incident = None
    family = None
    for w in words:
        if w in EVM_WORDS:
            family = "evm"
        elif w in CHAIN_ALIASES:
            chain = CHAIN_ALIASES[w]
        elif w in INCIDENT_ALIASES:
            incident = INCIDENT_ALIASES[w]
        else:
            return {"kind": "unknown"}
    if demo:
        incident = incident or "seed"
        chain = chain or (None if family != "evm" else "ethereum") or DEMO_DEFAULT[incident]
        if family == "solana":
            chain = "solana"
        return {"kind": "plan", "chain": chain, "incident": incident, "demo": True}
    if chain and incident:
        return {"kind": "plan", "chain": chain, "incident": incident, "demo": False}
    if chain:
        return {"kind": "family", "family": CHAINS[chain]["family"], "chain": chain}
    if family and incident:
        return {"kind": "plan", "chain": "solana" if family == "solana" else "ethereum", "incident": incident,
                "demo": False}
    if family:
        return {"kind": "family", "family": family, "chain": None}
    if incident:
        return {"kind": "incident", "incident": incident}
    return {"kind": "unknown"}


def build(rest):
    p = parse(rest)
    k = p["kind"]
    if k == "usage":
        return usage(), p
    if k == "demo_list":
        return demo_list(), p
    if k == "plan":
        return render_plan(p["chain"], p["incident"], p.get("demo")), p
    if k == "family":
        if p.get("chain"):
            # specific chain: same family menu, but commands point at that chain
            text = render_family(p["family"])
            if p["family"] == "evm" and p["chain"] != "ethereum":
                text = text.replace("/firstaid ethereum ", "/firstaid %s " % p["chain"])
            return text, p
        return render_family(p["family"]), p
    if k == "incident":
        return render_incident_pick_chain(p["incident"]), p
    return unknown(), p


__all__ = ["build", "parse", "usage", "blocked", "ANTI_RECOVERY_BANNER"]
