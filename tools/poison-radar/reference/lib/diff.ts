import {
  canonicalizeAddress,
  commonPrefixLength,
  commonSuffixLength,
  detectChain,
  isEvmAddress,
  isSolanaAddress,
  lookalikeMatch,
  normalizeAddressInput,
} from "./addresses";
import { inspectSecretInput } from "./secretGuard";
import type { AddressDiffResult, CharDiffCell } from "./types";

function cellsFor(
  value: string,
  other: string,
  prefixLength: number,
  suffixLength: number,
): CharDiffCell[] {
  const cells: CharDiffCell[] = [];
  for (let i = 0; i < value.length; i += 1) {
    const char = value[i];
    const otherChar = other[i];
    if (otherChar === undefined) {
      cells.push({ char, kind: "missing" });
      continue;
    }
    if (char === otherChar) {
      if (i < prefixLength) cells.push({ char, kind: "prefix" });
      else if (i >= value.length - suffixLength && i >= other.length - suffixLength) {
        cells.push({ char, kind: "suffix" });
      } else {
        cells.push({ char, kind: "match" });
      }
    } else {
      cells.push({ char, kind: "diff" });
    }
  }
  return cells;
}

export function compareAddresses(
  expectedRaw: string,
  pastedRaw: string,
): AddressDiffResult {
  const expectedSecret = inspectSecretInput(expectedRaw);
  const pastedSecret = inspectSecretInput(pastedRaw);
  if (expectedSecret.blocked || pastedSecret.blocked) {
    return {
      verdict: "SECRET BLOCKED",
      explanation:
        expectedSecret.message ||
        pastedSecret.message ||
        "Secret material was blocked.",
      expected: "",
      pasted: "",
      chain: "unknown",
      prefixLength: 0,
      suffixLength: 0,
      expectedCells: [],
      pastedCells: [],
    };
  }

  const expectedInput = normalizeAddressInput(expectedRaw);
  const pastedInput = normalizeAddressInput(pastedRaw);
  const expectedChain = detectChain(expectedInput);
  const pastedChain = detectChain(pastedInput);

  if (
    !expectedInput ||
    !pastedInput ||
    expectedChain === "unknown" ||
    pastedChain === "unknown"
  ) {
    return {
      verdict: "INVALID ADDRESS",
      explanation:
        "Paste a full Solana base58 address or an EVM 0x address in both boxes. This checker never asks for a seed phrase.",
      expected: expectedInput,
      pasted: pastedInput,
      chain: "unknown",
      prefixLength: 0,
      suffixLength: 0,
      expectedCells: [],
      pastedCells: [],
    };
  }

  if (expectedChain !== pastedChain) {
    return {
      verdict: "DIFFERENT ADDRESS",
      explanation:
        "These addresses are from different chains, so they cannot be the same destination.",
      expected: expectedInput,
      pasted: pastedInput,
      chain: "unknown",
      prefixLength: 0,
      suffixLength: 0,
      expectedCells: cellsFor(expectedInput, pastedInput, 0, 0),
      pastedCells: cellsFor(pastedInput, expectedInput, 0, 0),
    };
  }

  const expected = canonicalizeAddress(expectedInput);
  const pasted = canonicalizeAddress(pastedInput);
  const prefixLength = commonPrefixLength(expected, pasted);
  const suffixLength = commonSuffixLength(expected, pasted, prefixLength);

  if (expected === pasted) {
    return {
      verdict: "EXACT MATCH — SAFE TO SEND",
      explanation:
        "Every character matches. Still confirm the address came from the recipient, not from wallet history.",
      expected,
      pasted,
      chain: expectedChain,
      prefixLength: expected.length,
      suffixLength: 0,
      expectedCells: expected.split("").map((char) => ({ char, kind: "match" })),
      pastedCells: pasted.split("").map((char) => ({ char, kind: "match" })),
    };
  }

  const spoof = lookalikeMatch(expected, pasted);
  if (spoof) {
    return {
      verdict: "SPOOF ALERT — MATCHING ENDS, DIFFERENT MIDDLE!",
      explanation:
        "The start and end look the same, but the middle is different. That is the address-poisoning trick: a lookalike is planted so a hurried copy-paste sends funds to the wrong wallet. Do not send.",
      expected,
      pasted,
      chain: expectedChain,
      prefixLength: spoof.prefixLength,
      suffixLength: spoof.suffixLength,
      expectedCells: cellsFor(
        expected,
        pasted,
        spoof.prefixLength,
        spoof.suffixLength,
      ),
      pastedCells: cellsFor(
        pasted,
        expected,
        spoof.prefixLength,
        spoof.suffixLength,
      ),
    };
  }

  return {
    verdict: "DIFFERENT ADDRESS",
    explanation:
      "These are not the same address, and they do not share the classic lookalike start and end. Do not send unless you independently confirm the destination.",
    expected,
    pasted,
    chain: expectedChain,
    prefixLength,
    suffixLength,
    expectedCells: cellsFor(expected, pasted, prefixLength, suffixLength),
    pastedCells: cellsFor(pasted, expected, prefixLength, suffixLength),
  };
}

export function isSupportedPasteAddress(value: string): boolean {
  return isSolanaAddress(value) || isEvmAddress(value);
}
