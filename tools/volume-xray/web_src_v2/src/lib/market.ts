import { geckoNetworkId, isTokenAddress, normalizeAddress } from "./addresses";
import { LIMITED_TAPE_TRADES } from "./detectors";
import { mergeMarketPayloads, parseGeckoTrades, parseJsonSafe } from "./parse";
import type { MarketSnapshot, Trade } from "./types";

export const DEXSCREENER_SOLANA = (mint: string) =>
  `https://api.dexscreener.com/tokens/v1/solana/${encodeURIComponent(mint)}`;
export const DEXSCREENER_ANY = (mint: string) =>
  `https://api.dexscreener.com/latest/dex/tokens/${encodeURIComponent(mint)}`;
export const GECKO_TRADES = (network: string, pool: string) =>
  `https://api.geckoterminal.com/api/v2/networks/${encodeURIComponent(network)}/pools/${encodeURIComponent(pool)}/trades?trade_volume_in_usd_greater_than=0`;

function isAbortError(err: unknown): boolean {
  return Boolean(err && typeof err === "object" && "name" in err && (err as { name: string }).name === "AbortError");
}

async function fetchJson(url: string, timeoutMs = 12000, signal?: AbortSignal): Promise<unknown> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  const onAbort = () => controller.abort();
  signal?.addEventListener("abort", onAbort);
  try {
    if (signal?.aborted) throw new DOMException("Aborted", "AbortError");
    const res = await fetch(url, {
      method: "GET",
      signal: controller.signal,
      headers: { Accept: "application/json" },
    });
    if (!res.ok) throw new Error(`Request failed (${res.status})`);
    const text = await res.text();
    const json = parseJsonSafe(text);
    if (json == null) throw new Error("Malformed JSON");
    return json;
  } finally {
    clearTimeout(timer);
    signal?.removeEventListener("abort", onAbort);
  }
}

async function fetchJsonWithFallback(directUrl: string, fallbackUrl: string, signal?: AbortSignal): Promise<unknown> {
  try {
    return await fetchJson(directUrl, 12000, signal);
  } catch (err) {
    if (isAbortError(err) || signal?.aborted) throw err;
    return await fetchJson(fallbackUrl, 12000, signal);
  }
}

export async function fetchMarketSnapshot(mintRaw: string, signal?: AbortSignal): Promise<MarketSnapshot> {
  const mint = normalizeAddress(mintRaw);
  if (!isTokenAddress(mint)) {
    throw new Error("Paste a Solana mint or EVM token contract address.");
  }

  const payloads: unknown[] = [];
  const errors: string[] = [];

  const looksSolana = !mint.startsWith("0x");
  if (looksSolana) {
    try {
      payloads.push(
        await fetchJsonWithFallback(
          DEXSCREENER_SOLANA(mint),
          `/api/dexscreener?mint=${encodeURIComponent(mint)}&src=solana`,
          signal,
        ),
      );
    } catch (err) {
      if (isAbortError(err) || signal?.aborted) throw err;
      errors.push(err instanceof Error ? err.message : "DexScreener Solana lookup failed");
    }
  }

  try {
    payloads.push(
      await fetchJsonWithFallback(
        DEXSCREENER_ANY(mint),
        `/api/dexscreener?mint=${encodeURIComponent(mint)}&src=any`,
        signal,
      ),
    );
  } catch (err) {
    if (isAbortError(err) || signal?.aborted) throw err;
    errors.push(err instanceof Error ? err.message : "DexScreener lookup failed");
  }

  const snapshot = mergeMarketPayloads(payloads, mint);
  if (!snapshot) {
    throw new Error(errors[0] || "No DexScreener pool found for that address.");
  }
  return snapshot;
}

export async function fetchPoolTrades(chainId: string, poolAddress: string, signal?: AbortSignal): Promise<Trade[]> {
  const network = geckoNetworkId(chainId);
  const direct = GECKO_TRADES(network, poolAddress);
  const fallback = `/api/trades?network=${encodeURIComponent(network)}&pool=${encodeURIComponent(poolAddress)}`;
  const payload = await fetchJsonWithFallback(direct, fallback, signal);
  return parseGeckoTrades(payload);
}

export async function scanLiveToken(
  mint: string,
  signal?: AbortSignal,
): Promise<{
  market: MarketSnapshot;
  trades: Trade[];
  limitedTape: boolean;
}> {
  const market = await fetchMarketSnapshot(mint, signal);
  try {
    const trades = await fetchPoolTrades(market.chainId, market.pairAddress, signal);
    return { market, trades, limitedTape: trades.length < LIMITED_TAPE_TRADES };
  } catch (err) {
    if (isAbortError(err) || signal?.aborted) throw err;
    return { market, trades: [], limitedTape: true };
  }
}
