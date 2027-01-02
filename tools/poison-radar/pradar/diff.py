"""Port of lib/diff.ts (Poison Radar web app): before-you-paste address diff."""
from .addresses import (canonicalize_address, common_prefix_length, common_suffix_length, detect_chain,
                        is_evm_address, is_solana_address, lookalike_match, normalize_address_input)
from .web_secrets import inspect_secret_input


def _cells_for(value, other, prefix_length, suffix_length):
    cells = []
    for i, ch in enumerate(value):
        if i >= len(other):
            cells.append({"char": ch, "kind": "missing"})
            continue
        if ch == other[i]:
            if i < prefix_length:
                cells.append({"char": ch, "kind": "prefix"})
            elif i >= len(value) - suffix_length and i >= len(other) - suffix_length:
                cells.append({"char": ch, "kind": "suffix"})
            else:
                cells.append({"char": ch, "kind": "match"})
        else:
            cells.append({"char": ch, "kind": "diff"})
    return cells


def _result(verdict, explanation, expected, pasted, chain, prefix, suffix, ecells, pcells):
    return {"verdict": verdict, "explanation": explanation, "expected": expected, "pasted": pasted, "chain": chain,
            "prefixLength": prefix, "suffixLength": suffix, "expectedCells": ecells, "pastedCells": pcells}


def compare_addresses(expected_raw, pasted_raw):
    expected_secret = inspect_secret_input(expected_raw)
    pasted_secret = inspect_secret_input(pasted_raw)
    if expected_secret["blocked"] or pasted_secret["blocked"]:
        return _result("SECRET BLOCKED",
                       expected_secret["message"] or pasted_secret["message"] or "Secret material was blocked.",
                       "", "", "unknown", 0, 0, [], [])

    expected_input = normalize_address_input(expected_raw)
    pasted_input = normalize_address_input(pasted_raw)
    expected_chain = detect_chain(expected_input)
    pasted_chain = detect_chain(pasted_input)

    if not expected_input or not pasted_input or expected_chain == "unknown" or pasted_chain == "unknown":
        return _result("INVALID ADDRESS",
                       "Paste a full Solana base58 address or an EVM 0x address in both boxes. This checker never "
                       "asks for a seed phrase.",
                       expected_input, pasted_input, "unknown", 0, 0, [], [])

    if expected_chain != pasted_chain:
        return _result("DIFFERENT ADDRESS",
                       "These addresses are from different chains, so they cannot be the same destination.",
                       expected_input, pasted_input, "unknown", 0, 0,
                       _cells_for(expected_input, pasted_input, 0, 0), _cells_for(pasted_input, expected_input, 0, 0))

    expected = canonicalize_address(expected_input)
    pasted = canonicalize_address(pasted_input)
    prefix_length = common_prefix_length(expected, pasted)
    suffix_length = common_suffix_length(expected, pasted, prefix_length)

    if expected == pasted:
        return _result("EXACT MATCH \u2014 SAFE TO SEND",
                       "Every character matches. Still confirm the address came from the recipient, not from wallet "
                       "history.",
                       expected, pasted, expected_chain, len(expected), 0,
                       [{"char": c, "kind": "match"} for c in expected],
                       [{"char": c, "kind": "match"} for c in pasted])

    spoof = lookalike_match(expected, pasted)
    if spoof:
        return _result("SPOOF ALERT \u2014 MATCHING ENDS, DIFFERENT MIDDLE!",
                       "The start and end look the same, but the middle is different. That is the address-poisoning "
                       "trick: a lookalike is planted so a hurried copy-paste sends funds to the wrong wallet. Do not "
                       "send.",
                       expected, pasted, expected_chain, spoof["prefixLength"], spoof["suffixLength"],
                       _cells_for(expected, pasted, spoof["prefixLength"], spoof["suffixLength"]),
                       _cells_for(pasted, expected, spoof["prefixLength"], spoof["suffixLength"]))

    return _result("DIFFERENT ADDRESS",
                   "These are not the same address, and they do not share the classic lookalike start and end. Do not "
                   "send unless you independently confirm the destination.",
                   expected, pasted, expected_chain, prefix_length, suffix_length,
                   _cells_for(expected, pasted, prefix_length, suffix_length),
                   _cells_for(pasted, expected, prefix_length, suffix_length))


def is_supported_paste_address(value):
    return is_solana_address(value) or is_evm_address(value)
