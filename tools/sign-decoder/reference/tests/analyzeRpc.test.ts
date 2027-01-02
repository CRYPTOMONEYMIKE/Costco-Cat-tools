import { describe, expect, it } from "vitest";
import { analyzeRpcTransaction } from "../src/lib/analyze";

describe("signature lookup analysis", () => {
  it("runs the risk analyzer on parsed top-level and inner instructions", () => {
    const analysis = analyzeRpcTransaction("sig", {
      slot: 99,
      version: 0,
      transaction: {
        signatures: ["sig"],
        message: {
          accountKeys: [
            { pubkey: "payer", signer: true, writable: true },
            { pubkey: "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA", signer: false, writable: false },
          ],
          recentBlockhash: "block",
          instructions: [
            {
              programId: "JUP6LkbZbjS1jKKwapdHNy74zcZ3tLUZoi5QNyVTaV4",
              accounts: ["payer"],
              data: "3Bxs411Dtc7pkFQj",
            },
          ],
        },
      },
      meta: {
        err: null,
        fee: 5000,
        preBalances: [10, 1],
        postBalances: [5, 1],
        innerInstructions: [
          {
            index: 0,
            instructions: [
              {
                programId: "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA",
                accounts: ["ata", "payer"],
                data: "Jt27TS7VFHB",
              },
            ],
          },
        ],
      },
    });
    expect(analysis.source).toBe("signature");
    expect(analysis.instructions.some((ix) => ix.inner)).toBe(true);
    expect(analysis.solChanges?.[0].deltaLamports).toBe(-5n);
  });
});
