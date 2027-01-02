import {
  COINGECKO_SOL,
  DEXSCREENER_TOKENS,
  RPC_TIMEOUT_MS,
  WRAPPED_SOL_MINT,
} from "./constants";

export type TokenMarket = {
  name: string | null;
  symbol: string | null;
  priceUsd: number | null;
  priceNative: number | null;
  solPriceUsd: number | null;
};

type DexPair = {
  baseToken?: { address?: string; name?: string; symbol?: string };
  quoteToken?: { address?: string; symbol?: string };
  priceNative?: string;
  priceUsd?: string;
  liquidity?: { usd?: number };
};

function asNumber(value: unknown): number | null {
  if (typeof value === "number" && Number.isFinite(value)) return value;
  if (typeof value === "string" && value.trim() !== "") {
    const parsed = Number(value);
    return Number.isFinite(parsed) ? parsed : null;
  }
  return null;
}

async function getJson(
  url: string,
  signal?: AbortSignal,
): Promise<unknown | null> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), RPC_TIMEOUT_MS);
  const onParentAbort = () => controller.abort();
  signal?.addEventListener("abort", onParentAbort);
  try {
    if (signal?.aborted) return null;
    const response = await fetch(url, { signal: controller.signal });
    if (!response.ok) return null;
    return await response.json();
  } catch {
    if (signal?.aborted) {
      throw new DOMException("Aborted", "AbortError");
    }
    return null;
  } finally {
    clearTimeout(timer);
    signal?.removeEventListener("abort", onParentAbort);
  }
}

export function pickBestPair(pairs: DexPair[], mint: string): DexPair | null {
  const matching = pairs.filter(
    (pair) => pair.baseToken?.address === mint && asNumber(pair.priceUsd) !== null,
  );
  const pool = matching.length > 0 ? matching : pairs.filter((pair) => pair.baseToken?.address === mint);
  if (pool.length === 0) return null;
  return [...pool].sort(
    (a, b) => (b.liquidity?.usd ?? 0) - (a.liquidity?.usd ?? 0),
  )[0] ?? null;
}

function solPriceFromPair(pair: DexPair): number | null {
  const priceUsd = asNumber(pair.priceUsd);
  const priceNative = asNumber(pair.priceNative);
  const quote = pair.quoteToken?.address;
  if (quote === WRAPPED_SOL_MINT && priceUsd !== null && priceNative && priceNative > 0) {
    return priceUsd / priceNative;
  }
  if (pair.baseToken?.address === WRAPPED_SOL_MINT && priceUsd !== null) {
    return priceUsd;
  }
  return null;
}

async function fetchCoinGeckoSol(signal?: AbortSignal): Promise<number | null> {
  const payload = await getJson(COINGECKO_SOL, signal);
  if (!payload || typeof payload !== "object") return null;
  const solana = (payload as { solana?: { usd?: unknown } }).solana;
  return asNumber(solana?.usd);
}

export async function fetchTokenMarket(
  mint: string,
  signal?: AbortSignal,
): Promise<TokenMarket> {
  const empty: TokenMarket = {
    name: null,
    symbol: null,
    priceUsd: null,
    priceNative: null,
    solPriceUsd: null,
  };

  const tokenPayload = await getJson(`${DEXSCREENER_TOKENS}/${mint}`, signal);
  const pairs = Array.isArray(tokenPayload) ? (tokenPayload as DexPair[]) : [];
  const best = pickBestPair(pairs, mint);

  let solPriceUsd = best ? solPriceFromPair(best) : null;
  if (solPriceUsd === null) {
    const solPayload = await getJson(
      `${DEXSCREENER_TOKENS}/${WRAPPED_SOL_MINT}`,
      signal,
    );
    const solPairs = Array.isArray(solPayload) ? (solPayload as DexPair[]) : [];
    const solBest = pickBestPair(solPairs, WRAPPED_SOL_MINT);
    solPriceUsd = solBest ? asNumber(solBest.priceUsd) : null;
  }
  if (solPriceUsd === null) {
    solPriceUsd = await fetchCoinGeckoSol(signal);
  }

  if (!best) {
    return { ...empty, solPriceUsd };
  }

  return {
    name: best.baseToken?.name ?? null,
    symbol: best.baseToken?.symbol ?? null,
    priceUsd: asNumber(best.priceUsd),
    priceNative: asNumber(best.priceNative),
    solPriceUsd,
  };
}
