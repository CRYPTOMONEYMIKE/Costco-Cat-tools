import {
  COINGECKO_SOL_PRICE,
  DEXSCREENER_BATCH,
  DEXSCREENER_TOKENS,
  JUPITER_PRICE_V3,
  SOL_MINT,
  USDC_MINT,
  USDT_MINT,
} from '../constants';
import type { SolPrices, TokenPrice } from '../types';
import { fetchWithTimeout, isAbortError } from './http';

export interface DexPair {
  baseToken?: { address?: string; symbol?: string; name?: string };
  quoteToken?: { address?: string; symbol?: string; name?: string };
  priceUsd?: string;
  priceNative?: string;
  liquidity?: { usd?: number };
}

export function pickDexPrice(pairs: DexPair[], mint: string): TokenPrice | null {
  const relevant = pairs.filter((pair) => pair.baseToken?.address === mint || pair.quoteToken?.address === mint);
  if (relevant.length === 0) return null;

  const scored = relevant
    .map((pair) => {
      const liquidity = pair.liquidity?.usd ?? 0;
      const priceUsd = Number(pair.priceUsd);
      const priceNative = Number(pair.priceNative);
      let usd: number | null = null;
      let symbol: string | undefined;
      let name: string | undefined;

      if (pair.baseToken?.address === mint && Number.isFinite(priceUsd) && priceUsd > 0) {
        usd = priceUsd;
        symbol = pair.baseToken.symbol;
        name = pair.baseToken.name;
      } else if (
        pair.quoteToken?.address === mint &&
        Number.isFinite(priceUsd) &&
        Number.isFinite(priceNative) &&
        priceNative > 0
      ) {
        usd = priceUsd / priceNative;
        symbol = pair.quoteToken.symbol;
        name = pair.quoteToken.name;
      }

      return { usd, symbol, name, liquidity };
    })
    .filter((row) => row.usd != null && row.usd > 0)
    .sort((a, b) => b.liquidity - a.liquidity);

  const best = scored[0];
  if (!best || best.usd == null) return null;
  return {
    mint,
    usd: best.usd,
    symbol: best.symbol,
    name: best.name,
    source: 'dexscreener',
  };
}

export function chunk<T>(items: T[], size: number): T[][] {
  const out: T[][] = [];
  for (let i = 0; i < items.length; i += size) out.push(items.slice(i, i + size));
  return out;
}

async function readJson(fetchImpl: typeof fetch, url: string, signal?: AbortSignal): Promise<unknown> {
  const response = await fetchWithTimeout(fetchImpl, url, { headers: { Accept: 'application/json' } }, undefined, signal);
  if (!response.ok) throw new Error(`HTTP ${response.status}`);
  return response.json();
}

export async function fetchSolPrices(fetchImpl: typeof fetch = fetch, signal?: AbortSignal): Promise<SolPrices> {
  try {
    const body = (await readJson(fetchImpl, COINGECKO_SOL_PRICE, signal)) as {
      solana?: { usd?: number; cad?: number };
    };
    const usd = body.solana?.usd;
    const cad = body.solana?.cad;
    if (typeof usd === 'number' && usd > 0) {
      return {
        usd,
        cad: typeof cad === 'number' && cad > 0 ? cad : null,
        source: 'coingecko',
      };
    }
  } catch (error) {
    if (signal?.aborted || isAbortError(error) && signal?.aborted) throw error;
    // Fall through to DexScreener.
  }

  const pairs = (await readJson(fetchImpl, `${DEXSCREENER_TOKENS}/${SOL_MINT}`, signal)) as DexPair[];
  const picked = pickDexPrice(Array.isArray(pairs) ? pairs : [], SOL_MINT);
  if (!picked) {
    throw new Error('Could not load the SOL price right now, try again');
  }
  return { usd: picked.usd, cad: null, source: 'dexscreener' };
}

export async function fetchDexScreenerPrices(
  mints: string[],
  fetchImpl: typeof fetch = fetch,
  signal?: AbortSignal,
): Promise<Map<string, TokenPrice>> {
  const prices = new Map<string, TokenPrice>();
  for (const group of chunk(mints, DEXSCREENER_BATCH)) {
    if (group.length === 0) continue;
    try {
      const body = (await readJson(fetchImpl, `${DEXSCREENER_TOKENS}/${group.join(',')}`, signal)) as DexPair[];
      const pairs = Array.isArray(body) ? body : [];
      for (const mint of group) {
        const picked = pickDexPrice(pairs, mint);
        if (picked) prices.set(mint, picked);
      }
    } catch (error) {
      if (signal?.aborted || isAbortError(error) && signal?.aborted) throw error;
      // Leave this batch unpriced; Jupiter can fill gaps.
    }
  }
  return prices;
}

export async function fetchJupiterPrices(
  mints: string[],
  fetchImpl: typeof fetch = fetch,
  signal?: AbortSignal,
): Promise<Map<string, TokenPrice>> {
  const prices = new Map<string, TokenPrice>();
  for (const group of chunk(mints, 50)) {
    if (group.length === 0) continue;
    try {
      const body = (await readJson(fetchImpl, `${JUPITER_PRICE_V3}?ids=${group.join(',')}`, signal)) as Record<
        string,
        { usdPrice?: number }
      >;
      for (const mint of group) {
        const usd = body?.[mint]?.usdPrice;
        if (typeof usd === 'number' && usd > 0) {
          prices.set(mint, { mint, usd, source: 'jupiter' });
        }
      }
    } catch (error) {
      if (signal?.aborted || isAbortError(error) && signal?.aborted) throw error;
      // Leave unpriced.
    }
  }
  return prices;
}

export async function fetchTokenPrices(
  mints: string[],
  solUsd: number,
  fetchImpl: typeof fetch = fetch,
  signal?: AbortSignal,
): Promise<Map<string, TokenPrice>> {
  const unique = [...new Set(mints)];
  const prices = new Map<string, TokenPrice>();

  for (const mint of unique) {
    if (mint === SOL_MINT) prices.set(mint, { mint, usd: solUsd, symbol: 'SOL', name: 'Solana', source: 'cash' });
    if (mint === USDC_MINT) prices.set(mint, { mint, usd: 1, symbol: 'USDC', name: 'USD Coin', source: 'stable' });
    if (mint === USDT_MINT) prices.set(mint, { mint, usd: 1, symbol: 'USDT', name: 'Tether', source: 'stable' });
  }

  const needMarket = unique.filter((mint) => !prices.has(mint));
  const dex = await fetchDexScreenerPrices(needMarket, fetchImpl, signal);
  for (const [mint, price] of dex) prices.set(mint, price);

  const missing = needMarket.filter((mint) => !prices.has(mint));
  const jup = await fetchJupiterPrices(missing, fetchImpl, signal);
  for (const [mint, price] of jup) prices.set(mint, price);

  return prices;
}
