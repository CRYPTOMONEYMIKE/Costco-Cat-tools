import { DEXSCREENER_SOL, SOL_USD_FALLBACK } from "./constants";

export interface SolPrice {
  usd: number;
  source: "dexscreener" | "fallback";
  pair: string | null;
}

interface DexPair {
  chainId?: string;
  dexId?: string;
  priceUsd?: string;
  liquidity?: { usd?: number };
  quoteToken?: { symbol?: string };
  baseToken?: { symbol?: string; address?: string };
}

export function pickSolUsdcPrice(pairs: DexPair[]): { usd: number; pair: string } | null {
  const candidates = pairs
    .filter((pair) => pair.chainId === "solana")
    .filter((pair) => (pair.quoteToken?.symbol ?? "").toUpperCase() === "USDC")
    .map((pair) => ({
      usd: Number(pair.priceUsd),
      liquidity: pair.liquidity?.usd ?? 0,
      pair: `${pair.dexId ?? "dex"} SOL/USDC`,
    }))
    .filter((pair) => Number.isFinite(pair.usd) && pair.usd > 0)
    .sort((a, b) => b.liquidity - a.liquidity);
  return candidates[0] ?? null;
}

export async function fetchSolUsd(
  fetchImpl: typeof fetch = fetch,
  signal?: AbortSignal,
): Promise<SolPrice> {
  try {
    const response = await fetchImpl(DEXSCREENER_SOL, {
      method: "GET",
      signal,
      headers: { accept: "application/json" },
    });
    if (!response.ok) throw new Error(`price http ${response.status}`);
    const body = (await response.json()) as { pairs?: DexPair[] };
    const picked = pickSolUsdcPrice(body.pairs ?? []);
    if (!picked) throw new Error("no SOL/USDC pair");
    return { usd: picked.usd, source: "dexscreener", pair: picked.pair };
  } catch {
    return { usd: SOL_USD_FALLBACK, source: "fallback", pair: null };
  }
}

export async function fetchMintPrices(
  mints: string[],
  fetchImpl: typeof fetch = fetch,
  signal?: AbortSignal,
): Promise<Record<string, number>> {
  const unique = [...new Set(mints)].slice(0, 30);
  if (unique.length === 0) return {};
  try {
    const url = `https://api.dexscreener.com/latest/dex/tokens/${unique.join(",")}`;
    const response = await fetchImpl(url, {
      method: "GET",
      signal,
      headers: { accept: "application/json" },
    });
    if (!response.ok) return {};
    const body = (await response.json()) as { pairs?: DexPair[] };
    const best: Record<string, { usd: number; liquidity: number }> = {};
    for (const pair of body.pairs ?? []) {
      if (pair.chainId !== "solana") continue;
      const mint = pair.baseToken?.address;
      const usd = Number(pair.priceUsd);
      const liquidity = pair.liquidity?.usd ?? 0;
      if (!mint || !Number.isFinite(usd) || usd <= 0) continue;
      if (!best[mint] || liquidity > best[mint].liquidity) {
        best[mint] = { usd, liquidity };
      }
    }
    return Object.fromEntries(Object.entries(best).map(([mint, row]) => [mint, row.usd]));
  } catch {
    return {};
  }
}
