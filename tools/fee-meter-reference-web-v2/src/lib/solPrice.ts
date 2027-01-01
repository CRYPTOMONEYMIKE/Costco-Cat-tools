export const SOL_MINT = "So11111111111111111111111111111111111111112";
export const FALLBACK_SOL_PRICE_USD = 59.06;
export const DEXSCREENER_SOL_URL = `https://api.dexscreener.com/latest/dex/tokens/${SOL_MINT}`;

interface DexPair {
  chainId?: string;
  priceUsd?: string;
  liquidity?: { usd?: number };
  baseToken?: { symbol?: string };
  quoteToken?: { symbol?: string };
}

export const SOL_PRICE_FETCH_TIMEOUT_MS = 7000;

interface DexScreenerResponse {
  pairs?: DexPair[] | null;
}

function isSolQuotePair(pair: DexPair): boolean {
  const base = pair.baseToken?.symbol?.toUpperCase();
  const quote = pair.quoteToken?.symbol?.toUpperCase();
  return base === "SOL" && (quote === "USDC" || quote === "USDT");
}

function bestPriceFromPairs(pairs: DexPair[]): number | null {
  let bestPrice: number | null = null;
  let bestLiquidity = -1;

  for (const pair of pairs) {
    if (!isSolQuotePair(pair)) {
      continue;
    }
    const price = Number(pair.priceUsd);
    const liquidity = pair.liquidity?.usd ?? 0;
    if (!Number.isFinite(price) || price <= 0) {
      continue;
    }
    if (liquidity > bestLiquidity) {
      bestLiquidity = liquidity;
      bestPrice = price;
    }
  }

  return bestPrice;
}

export function pickSolPriceUsd(payload: DexScreenerResponse): number | null {
  const pairs = payload.pairs ?? [];
  const solanaPairs = pairs.filter(
    (pair) => pair.chainId?.toLowerCase() === "solana",
  );
  if (solanaPairs.length > 0) {
    const solanaPrice = bestPriceFromPairs(solanaPairs);
    if (solanaPrice !== null) {
      return solanaPrice;
    }
  }
  return bestPriceFromPairs(pairs);
}

export async function fetchSolPriceUsd(
  fetchImpl: typeof fetch = fetch,
  timeoutMs = SOL_PRICE_FETCH_TIMEOUT_MS,
): Promise<number | null> {
  const controller = new AbortController();
  const timer = setTimeout(() => {
    controller.abort();
  }, timeoutMs);

  try {
    const response = await fetchImpl(DEXSCREENER_SOL_URL, {
      method: "GET",
      headers: { Accept: "application/json" },
      signal: controller.signal,
    });
    if (!response.ok) {
      return null;
    }
    const payload = (await response.json()) as DexScreenerResponse;
    return pickSolPriceUsd(payload);
  } finally {
    clearTimeout(timer);
  }
}
