import { describe, expect, it } from "vitest";
import { aggregateSolanaPairs } from "../src/lib/aggregate";
import { pickClones, pickOriginal, rankTokens } from "../src/lib/rank";
import type { DexPair, TokenSnapshot } from "../src/types";

const NOW = Date.UTC(2026, 11, 23);

function token(partial: Partial<TokenSnapshot> & Pick<TokenSnapshot, "mint" | "symbol">): TokenSnapshot {
  return {
    name: partial.name ?? partial.symbol,
    liquidityUsd: 0,
    volume24h: 0,
    pairCreatedAt: NOW - 10 * 86_400_000,
    pairCount: 1,
    hasSocials: false,
    hasWebsite: false,
    dexUrl: null,
    rug: null,
    rugError: null,
    ...partial,
  };
}

describe("clone ranking", () => {
  it("ranks the high-volume older token above a high-liquidity low-volume lookalike", () => {
    const original = token({
      mint: "OriginalMint111111111111111111111111111111",
      symbol: "BONK",
      name: "Bonk",
      liquidityUsd: 220_000,
      volume24h: 90_000,
      pairCreatedAt: NOW - 900 * 86_400_000,
      hasSocials: true,
      hasWebsite: true,
    });
    const clone = token({
      mint: "CloneMint11111111111111111111111111111111",
      symbol: "BONK",
      name: "Bonk",
      liquidityUsd: 1_700_000,
      volume24h: 0.52,
      pairCreatedAt: NOW - 20 * 86_400_000,
      hasSocials: false,
    });

    const ranked = rankTokens([clone, original], { queryTicker: "BONK", now: NOW });
    expect(pickOriginal(ranked)?.mint).toBe(original.mint);
    expect(pickClones(ranked).map((item) => item.mint)).toEqual([clone.mint]);
  });

  it("groups Solana pairs by mint and ignores other chains", () => {
    const pairs: DexPair[] = [
      {
        chainId: "solana",
        baseToken: { address: "MintA", name: "Bonk", symbol: "BONK" },
        liquidity: { usd: 100 },
        volume: { h24: 50 },
        pairCreatedAt: NOW - 1000,
      },
      {
        chainId: "solana",
        baseToken: { address: "MintA", name: "Bonk", symbol: "BONK" },
        liquidity: { usd: 40 },
        volume: { h24: 10 },
        pairCreatedAt: NOW - 5000,
        info: { socials: [{ url: "https://example.com" }] },
      },
      {
        chainId: "ethereum",
        baseToken: { address: "0xabc", name: "Bonk", symbol: "BONK" },
        liquidity: { usd: 9999 },
        volume: { h24: 9999 },
      },
    ];
    const tokens = aggregateSolanaPairs(pairs, { queryTicker: "BONK" });
    expect(tokens).toHaveLength(1);
    expect(tokens[0]?.liquidityUsd).toBe(140);
    expect(tokens[0]?.volume24h).toBe(60);
    expect(tokens[0]?.hasSocials).toBe(true);
    expect(tokens[0]?.pairCreatedAt).toBe(NOW - 5000);
  });
});
