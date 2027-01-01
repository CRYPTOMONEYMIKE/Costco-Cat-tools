import { describe, expect, it } from "vitest";
import { pickSolUsdcPrice } from "../lib/price";

describe("SOL price picker", () => {
  it("chooses the most liquid Solana SOL/USDC pair", () => {
    const picked = pickSolUsdcPrice([
      { chainId: "solana", dexId: "orca", priceUsd: "10", liquidity: { usd: 100 }, quoteToken: { symbol: "USDC" } },
      { chainId: "solana", dexId: "raydium", priceUsd: "59.1", liquidity: { usd: 9_000_000 }, quoteToken: { symbol: "USDC" } },
      { chainId: "ethereum", dexId: "uni", priceUsd: "80", liquidity: { usd: 99_000_000 }, quoteToken: { symbol: "USDC" } },
    ]);
    expect(picked?.usd).toBe(59.1);
    expect(picked?.pair).toMatch(/raydium/);
  });
});
