import { CA_REGEX, isValidSolanaCa } from "./base58";
import { clipText } from "./format";
import { demoCardForMint } from "./demos";
import { scoreSnapshot } from "./scoring";
import type { PairSnapshot, ScanResult } from "./types";
import { validateScanInput } from "./validate";

export { validateScanInput };

export const LOOKUP_TIMEOUT_MS = 10_000;
export const DEXSCREENER_TOKEN_URL = "https://api.dexscreener.com/latest/dex/tokens";
export const NO_SOLANA_BASE_PAIR =
  "No Solana base pair found for this contract address";

export interface ScanOptions {
  fetchImpl?: typeof fetch;
  timeoutMs?: number;
  now?: number;
  signal?: AbortSignal;
}

interface DexToken {
  address?: string;
  name?: string;
  symbol?: string;
}

export interface DexPair {
  chainId?: string;
  dexId?: string;
  pairAddress?: string;
  baseToken?: DexToken;
  quoteToken?: DexToken;
  liquidity?: { usd?: number };
  fdv?: number;
  marketCap?: number;
  pairCreatedAt?: number;
  volume?: { h1?: number; h24?: number };
  txns?: {
    h1?: { buys?: number; sells?: number };
    h24?: { buys?: number; sells?: number };
  };
  priceChange?: { m5?: number; h1?: number; h24?: number };
}

export function buildDexScreenerUrl(ca: string): string {
  if (!CA_REGEX.test(ca) || !isValidSolanaCa(ca)) {
    throw new Error("Refusing lookup for an invalid contract address.");
  }
  return `${DEXSCREENER_TOKEN_URL}/${encodeURIComponent(ca)}`;
}

export function isAllowedDexScreenerUrl(url: string): boolean {
  return /^https:\/\/api\.dexscreener\.com\/latest\/dex\/tokens\/[1-9A-HJ-NP-Za-km-z]{32,44}$/.test(url);
}

export function asNumber(value: unknown): number | null {
  return typeof value === "number" && Number.isFinite(value) && value >= 0 ? value : null;
}

export function asSignedNumber(value: unknown): number | null {
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}

export function pickTopPair(mint: string, pairs: DexPair[]): { pair: DexPair | null; count: number } {
  const matching = pairs.filter(
    (pair) =>
      (pair.chainId ?? "").toLowerCase() === "solana" && pair.baseToken?.address === mint,
  );
  const ranked = [...matching].sort(
    (a, b) => (asNumber(b.liquidity?.usd) ?? 0) - (asNumber(a.liquidity?.usd) ?? 0),
  );
  return { pair: ranked[0] ?? null, count: matching.length };
}

export function snapshotFromPairs(mint: string, pairs: DexPair[], fetchedAt: string): PairSnapshot | null {
  const { pair, count } = pickTopPair(mint, pairs);
  if (!pair) return null;
  const token = pair.baseToken;
  const quote = pair.quoteToken;
  const notes: string[] = [];
  if (count > 1) {
    notes.push(`Multiple pools found (${count}). Showing the top pair by USD liquidity.`);
  }

  return {
    mint,
    name: clipText(token?.name || "Unknown token", 48),
    symbol: clipText(token?.symbol || "UNKNOWN", 16),
    source: "live",
    pairAddress: pair.pairAddress ?? "",
    dexId: clipText(pair.dexId || "unknown", 24),
    quoteSymbol: clipText(quote?.symbol || "QUOTE", 16),
    liquidityUsd: asNumber(pair.liquidity?.usd),
    fdvUsd: asNumber(pair.fdv) ?? asNumber(pair.marketCap),
    pairCreatedAt: asNumber(pair.pairCreatedAt),
    volumeH1: asNumber(pair.volume?.h1),
    volumeH24: asNumber(pair.volume?.h24),
    buysH1: asNumber(pair.txns?.h1?.buys),
    sellsH1: asNumber(pair.txns?.h1?.sells),
    buysH24: asNumber(pair.txns?.h24?.buys),
    sellsH24: asNumber(pair.txns?.h24?.sells),
    priceChangeM5: asSignedNumber(pair.priceChange?.m5),
    priceChangeH1: asSignedNumber(pair.priceChange?.h1),
    priceChangeH24: asSignedNumber(pair.priceChange?.h24),
    pairCount: count,
    notes,
    fetchedAt,
  };
}

async function fetchDexJson(
  url: string,
  fetchImpl: typeof fetch,
  timeoutMs: number,
  externalSignal?: AbortSignal,
): Promise<{ ok: true; data: { pairs?: DexPair[] | null } } | { ok: false; error: string }> {
  if (!isAllowedDexScreenerUrl(url)) {
    return { ok: false, error: "blocked" };
  }
  if (externalSignal?.aborted) {
    return { ok: false, error: "aborted" };
  }
  const controller = new AbortController();
  const onExternalAbort = () => controller.abort();
  externalSignal?.addEventListener("abort", onExternalAbort, { once: true });
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    const response = await fetchImpl(url, {
      signal: controller.signal,
      headers: { Accept: "application/json" },
    });
    if (response.status === 429) {
      return { ok: false, error: "rate-limit" };
    }
    if (!response.ok) {
      return { ok: false, error: `HTTP ${response.status}` };
    }
    return { ok: true, data: (await response.json()) as { pairs?: DexPair[] | null } };
  } catch (error) {
    if (externalSignal?.aborted) return { ok: false, error: "aborted" };
    const aborted = error instanceof Error && error.name === "AbortError";
    if (aborted) return { ok: false, error: "timed out" };
    return { ok: false, error: "offline" };
  } finally {
    clearTimeout(timer);
    externalSignal?.removeEventListener("abort", onExternalAbort);
  }
}

function errorMessage(code: string): string {
  if (code === "rate-limit") {
    return "DexScreener rate-limited this browser. Wait a moment, then scan again.";
  }
  if (code === "timed out") {
    return "The live scan timed out after 10 seconds. Check your connection and try again.";
  }
  if (code === "offline") {
    return "This browser looks offline, or DexScreener could not be reached. No score was computed.";
  }
  if (code === "blocked") {
    return "The lookup URL was blocked because it was not the public DexScreener token endpoint.";
  }
  if (code === "aborted") {
    return "This scan was cancelled.";
  }
  return `DexScreener returned ${code}. Try again in a moment, or use a FICTIONAL DEMO button.`;
}

export async function scanContract(raw: string, options: ScanOptions = {}): Promise<ScanResult> {
  const validated = validateScanInput(raw);
  if (!validated.ok) {
    return { ok: false, error: validated.error, notes: [], stopped: validated.stopped };
  }

  const now = options.now ?? Date.now();
  const demo = demoCardForMint(validated.mint, now);
  if (demo) return { ok: true, card: demo };

  const url = buildDexScreenerUrl(validated.mint);
  const fetchImpl = options.fetchImpl ?? fetch;
  const timeoutMs = options.timeoutMs ?? LOOKUP_TIMEOUT_MS;
  const fetched = await fetchDexJson(url, fetchImpl, timeoutMs, options.signal);
  if (!fetched.ok) {
    return { ok: false, error: errorMessage(fetched.error), notes: [] };
  }

  const pairs = fetched.data.pairs ?? [];
  if (!Array.isArray(pairs) || pairs.length === 0) {
    return {
      ok: false,
      error: "DexScreener found no trading pairs for this contract. It may be too new, unlisted, or mistyped.",
      notes: [],
    };
  }

  const snapshot = snapshotFromPairs(validated.mint, pairs, new Date(now).toISOString());
  if (!snapshot) {
    return {
      ok: false,
      error: NO_SOLANA_BASE_PAIR,
      notes: [],
    };
  }

  return { ok: true, card: scoreSnapshot(snapshot, now) };
}
