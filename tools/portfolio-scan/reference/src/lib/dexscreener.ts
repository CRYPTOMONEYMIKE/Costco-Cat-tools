import { DEXSCREENER_BATCH_SIZE } from "./constants";
import type { DexMarket } from "./types";

export interface DexPairLike {
  chainId?: string;
  dexId?: string;
  url?: string;
  pairAddress?: string;
  baseToken?: { address?: string; name?: string; symbol?: string };
  quoteToken?: { address?: string; name?: string; symbol?: string };
  priceUsd?: string | number | null;
  liquidity?: { usd?: number | null } | null;
}

export interface DexScreenerResponse {
  pairs?: DexPairLike[] | null;
}

function asNumber(value: unknown): number | null {
  if (typeof value === "number" && Number.isFinite(value)) return value;
  if (typeof value === "string" && value.trim()) {
    const n = Number(value);
    return Number.isFinite(n) ? n : null;
  }
  return null;
}

export function chunkMints(mints: string[], size = DEXSCREENER_BATCH_SIZE): string[][] {
  const uniq = [...new Set(mints.filter(Boolean))];
  const chunks: string[][] = [];
  for (let i = 0; i < uniq.length; i += size) {
    chunks.push(uniq.slice(i, i + size));
  }
  return chunks;
}

export function normalizeDexPayload(payload: unknown): DexScreenerResponse {
  if (Array.isArray(payload)) return { pairs: payload as DexPairLike[] };
  if (payload && typeof payload === "object" && Array.isArray((payload as DexScreenerResponse).pairs)) {
    return payload as DexScreenerResponse;
  }
  return { pairs: [] };
}

export function emptyMarket(mint: string, resolved: boolean): DexMarket {
  return {
    mint,
    priceUsd: null,
    liquidityUsd: null,
    pairAddress: null,
    dexId: null,
    symbol: null,
    name: null,
    url: null,
    resolved,
  };
}

export function pickBestMarket(mint: string, pairs: DexPairLike[], resolved = true): DexMarket {
  const matches = pairs.filter(
    (pair) => pair.chainId === "solana" && pair.baseToken?.address === mint,
  );
  matches.sort((a, b) => (b.liquidity?.usd ?? 0) - (a.liquidity?.usd ?? 0));
  const best = matches[0];
  if (!best) return emptyMarket(mint, resolved);
  return {
    mint,
    priceUsd: asNumber(best.priceUsd),
    liquidityUsd: asNumber(best.liquidity?.usd),
    pairAddress: best.pairAddress ?? null,
    dexId: best.dexId ?? null,
    symbol: best.baseToken?.symbol ?? null,
    name: best.baseToken?.name ?? null,
    url: best.url ?? null,
    resolved: true,
  };
}

export function mintReturnedInBatch(mint: string, pairs: DexPairLike[]): boolean {
  return pairs.some(
    (pair) =>
      pair.chainId === "solana" &&
      (pair.baseToken?.address === mint || pair.quoteToken?.address === mint),
  );
}

export function mapDexScreenerBatch(mints: string[], payload: unknown): Map<string, DexMarket> {
  const pairs = normalizeDexPayload(payload).pairs ?? [];
  const out = new Map<string, DexMarket>();
  for (const mint of mints) {
    const returned = mintReturnedInBatch(mint, pairs);
    out.set(mint, pickBestMarket(mint, pairs, returned));
  }
  return out;
}

export function mapDexScreenerSingle(mint: string, payload: unknown): DexMarket {
  const pairs = normalizeDexPayload(payload).pairs ?? [];
  // A successful single-mint response, including HTTP 200 [], confirms the lookup.
  return pickBestMarket(mint, pairs, true);
}

export function missingMints(mints: string[], markets: Map<string, DexMarket>): string[] {
  return mints.filter((mint) => {
    const market = markets.get(mint);
    return !market || market.resolved === false || (market.priceUsd === null && market.liquidityUsd === null && market.resolved !== true);
  });
}

export function dexscreenerUrl(mints: string[]): string {
  return `https://api.dexscreener.com/tokens/v1/solana/${mints.join(",")}`;
}
