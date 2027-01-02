import { describe, expect, it } from "vitest";
import { computeSolChanges, computeTokenChanges } from "../src/lib/balances";

describe("balance-diff math", () => {
  it("computes exact SOL balance changes from pre and post lamports", () => {
    const changes = computeSolChanges(
      ["payer", "dest", "program"],
      [5_000_000_000, 10, 1],
      [3_999_995_000, 1_000_000_010, 1],
    );
    expect(changes).toEqual([
      {
        account: "payer",
        preLamports: 5_000_000_000n,
        postLamports: 3_999_995_000n,
        deltaLamports: -1_000_005_000n,
      },
      {
        account: "dest",
        preLamports: 10n,
        postLamports: 1_000_000_010n,
        deltaLamports: 1_000_000_000n,
      },
    ]);
  });

  it("computes SPL token balance changes and ignores unchanged accounts", () => {
    const changes = computeTokenChanges(
      ["wallet", "ata", "dest"],
      [
        {
          accountIndex: 1,
          mint: "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v",
          owner: "wallet",
          uiTokenAmount: { amount: "5000000", decimals: 6 },
        },
      ],
      [
        {
          accountIndex: 1,
          mint: "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v",
          owner: "wallet",
          uiTokenAmount: { amount: "1000000", decimals: 6 },
        },
        {
          accountIndex: 2,
          mint: "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v",
          owner: "dest",
          uiTokenAmount: { amount: "4000000", decimals: 6 },
        },
      ],
    );
    expect(changes).toHaveLength(2);
    expect(changes.find((change) => change.account === "ata")?.deltaAmount).toBe(-4_000_000n);
    expect(changes.find((change) => change.account === "dest")?.deltaAmount).toBe(4_000_000n);
    expect(changes[0].symbol).toBe("USDC");
  });
});
