import { MAX_SCAN_TOKENS } from "./constants";
import {
  chunkMints,
  emptyMarket,
  mapDexScreenerBatch,
  mapDexScreenerSingle,
  missingMints,
} from "./dexscreener";
import { dropZeroBalanceHoldings, filterDustAndCap, type PricedHolding } from "./dust";
import { ScanHttpError } from "./rpc";
import type { DexMarket, TokenHoldingInput } from "./types";

export type DexLookup = (mints: string[]) => Promise<unknown>;

export function isRateLimited(error: unknown): boolean {
  return error instanceof ScanHttpError && error.rateLimited;
}

export function selectRetryMints(
  holdings: PricedHolding[],
  markets: Map<string, DexMarket>,
  maxTokens = MAX_SCAN_TOKENS,
): string[] {
  const kept = filterDustAndCap(dropZeroBalanceHoldings(holdings), maxTokens).kept;
  return missingMints(
    kept.map((holding) => holding.mint),
    markets,
  );
}

export async function loadInitialMarkets(
  mints: string[],
  lookup: DexLookup,
): Promise<{ markets: Map<string, DexMarket>; rateLimited: boolean }> {
  const markets = new Map<string, DexMarket>();
  const unique = [...new Set(mints.filter(Boolean))];
  for (const chunk of chunkMints(unique)) {
    try {
      const mapped = mapDexScreenerBatch(chunk, await lookup(chunk));
      for (const [mint, market] of mapped) markets.set(mint, market);
    } catch (error) {
      if (isRateLimited(error)) {
        for (const mint of unique) {
          if (!markets.has(mint)) markets.set(mint, emptyMarket(mint, false));
        }
        return { markets, rateLimited: true };
      }
      for (const mint of chunk) markets.set(mint, emptyMarket(mint, false));
    }
  }
  return { markets, rateLimited: false };
}

export async function retryUnresolvedMarkets(
  mints: string[],
  markets: Map<string, DexMarket>,
  lookup: DexLookup,
): Promise<{ rateLimited: boolean; lookups: number }> {
  let lookups = 0;
  const pending = missingMints(mints, markets);

  for (const chunk of chunkMints(pending)) {
    try {
      lookups += 1;
      const mapped = mapDexScreenerBatch(chunk, await lookup(chunk));
      for (const mint of chunk) {
        const market = mapped.get(mint);
        if (market?.resolved) markets.set(mint, market);
      }
    } catch (error) {
      if (isRateLimited(error)) {
        for (const mint of pending) {
          if (markets.get(mint)?.resolved !== true) markets.set(mint, emptyMarket(mint, false));
        }
        return { rateLimited: true, lookups };
      }
    }
  }

  const stillMissing = mints.filter((mint) => markets.get(mint)?.resolved !== true);
  for (const mint of stillMissing) {
    try {
      lookups += 1;
      markets.set(mint, mapDexScreenerSingle(mint, await lookup([mint])));
    } catch (error) {
      markets.set(mint, emptyMarket(mint, false));
      if (isRateLimited(error)) return { rateLimited: true, lookups };
    }
  }

  return { rateLimited: false, lookups };
}

export function countUnpricedKept(holdings: Array<Pick<TokenHoldingInput, "mint">>, markets: Map<string, DexMarket>): number {
  return holdings.filter((holding) => markets.get(holding.mint)?.resolved === false).length;
}
