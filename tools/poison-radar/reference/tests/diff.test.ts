import { describe, expect, it } from "vitest";
import { compareAddresses } from "@/lib/diff";
import { PASTE_FIXTURES } from "@/lib/demos";

describe("before you paste Solana diff", () => {
  it("reports an exact match as safe to send", () => {
    const result = compareAddresses(
      PASTE_FIXTURES.solanaReal,
      PASTE_FIXTURES.solanaReal,
    );
    expect(result.verdict).toBe("EXACT MATCH — SAFE TO SEND");
    expect(result.expectedCells.every((cell) => cell.kind === "match")).toBe(true);
  });

  it("reports a vanity spoof when ends match and the middle differs", () => {
    const result = compareAddresses(
      PASTE_FIXTURES.solanaReal,
      PASTE_FIXTURES.solanaSpoof,
    );
    expect(result.verdict).toBe("SPOOF ALERT — MATCHING ENDS, DIFFERENT MIDDLE!");
    expect(result.pastedCells.some((cell) => cell.kind === "diff")).toBe(true);
    expect(result.pastedCells.some((cell) => cell.kind === "prefix")).toBe(true);
    expect(result.pastedCells.some((cell) => cell.kind === "suffix")).toBe(true);
  });

  it("reports a different address when ends do not match", () => {
    const result = compareAddresses(
      PASTE_FIXTURES.solanaReal,
      PASTE_FIXTURES.solanaOther,
    );
    expect(result.verdict).toBe("DIFFERENT ADDRESS");
  });
});

describe("before you paste EVM diff", () => {
  it("reports an exact match, ignoring hex case", () => {
    const result = compareAddresses(
      PASTE_FIXTURES.evmReal,
      PASTE_FIXTURES.evmReal.toLowerCase(),
    );
    expect(result.verdict).toBe("EXACT MATCH — SAFE TO SEND");
  });

  it("reports a vanity spoof for matching 0x ends", () => {
    const result = compareAddresses(PASTE_FIXTURES.evmReal, PASTE_FIXTURES.evmSpoof);
    expect(result.verdict).toBe("SPOOF ALERT — MATCHING ENDS, DIFFERENT MIDDLE!");
  });

  it("reports a different EVM address", () => {
    const result = compareAddresses(PASTE_FIXTURES.evmReal, PASTE_FIXTURES.evmOther);
    expect(result.verdict).toBe("DIFFERENT ADDRESS");
  });
});
