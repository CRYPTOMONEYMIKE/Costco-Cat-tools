import {
  JUPITER_QUOTE,
  QUOTE_CACHE_TTL_MS,
  QUOTE_MIN_INTERVAL_MS,
  QUOTE_SLIPPAGE_BPS,
  QUOTE_TIMEOUT_MS,
  SOL_MINT,
} from '../constants';
import type { QuoteResult } from '../types';
import { fetchWithTimeout, isAbortError } from './http';
import { jupiterImpactToPercent } from './math';

export interface QuoteRequest {
  inputMint: string;
  outputMint: string;
  amount: string;
}

interface CacheEntry {
  expiresAt: number;
  result: QuoteResult;
}

const cache = new Map<string, CacheEntry>();
let lastQuoteAt = 0;
let queue: Promise<void> = Promise.resolve();

export function classifyQuoteResponse(status: number, body: unknown): QuoteResult {
  if (status === 400) {
    return { state: 'no_route', message: 'No sell route found (HTTP 400)' };
  }

  if (status === 200 && body && typeof body === 'object') {
    const record = body as Record<string, unknown>;
    const outAmount = record.outAmount;
    if (typeof outAmount === 'string' && /^\d+$/.test(outAmount)) {
      const routePlan = Array.isArray(record.routePlan) ? record.routePlan : [];
      const routeLabels = routePlan
        .map((step) => {
          if (!step || typeof step !== 'object') return null;
          const swapInfo = (step as { swapInfo?: { label?: unknown } }).swapInfo;
          return typeof swapInfo?.label === 'string' ? swapInfo.label : null;
        })
        .filter((label): label is string => Boolean(label));

      return {
        state: 'ok',
        outAmount,
        inAmount: typeof record.inAmount === 'string' ? record.inAmount : '',
        priceImpactPct: jupiterImpactToPercent(
          typeof record.priceImpactPct === 'string' || typeof record.priceImpactPct === 'number'
            ? record.priceImpactPct
            : 0,
        ),
        routeLabels,
      };
    }
  }

  return { state: 'failed', message: 'Quote failed or rate-limited (retry)' };
}

export function quoteCacheKey(request: QuoteRequest): string {
  return `${request.inputMint}:${request.outputMint}:${request.amount}`;
}

export function clearQuoteCache(): void {
  cache.clear();
  lastQuoteAt = 0;
}

export function getCachedQuote(request: QuoteRequest, now = Date.now()): QuoteResult | null {
  const hit = cache.get(quoteCacheKey(request));
  if (!hit) return null;
  if (hit.expiresAt <= now) {
    cache.delete(quoteCacheKey(request));
    return null;
  }
  return hit.result;
}

function remember(request: QuoteRequest, result: QuoteResult, now = Date.now()): void {
  if (result.state === 'failed') return;
  cache.set(quoteCacheKey(request), { result, expiresAt: now + QUOTE_CACHE_TTL_MS });
}

async function throttle(minIntervalMs: number): Promise<void> {
  const run = queue.then(async () => {
    const wait = Math.max(0, minIntervalMs - (Date.now() - lastQuoteAt));
    if (wait > 0) {
      await new Promise((resolve) => setTimeout(resolve, wait));
    }
    lastQuoteAt = Date.now();
  });
  queue = run.catch(() => undefined);
  await run;
}

export async function fetchJupiterQuote(
  request: QuoteRequest,
  options: {
    fetchImpl?: typeof fetch;
    timeoutMs?: number;
    minIntervalMs?: number;
    now?: () => number;
    signal?: AbortSignal;
  } = {},
): Promise<QuoteResult> {
  const cached = getCachedQuote(request, options.now?.() ?? Date.now());
  if (cached) return cached;

  const fetchImpl = options.fetchImpl ?? fetch;
  const timeoutMs = options.timeoutMs ?? QUOTE_TIMEOUT_MS;
  const minIntervalMs = options.minIntervalMs ?? QUOTE_MIN_INTERVAL_MS;

  await throttle(minIntervalMs);

  const cachedAfterWait = getCachedQuote(request, options.now?.() ?? Date.now());
  if (cachedAfterWait) return cachedAfterWait;

  const url = new URL(JUPITER_QUOTE);
  url.searchParams.set('inputMint', request.inputMint);
  url.searchParams.set('outputMint', request.outputMint);
  url.searchParams.set('amount', request.amount);
  url.searchParams.set('slippageBps', String(QUOTE_SLIPPAGE_BPS));

  try {
    const response = await fetchWithTimeout(
      fetchImpl,
      url.toString(),
      {
        method: 'GET',
        headers: { Accept: 'application/json' },
      },
      timeoutMs,
      options.signal,
    );
    let body: unknown = null;
    try {
      body = await response.json();
    } catch {
      body = null;
    }
    const result = classifyQuoteResponse(response.status, body);
    remember(request, result, options.now?.() ?? Date.now());
    return result;
  } catch (error) {
    if (options.signal?.aborted || isAbortError(error) && options.signal?.aborted) {
      throw error;
    }
    return { state: 'failed', message: 'Quote failed or rate-limited (retry)' };
  }
}

export function sellQuoteRequest(mint: string, rawAmount: string): QuoteRequest {
  return {
    inputMint: mint,
    outputMint: SOL_MINT,
    amount: rawAmount,
  };
}

export function buyQuoteRequest(mint: string, solLamports: string): QuoteRequest {
  return {
    inputMint: SOL_MINT,
    outputMint: mint,
    amount: solLamports,
  };
}
