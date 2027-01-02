"""Risk flags and verdicts (port of web lib/risk.ts, plus Telegram hardening flags)."""
import re

VERDICT_TITLES = {
    "stop": "STOP \u2014 DRAINER / TAKEOVER RISK",
    "caution": "CAUTION \u2014 HIGH-RISK PERMISSION",
    "standard": "LOOKS STANDARD \u2014 VERIFY AMOUNTS",
}


def _flag(fid, severity, title, detail, index=None):
    f = {"id": fid, "severity": severity, "title": title, "detail": detail}
    if index is not None:
        f["instructionIndex"] = index
    return f


def analyze_risk(instructions, v1_config, extra_flags=None):
    flags = []
    for ix in instructions:
        suffix = "%s-%s" % (ix["index"], "inner" if ix.get("inner") else "top")
        kind = ix["kind"]
        if kind in ("system.assign", "system.assignWithSeed"):
            flags.append(_flag("assign-" + suffix, "critical", "Wallet ownership takeover", ix["explanation"], ix["index"]))
        if kind == "system.authorizeNonce":
            flags.append(_flag("nonce-" + suffix, "critical", "Durable nonce trap", ix["explanation"], ix["index"]))
        if kind == "token.setAuthority":
            flags.append(_flag("setauth-" + suffix, "critical", "Token account or mint takeover", ix["explanation"],
                               ix["index"]))
        if kind in ("token.approve", "token.approveChecked"):
            flags.append(_flag("approve-" + suffix, "high",
                               "Unlimited token delegate" if ix["fields"].get("unlimited") == "yes"
                               else "Token delegate approval", ix["explanation"], ix["index"]))
        if kind == "token.closeAccount":
            flags.append(_flag("close-" + suffix, "high", "Token account close", ix["explanation"], ix["index"]))
        if kind in ("stake.authorize", "stake.withdraw"):
            flags.append(_flag("stake-" + suffix, "high", ix["title"], ix["explanation"], ix["index"]))
        if kind == "compute.unitPrice" and ix["risk"] == "high":
            flags.append(_flag("fee-%s" % ix["index"], "high", "Extreme priority fee", ix["explanation"], ix["index"]))
        if kind == "token.burn":
            flags.append(_flag("burn-%s" % ix["index"], "high", "Token burn", ix["explanation"], ix["index"]))

    memo_ix = next((ix for ix in instructions if ix["kind"] == "memo"), None)
    memo = ((memo_ix or {}).get("fields", {}).get("memo") or "").lower()
    looks_like_claim = re.search(r"\b(claim|airdrop|reward|free mint)\b", memo) is not None
    has_transfer = any(ix["kind"] in ("system.transfer", "token.transfer", "token.transferChecked")
                       for ix in instructions)
    if looks_like_claim and (has_transfer or any(f["severity"] == "critical" for f in flags)):
        flags.append(_flag("claim-disguise",
                           "critical" if any(f["severity"] == "critical" for f in flags) else "high",
                           "Friendly claim memo with hidden movement",
                           "The memo talks about a claim or airdrop, but the transaction also moves funds or changes "
                           "permissions. Real claims do not need to take over your wallet."))

    if v1_config and v1_config.get("priorityFeeLamports") is not None and v1_config["priorityFeeLamports"] >= 10_000_000:
        flags.append(_flag("v1-priority", "high", "Extreme v1 priority fee",
                           "This v1 transaction sets a priority fee of %d lamports." % v1_config["priorityFeeLamports"]))

    for f in extra_flags or []:
        flags.append(f)

    critical = [f for f in flags if f["severity"] == "critical"]
    high = [f for f in flags if f["severity"] == "high"]
    verdict = "stop" if critical else ("caution" if high else "standard")
    n = len(instructions)
    plural_ix = "" if n == 1 else "s"
    if verdict == "stop":
        kid = "Do not sign this. It can empty your wallet or give someone else control of your accounts."
        tech = "%d critical takeover or drain flag%s found across %d instruction%s." % (
            len(critical), "" if len(critical) == 1 else "s", n, plural_ix)
    elif verdict == "caution":
        kid = ("This asks for a powerful permission or a risky action. Only sign if you trust the app and you "
               "understand every amount.")
        tech = "%d high-risk permission or fee flag%s found. No wallet-takeover instruction was decoded." % (
            len(high), "" if len(high) == 1 else "s")
    else:
        kid = "This looks like a normal transaction. Still check the amounts, the token, and the addresses before you sign."
        tech = ("No takeover, delegate, close-account, or extreme-fee flags were decoded in %d instruction%s." %
                (n, plural_ix))
    return {"verdict": verdict, "flags": flags, "kidSummary": kid, "technicalSummary": tech}
