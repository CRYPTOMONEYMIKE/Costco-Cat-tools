import type { MarketSnapshot, Trade } from "@/lib/types";

export function trade(partial: Partial<Trade> & Pick<Trade, "wallet" | "side" | "volumeUsd" | "timestamp">): Trade {
  return { ...partial };
}

export function repeatTrades(
  count: number,
  factory: (i: number) => Trade,
): Trade[] {
  return Array.from({ length: count }, (_, i) => factory(i));
}

export function sampleMarket(overrides: Partial<MarketSnapshot> = {}): MarketSnapshot {
  return {
    chainId: "solana",
    dexId: "raydium",
    pairAddress: "Pool111111111111111111111111111111111111111",
    tokenAddress: "Mint111111111111111111111111111111111111111",
    tokenName: "Sample",
    tokenSymbol: "SMPL",
    priceUsd: 1,
    liquidityUsd: 100000,
    volume: { m5: 100, h1: 1000, h6: 4000, h24: 20000 },
    txns: {
      m5: { buys: 4, sells: 3 },
      h1: { buys: 20, sells: 18 },
      h6: { buys: 80, sells: 70 },
      h24: { buys: 300, sells: 280 },
    },
    ...overrides,
  };
}
