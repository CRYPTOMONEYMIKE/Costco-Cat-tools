import type { DexPair, DexResponse, MarketSummary } from "./types";

export function matchBaseTokenPairs(
  pairs: DexPair[] | null | undefined,
  mint: string,
): DexPair[] {
  if (!pairs || !mint) return [];
  return pairs.filter(
    (pair) => pair.chainId === "solana" && pair.baseToken?.address === mint,
  );
}

function asNumber(value: string | number | null | undefined): number | null {
  if (value == null || value === "") return null;
  const n = typeof value === "number" ? value : Number(value);
  return Number.isFinite(n) ? n : null;
}

export function summarizeDexMarket(
  payload: DexResponse | null | undefined,
  mint: string,
): MarketSummary {
  const matched = matchBaseTokenPairs(payload?.pairs, mint);
  if (matched.length === 0) {
    return {
      priceUsd: null,
      liquidityUsd: 0,
      marketCap: null,
      volume24h: null,
      pairCount: 0,
      dexId: null,
      pairAddress: null,
    };
  }

  const ranked = [...matched].sort(
    (a, b) => (b.liquidity?.usd ?? 0) - (a.liquidity?.usd ?? 0),
  );
  const best = ranked[0]!;
  const liquidityUsd = matched.reduce((sum, pair) => sum + (pair.liquidity?.usd ?? 0), 0);
  const volume24h = matched.reduce((sum, pair) => sum + (pair.volume?.h24 ?? 0), 0);

  return {
    priceUsd: asNumber(best.priceUsd),
    liquidityUsd,
    marketCap: best.marketCap ?? best.fdv ?? null,
    volume24h,
    pairCount: matched.length,
    dexId: best.dexId ?? null,
    pairAddress: best.pairAddress ?? null,
  };
}

export function dexTokenUrl(mint: string): string {
  return `https://api.dexscreener.com/latest/dex/tokens/${encodeURIComponent(mint)}`;
}
