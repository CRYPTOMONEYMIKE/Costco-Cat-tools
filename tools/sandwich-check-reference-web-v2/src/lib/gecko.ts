import { GECKO_BASE, RPC_TIMEOUT_MS } from "./constants";
import type { PriceContext } from "./types";

type GeckoTokenResponse = {
  data?: {
    attributes?: {
      name?: string;
      symbol?: string;
      price_usd?: string | null;
    };
  };
};

type GeckoPoolResponse = {
  data?: {
    attributes?: {
      name?: string;
      address?: string;
      base_token_price_usd?: string | null;
    };
    relationships?: {
      base_token?: { data?: { id?: string } };
    };
  };
};

type GeckoPoolList = {
  data?: Array<{
    attributes?: {
      name?: string;
      address?: string;
    };
  }>;
};

async function geckoGet<T>(path: string, signal?: AbortSignal): Promise<T | null> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), RPC_TIMEOUT_MS);
  const onAbort = () => controller.abort();
  if (signal) {
    if (signal.aborted) controller.abort();
    else signal.addEventListener("abort", onAbort, { once: true });
  }
  try {
    const response = await fetch(`${GECKO_BASE}${path}`, {
      headers: { Accept: "application/json" },
      signal: controller.signal,
    });
    if (!response.ok) return null;
    return (await response.json()) as T;
  } catch {
    return null;
  } finally {
    clearTimeout(timer);
    signal?.removeEventListener("abort", onAbort);
  }
}

function parseUsd(value: string | null | undefined): number | null {
  if (!value) return null;
  const amount = Number(value);
  return Number.isFinite(amount) ? amount : null;
}

export async function fetchSolUsd(signal?: AbortSignal): Promise<number | null> {
  const token = await geckoGet<GeckoTokenResponse>(
    "/tokens/So11111111111111111111111111111111111111112",
    signal,
  );
  return parseUsd(token?.data?.attributes?.price_usd ?? null);
}

export async function resolvePoolOrToken(
  address: string,
  signal?: AbortSignal,
): Promise<{ scanAddress: string; context: PriceContext }> {
  const pool = await geckoGet<GeckoPoolResponse>(`/pools/${address}`, signal);
  if (pool?.data?.attributes?.address) {
    return {
      scanAddress: pool.data.attributes.address,
      context: {
        name: pool.data.attributes.name ?? null,
        symbol: null,
        priceUsd: parseUsd(pool.data.attributes.base_token_price_usd ?? null),
        poolAddress: pool.data.attributes.address,
        poolName: pool.data.attributes.name ?? null,
      },
    };
  }

  const token = await geckoGet<GeckoTokenResponse>(`/tokens/${address}`, signal);
  const pools = await geckoGet<GeckoPoolList>(`/tokens/${address}/pools?page=1`, signal);
  const topPool = pools?.data?.[0]?.attributes?.address ?? null;

  return {
    scanAddress: topPool ?? address,
    context: {
      name: token?.data?.attributes?.name ?? null,
      symbol: token?.data?.attributes?.symbol ?? null,
      priceUsd: parseUsd(token?.data?.attributes?.price_usd ?? null),
      poolAddress: topPool,
      poolName: pools?.data?.[0]?.attributes?.name ?? null,
    },
  };
}

