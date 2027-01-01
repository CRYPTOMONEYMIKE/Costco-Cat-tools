"""Port of lib/poison.ts (Poison Radar web app)."""
from .addresses import is_dust_amount, is_solana_address, lookalike_match, shorten_address


def _unique_addresses(transfers):
    seen = set()
    ordered = []
    for t in transfers:
        cp = t.get("counterparty")
        if not cp or cp in seen:
            continue
        seen.add(cp)
        ordered.append(cp)
    return ordered


def find_spoof_pairs(transfers):
    real_transfers = [t for t in transfers if not t.get("dust")]
    dust_transfers = [t for t in transfers if t.get("dust")]
    real_addresses = _unique_addresses(real_transfers)
    dust_addresses = _unique_addresses(dust_transfers)
    pairs = []
    used_spoofs = set()

    for spoof in dust_addresses:
        if spoof in used_spoofs:
            continue
        if spoof in real_addresses:
            continue
        best = None
        for real in real_addresses:
            match = lookalike_match(real, spoof)
            if not match:
                continue
            candidate = {
                "realAddress": real,
                "spoofAddress": spoof,
                "match": match,
                "dustTransfers": [t for t in dust_transfers if t.get("counterparty") == spoof],
                "realTransfers": [t for t in real_transfers if t.get("counterparty") == real],
            }
            if best is None or (match["prefixLength"] + match["suffixLength"]
                                > best["match"]["prefixLength"] + best["match"]["suffixLength"]):
                best = candidate
        if best:
            used_spoofs.add(spoof)
            pairs.append(best)
    return pairs


def find_dust_floods(transfers):
    groups = {}
    for t in transfers:
        if not t.get("dust"):
            continue
        groups.setdefault(t.get("counterparty"), []).append(t)
    floods = [{"sender": sender, "count": len(lst), "transfers": lst} for sender, lst in groups.items()]
    floods.sort(key=lambda f: -f["count"])
    return floods


def _plural(n, one, many):
    return one if n == 1 else many


def headline_for(verdict, spoof_count, dust_ping_count):
    if verdict == "HIGH RISK":
        return ("Found %d spoofed lookalike %s hiding in your recent transaction history \u2014 do NOT copy addresses "
                "from your wallet history" % (spoof_count, _plural(spoof_count, "address", "addresses")))
    if verdict == "CAUTION":
        return ("Found %d tiny dust %s in this wallet history. No lookalike spoof matched a real counterparty, but do "
                "not copy unknown addresses from history." % (dust_ping_count, _plural(dust_ping_count, "ping", "pings")))
    return ("No spoofed lookalike addresses found in the scanned history. Still compare every character before you "
            "send \u2014 never copy a destination from wallet history alone.")


def technical_lines(report):
    n = report["scannedCount"]
    lines = [
        "Scanned %d recent %s for dust (< 0.001 SOL or < 0.01 USDC) and lookalike counterparties."
        % (n, _plural(n, "transfer", "transfers")),
        "A lookalike shares at least 3 leading and 3 trailing characters with a real higher-value counterparty from "
        "the same wallet.",
    ]
    if len(report["spoofPairs"]) > 0:
        for pair in report["spoofPairs"]:
            lines.append("Spoof %s mimics real counterparty %s (%d leading + %d trailing characters match; the middle "
                         "does not)." % (shorten_address(pair["spoofAddress"], 6),
                                         shorten_address(pair["realAddress"], 6),
                                         pair["match"]["prefixLength"], pair["match"]["suffixLength"]))
    else:
        lines.append("No dust counterparty shared matching ends with a real higher-value counterparty.")
    d = report["dustPingCount"]
    if d > 0:
        s = len(report["dustFloods"])
        lines.append("%d dust %s from %d %s were treated as spam or bait."
                     % (d, _plural(d, "transfer", "transfers"), s, _plural(s, "sender", "senders")))
    else:
        lines.append("No zero-value or sub-cent dust transfers were found.")
    lines.append("This scan is read-only. It never connects a wallet, never asks you to sign, and never needs a seed "
                 "phrase.")
    return lines


def analyze_transfers(wallet, transfers, extras):
    normalized = []
    for t in transfers:
        c = dict(t)
        c["dust"] = bool(t.get("dust")) or is_dust_amount(t.get("asset"), t.get("amount"))
        normalized.append(c)
    spoof_pairs = find_spoof_pairs(normalized)
    dust_floods = find_dust_floods(normalized)
    dust_ping_count = len([t for t in normalized if t.get("dust")])
    verdict = "CLEAN"
    if len(spoof_pairs) > 0:
        verdict = "HIGH RISK"
    elif dust_ping_count >= 3:
        verdict = "CAUTION"
    elif dust_ping_count > 0:
        verdict = "CAUTION"
    report = {
        "wallet": wallet,
        "source": extras.get("source"),
        "scannedCount": len(normalized),
        "transfers": normalized,
        "spoofPairs": spoof_pairs,
        "dustFloods": dust_floods,
        "dustPingCount": dust_ping_count,
        "verdict": verdict,
        "headline": "",
        "technical": [],
    }
    # JS object spread keeps demoId/demoLabel only when the caller passed them (undefined keys vanish in JSON).
    if "demoId" in extras:
        report["demoId"] = extras["demoId"]
    if "demoLabel" in extras:
        report["demoLabel"] = extras["demoLabel"]
    report["headline"] = headline_for(verdict, len(spoof_pairs), dust_ping_count)
    report["technical"] = technical_lines(report)
    return report


def assert_public_wallet(address):
    return is_solana_address(address)
