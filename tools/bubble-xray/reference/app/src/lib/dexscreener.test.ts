import { describe, expect, it } from "vitest";
import { matchBaseTokenPairs, summarizeDexMarket } from "./dexscreener";
import type { DexPair } from "./types";

const mint = "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN";

const pairs: DexPair[] = [
  {
    chainId: "solana",
    dexId: "orca",
    pairAddress: "pair-good",
    baseToken: { address: mint, symbol: "JUP" },
    quoteToken: { address: "So11111111111111111111111111111111111111112", symbol: "SOL" },
    priceUsd: "0.19",
    liquidity: { usd: 1000 },
    marketCap: 50_000,
    volume: { h24: 200 },
  },
  {
    chainId: "solana",
    dexId: "raydium",
    pairAddress: "pair-case",
    baseToken: { address: mint.toLowerCase(), symbol: "JUP" },
    quoteToken: { address: "So11111111111111111111111111111111111111112", symbol: "SOL" },
    priceUsd: "9.99",
    liquidity: { usd: 9_000_000 },
    marketCap: 1,
    volume: { h24: 1 },
  },
  {
    chainId: "solana",
    dexId: "meteora",
    pairAddress: "pair-quote-only",
    baseToken: { address: "So11111111111111111111111111111111111111112", symbol: "SOL" },
    quoteToken: { address: mint, symbol: "JUP" },
    priceUsd: "1.23",
    liquidity: { usd: 8_000_000 },
    marketCap: 2,
    volume: { h24: 2 },
  },
  {
    chainId: "ethereum",
    dexId: "uniswap",
    pairAddress: "pair-eth",
    baseToken: { address: mint, symbol: "JUP" },
    quoteToken: { address: "0xabc", symbol: "WETH" },
    priceUsd: "0.2",
    liquidity: { usd: 50 },
    marketCap: 3,
    volume: { h24: 3 },
  },
];

describe("DexScreener baseToken matching", () => {
  it("matches baseToken.address exactly and case-sensitively on Solana", () => {
    const matched = matchBaseTokenPairs(pairs, mint);
    expect(matched).toHaveLength(1);
    expect(matched[0]?.pairAddress).toBe("pair-good");
  });

  it("never falls back to quoteToken or unrelated pairs", () => {
    const summary = summarizeDexMarket({ pairs }, mint);
    expect(summary.pairCount).toBe(1);
    expect(summary.priceUsd).toBe(0.19);
    expect(summary.liquidityUsd).toBe(1000);
    expect(summary.marketCap).toBe(50_000);
    expect(summary.volume24h).toBe(200);
    expect(summary.pairAddress).toBe("pair-good");
  });

  it("reports zero liquidity without throwing", () => {
    const summary = summarizeDexMarket(
      {
        pairs: [
          {
            chainId: "solana",
            baseToken: { address: mint },
            quoteToken: { address: "So11111111111111111111111111111111111111112" },
            priceUsd: "0.01",
            liquidity: { usd: 0 },
            marketCap: 10,
            volume: { h24: 0 },
          },
        ],
      },
      mint,
    );
    expect(summary.pairCount).toBe(1);
    expect(summary.liquidityUsd).toBe(0);
    expect(summary.priceUsd).toBe(0.01);
  });

  it("returns empty market stats when pairs are missing", () => {
    const summary = summarizeDexMarket({ pairs: null }, mint);
    expect(summary.pairCount).toBe(0);
    expect(summary.liquidityUsd).toBe(0);
    expect(summary.priceUsd).toBeNull();
  });
});
