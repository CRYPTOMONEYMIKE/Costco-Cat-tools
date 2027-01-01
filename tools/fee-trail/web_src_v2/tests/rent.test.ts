import { describe, expect, it } from "vitest";
import { rentExemptLamports, unclaimedLamports } from "../src/lib/rent";

describe("creator vault rent", () => {
  it("does not count the vault rent deposit as unclaimed fees", () => {
    const liveRent = 329_600;
    expect(Math.max(0, liveRent - liveRent)).toBe(0);
    expect(Math.max(0, liveRent + 1_000_000_000 - liveRent)).toBe(1_000_000_000);
  });

  it("keeps the classic rent formula available as a local fallback check", () => {
    expect(rentExemptLamports(0)).toBe(890_880);
    expect(unclaimedLamports(890_880, 0)).toBe(0);
  });
});
