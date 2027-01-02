"""Telegram / CLI text rendering for Stake Check. Label-safe: no @ mentions, no links."""
from datetime import datetime, timezone

from .lookup import MAX_WALLET_STAKES_SHOWN

NFA = "Read-only educational staking health check. Not financial advice."
ICON = {"healthy": "\u2705", "caution": "\u26A0\uFE0F", "action": "\U0001F6A8", "unavailable": "\u2753"}
HEAD = "\U0001FA7A Stake Check"


def fmt_sol(lamports, digits=4):
    try:
        sol = int(lamports) / 1_000_000_000
    except (TypeError, ValueError):
        return "?"
    text = "{:,.{d}f}".format(sol, d=digits)
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    if "." not in text:
        text += ".00"
    elif len(text.split(".")[1]) == 1:
        text += "0"
    return text + " SOL"


def fmt_usd(lamports, sol_usd):
    if sol_usd is None:
        return ""
    try:
        return " (~$%s)" % "{:,.2f}".format(int(lamports) / 1_000_000_000 * sol_usd)
    except (TypeError, ValueError):
        return ""


def short(addr, size=4):
    if not isinstance(addr, str):
        return "?"
    return addr if len(addr) <= size * 2 + 1 else "%s\u2026%s" % (addr[:size], addr[-size:])


def fmt_time(ts):
    try:
        ts = int(ts)
    except (TypeError, ValueError):
        return "None"
    if ts <= 0:
        return "None"
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def _pct(commission):
    try:
        return str(int(commission)) if float(commission).is_integer() else str(commission)
    except (TypeError, ValueError):
        return "?"


def usage():
    return "\n".join([
        HEAD + ": SOL Stake & Validator Health Check",
        "",
        "Type /stake then a PUBLIC address:",
        "\u2022 your wallet address \u2014 lists your native stake accounts and checks each one",
        "\u2022 a stake account address \u2014 state, staked SOL, validator, authorities, lockup",
        "\u2022 a validator vote account \u2014 commission, delinquent status, stake share",
        "",
        "Optional: /stake wallet <address> or /stake validator <vote account>. Alias: /stakecheck",
        "Where to find a stake account: in Phantom or Solflare open your stake (Native Stakes / Staking tab), or "
        "paste your wallet into Solscan and open the Stake Accounts tab.",
        "",
        "Public addresses only. Never paste your seed phrase or private key anywhere, including here.",
        NFA,
    ])


def _validator_lines(v, historical=False):
    lines = []
    label = "Validator (historical)" if historical else "Validator"
    lines.append("%s vote account: %s" % (label, v.get("votePubkey")))
    status = "DELINQUENT (not voting)" if v.get("delinquent") else "voting"
    lines.append("Commission: %s%% \u00b7 Status: %s" % (_pct(v.get("commission")), status))
    if v.get("activatedStakeShare") is not None:
        rank = ""
        if v.get("rank"):
            rank = " \u00b7 rank #%s of %s" % (v["rank"], v.get("validatorCount"))
        lines.append("Activated stake: %s (%.2f%% of network)%s" % (
            fmt_sol(v.get("activatedStakeLamports"), 0), v["activatedStakeShare"] * 100, rank))
    else:
        lines.append("Activated stake: %s" % fmt_sol(v.get("activatedStakeLamports"), 0))
    credits = v.get("epochCredits") or []
    if credits and not historical:
        recent = credits[-3:]
        lines.append("Recent epoch credits: " + ", ".join("epoch %s: +%s" % (c["epoch"], "{:,}".format(int(c["earned"])))
                                                         for c in recent))
    return lines


def _stake_block(r, numbered=None):
    v = r["verdict"]
    head = "%s %s: %s" % (ICON.get(v["level"], ""), v["title"], r["stakeState"])
    if numbered is not None:
        head = "%d) " % numbered + head
    lines = [head, "Stake account: %s" % r["address"]]
    lines.append("Balance: %s%s \u00b7 Delegated: %s" % (
        fmt_sol(r["accountLamports"]), fmt_usd(r["accountLamports"], r.get("solUsd")), fmt_sol(r["stakedLamports"])))
    if r.get("validator"):
        lines.extend(_validator_lines(r["validator"], historical=r["stakeState"] in ("Inactive", "Uninitialized")))
    elif r.get("votePubkey"):
        lines.append("Validator vote account: %s (not in the live validator list)" % r["votePubkey"])
    if r.get("staker") or r.get("withdrawer"):
        same = r.get("authoritiesMatch")
        lines.append("Stake authority: %s" % (r.get("staker") or "?"))
        lines.append("Withdraw authority: %s%s" % (r.get("withdrawer") or "?",
                                                  "" if same is None else (" (same)" if same else " (DIFFERENT)")))
    lk = r.get("lockup")
    if lk and (lk.get("active") or lk.get("epoch") or lk.get("unixTimestamp")):
        lines.append("Lockup: %s \u00b7 epoch %s \u00b7 until %s \u00b7 custodian %s" % (
            "ACTIVE" if lk.get("active") else "expired", lk.get("epoch"), fmt_time(lk.get("unixTimestamp")),
            short(lk.get("custodian"))))
    lines.append(v["summary"])
    for reason in v["reasons"]:
        lines.append("\u2022 " + reason)
    return lines


def _fix_steps():
    return [
        "",
        "How to move stake off a bad validator:",
        "1. In Phantom or Solflare, open the stake account and choose Unstake / Deactivate.",
        "2. Wait for the epoch to finish (usually about 2 to 3 days) until it shows Inactive.",
        "3. Withdraw the SOL, or stake again with a validator that has a fair commission and is voting.",
    ]


def render(res):
    kind = res.get("kind")
    if kind == "usage":
        return usage()
    if kind in ("secret-blocked", "invalid"):
        return HEAD + "\n\n" + res.get("reason", "") + "\n\n" + NFA
    if kind == "rpc-unavailable":
        v = res["verdict"]
        return "\n".join([HEAD, "", "\u2753 " + v["title"], v["summary"]] + ["\u2022 " + x for x in v["reasons"]]
                          + ["", NFA])
    if kind in ("missing", "other"):
        v = res["verdict"]
        return "\n".join([HEAD, "", "Address: %s" % res["address"], "%s %s" % (ICON["caution"], v["title"]),
                           v["summary"]] + ["\u2022 " + x for x in v["reasons"]] + ["", NFA])
    if kind == "wallet":
        v = res["verdict"]
        lines = [HEAD, "", "Wallet: %s" % res["address"], "%s %s" % (ICON["caution"], v["title"])]
        if res.get("stakeListUnavailable"):
            lines.append("This is a regular wallet address. Its native stake accounts could not be listed right now "
                         "(the public servers that allow that lookup did not answer).")
            lines.append("\u2022 Paste the stake account address itself, or try /stake wallet <address> again in a minute.")
        else:
            lines.append("This is a regular wallet address, and no native stake accounts were found where it is the "
                         "stake or withdraw authority.")
            lines.extend("\u2022 " + x for x in v["reasons"])
        lines.extend(["", "Liquid staking tokens (JitoSOL, mSOL...) are not native stake accounts. Use /lst for those.",
                      "", NFA])
        return "\n".join(lines)
    if kind == "stake":
        lines = [HEAD + " \u00b7 epoch %s" % res["currentEpoch"], ""]
        lines.extend(_stake_block(res))
        if res["verdict"]["level"] == "action" and res["stakeState"] not in ("Inactive",):
            lines.extend(_fix_steps())
        lines.extend(["", NFA])
        return "\n".join(lines)
    if kind == "validator":
        v = res["validator"]
        vd = res["verdict"]
        lines = [HEAD + " \u00b7 Validator \u00b7 epoch %s" % res["currentEpoch"], ""]
        lines.append("%s %s" % (ICON.get(vd["level"], ""), vd["title"]))
        if res.get("matchedIdentity"):
            lines.append("You pasted the validator identity (node) address %s. Showing its vote account."
                         % res["matchedIdentity"])
        lines.extend(_validator_lines(v))
        lines.append("Identity (node): %s" % v.get("nodePubkey"))
        lines.append(vd["summary"])
        lines.extend("\u2022 " + x for x in vd["reasons"])
        lines.extend(res.get("concentration") or [])
        lines.extend(["", NFA])
        return "\n".join(lines)
    if kind == "wallet-stakes":
        stakes = res["stakes"]
        total_lamports = sum(s["accountLamports"] for s in stakes)
        lines = [HEAD + " \u00b7 Wallet \u00b7 epoch %s" % res["currentEpoch"], "",
                 "Wallet: %s" % res["address"],
                 "Found %d native stake account%s holding %s%s." % (
                     len(stakes), "" if len(stakes) == 1 else "s", fmt_sol(total_lamports),
                     fmt_usd(total_lamports, res.get("solUsd")))]
        counts = {}
        for s in stakes:
            counts[s["verdict"]["title"]] = counts.get(s["verdict"]["title"], 0) + 1
        lines.append("Summary: " + ", ".join("%d %s" % (n, t) for t, n in counts.items()))
        for i, s in enumerate(stakes[:MAX_WALLET_STAKES_SHOWN]):
            lines.append("")
            lines.extend(_stake_block(s, numbered=i + 1))
        if len(stakes) > MAX_WALLET_STAKES_SHOWN:
            lines.append("")
            lines.append("Showing the %d that need the most attention. Check any other stake account with "
                         "/stake <stake account>." % MAX_WALLET_STAKES_SHOWN)
        if any(s["verdict"]["level"] == "action" for s in stakes):
            lines.extend(_fix_steps())
        lines.extend(["", NFA])
        return "\n".join(lines)
    return HEAD + "\n\nCouldn't run Stake Check right now. Please try again shortly.\n\n" + NFA
