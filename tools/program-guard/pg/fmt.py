"""Plain-English Telegram/CLI output for Program Guard.

Kid-simple verdict on top, technical details below (the web app's "Technical Forensics" panel).
Label-safe: no @ mentions, no links. Addresses are public on-chain IDs and are shown in full so members can compare.
Timestamps are 'YYYY-MM-DD HH:MM:SS UTC' (Kepler #2 v1 polish #3: no duplicated 'Z UTC').
"""
from datetime import datetime, timezone

from .classify import loader_label
from .guard import KNOWN_PROGRAMS

NFA = "Educational check only. Not financial advice. Not affiliated with Costco."
TITLE = "\U0001F6E1\uFE0F PROGRAM GUARD: who can change this app?"

ICON = {"immutable": "\u2705", "upgradeable-program": "\U0001F535", "upgradeable-wallet": "\u26A0\uFE0F",
        "not-program": "\u2753", "not-found": "\u2753", "rpc-unavailable": "\u2753",
        "invalid-input": "\u2753", "secret-blocked": "\U0001F6AB"}

AUTHORITY_KIND = {"single-wallet": "single wallet (on-curve)",
                  "off-curve-pda": "off-curve PDA (no private key)",
                  "recognized-squads-v4": "Squads v4 account",
                  "recognized-squads-v3": "Squads v3 account",
                  "recognized-spl-governance": "SPL Governance account",
                  "program-controlled": "owned by an on-chain program"}


def format_utc(unix_seconds):
    return datetime.fromtimestamp(int(unix_seconds), tz=timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


def usage():
    lines = [TITLE, "",
             "Type /program then a Solana Program ID to see if the app's code is frozen forever, or who can still "
             "change it (one wallet, or a multisig / program admin).", "",
             "Examples:",
             "  /program SQDS4ep65T869zMMBKyuUq6aD6EgTu8psMjkvj52pCf",
             "  /program Squads v4",
             "",
             "Known programs you can type by name:"]
    for name, pid, blurb in KNOWN_PROGRAMS:
        lines.append("  %s: %s (%s)" % (name, pid, blurb))
    lines += ["", "Aliases: /programguard, /pguard. A Solscan account link works too.",
              "Public Program ID only. Never paste a seed phrase or private key.",
              "Read-only. No wallet connect.", "", NFA]
    return "\n".join(lines)


def render(res):
    v = res.get("verdict")
    icon = ICON.get(v, "\u2753")
    if not res.get("ok"):
        if v == "invalid-input" and res.get("usage"):
            return usage()
        return "\n".join([TITLE, "", icon + " " + res["title"], "", res["kidSummary"], "", NFA])

    lines = [TITLE, "", icon + " " + res["title"], "", res["kidSummary"]]
    if res.get("programLabel"):
        lines += ["", "Checked: " + res["programLabel"]]
    lines += ["", "Details:", "  Program ID: %s" % res.get("programId")]
    if v in ("immutable", "upgradeable-program", "upgradeable-wallet", "not-program"):
        if res.get("bpfLoader"):
            kind = res.get("loaderKind")
            lines.append("  Loader: %s" % (loader_label(kind, res["bpfLoader"]) if kind else res["bpfLoader"]))
    if res.get("programData"):
        lines.append("  ProgramData account: %s" % res["programData"])
    if res.get("upgradeAuthority"):
        lines.append("  Upgrade authority: %s" % res["upgradeAuthority"])
        a = res.get("authority") or {}
        if a.get("kind"):
            lines.append("  Authority type: %s" % AUTHORITY_KIND.get(a["kind"], a["kind"]))
        if a.get("ownerProgram"):
            lines.append("  Authority owner program: %s" % a["ownerProgram"])
    elif v == "immutable" and res.get("programData"):
        lines.append("  Upgrade authority: none (removed)")
    if res.get("lastUpgradedSlot") is not None:
        lines.append("  Last upgraded slot: %s" % res["lastUpgradedSlot"])
        if res.get("lastUpgradedUnix"):
            lines.append("  Last upgraded: %s" % format_utc(res["lastUpgradedUnix"]))
        else:
            lines.append("  Last upgraded: public RPC nodes no longer store the clock time for this older slot. "
                         "The slot number is still exact.")
    lines += ["", "Read-only check of public on-chain data. No wallet connect.", "", NFA]
    text = "\n".join(lines)
    return text if len(text) <= 4000 else text[:3900] + "\n...\n" + NFA
