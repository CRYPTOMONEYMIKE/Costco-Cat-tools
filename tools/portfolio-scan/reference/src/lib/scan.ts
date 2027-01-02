import { WRAPPED_SOL_MINT } from "./constants";
import { emptyMarket } from "./dexscreener";
import { dropZeroBalanceHoldings, filterDustAndCap, holdingValueUsd, isZeroBalance, type PricedHolding } from "./dust";
import { countUnpricedKept, loadInitialMarkets, retryUnresolvedMarkets, type DexLookup } from "./marketLoad";
import { classifyHolding } from "./risk";
import { fetchJson, fetchWalletHoldings } from "./rpc";
import {
  mapRugcheckReport,
  rugcheckReportUrl,
  rugcheckSummaryUrl,
  unavailableRugcheck,
  type RugcheckReportLike,
} from "./rugcheck";
import { assembleScanResult } from "./score";
import { dexscreenerUrl, normalizeDexPayload } from "./dexscreener";
import type { DexMarket, PortfolioScanResult, RugcheckSummary, ScoredToken, TokenHoldingInput } from "./types";

function dexLookup(signal: AbortSignal): DexLookup {
  return async (mints) => {
    const path = mints.join(",");
    const payload = await fetchJson<unknown>(
      [`/api/dexscreener?mints=${encodeURIComponent(path)}`, dexscreenerUrl(mints)],
      signal,
    );
    return normalizeDexPayload(payload);
  };
}

async function loadOneRugcheck(mint: string, signal: AbortSignal): Promise<RugcheckSummary> {
  try {
    const report = await fetchJson<RugcheckReportLike>(
      [`/api/rugcheck?mint=${encodeURIComponent(mint)}`, rugcheckReportUrl(mint), rugcheckSummaryUrl(mint)],
      signal,
    );
    return mapRugcheckReport(mint, report);
  } catch (error) {
    if (signal.aborted) throw error;
    return unavailableRugcheck(mint);
  }
}

async function mapPool<T, R>(
  items: T[],
  limit: number,
  worker: (item: T) => Promise<R>,
  signal: AbortSignal,
): Promise<R[]> {
  const out: R[] = new Array(items.length);
  let next = 0;
  async function run(): Promise<void> {
    while (next < items.length) {
      if (signal.aborted) throw new DOMException("Aborted", "AbortError");
      const index = next;
      next += 1;
      out[index] = await worker(items[index]!);
    }
  }
  const runners = Array.from({ length: Math.min(limit, items.length) }, () => run());
  await Promise.all(runners);
  return out;
}

function mergeHoldingMeta(holding: TokenHoldingInput, market: DexMarket | undefined): TokenHoldingInput {
  return {
    ...holding,
    symbol: market?.symbol || holding.symbol,
    name: market?.name || holding.name,
  };
}

function priceHoldings(holdings: TokenHoldingInput[], markets: Map<string, DexMarket>): PricedHolding[] {
  return holdings.map((holding) => {
    const market = markets.get(holding.mint);
    const priceUsd = market?.priceUsd ?? null;
    return {
      ...mergeHoldingMeta(holding, market),
      priceUsd,
      valueUsd: holdingValueUsd(holding.amount, priceUsd),
      liquidityUsd: market?.liquidityUsd ?? null,
    };
  });
}

export async function scanLiveWallet(wallet: string, signal: AbortSignal): Promise<PortfolioScanResult> {
  const notes: string[] = [
    "Live scans send the public wallet address to this app's read-only proxy, which queries Solana RPC, DexScreener, and RugCheck. If that proxy is unavailable, the browser may contact those public APIs directly.",
  ];
  const raw = await fetchWalletHoldings(wallet, signal);
  const zeroCount = raw.filter((holding) => isZeroBalance(holding.amount)).length;
  const candidates = dropZeroBalanceHoldings(raw);
  const lookup = dexLookup(signal);
  const lookupMints = [...new Set(candidates.map((holding) => holding.mint))];
  if (candidates.some((holding) => holding.program === "native") && !lookupMints.includes(WRAPPED_SOL_MINT)) {
    lookupMints.push(WRAPPED_SOL_MINT);
  }

  const initial = await loadInitialMarkets(lookupMints, lookup);
  const markets = initial.markets;
  let rateLimited = initial.rateLimited;

  const pricedCandidates = priceHoldings(candidates, markets);
  const filtered = filterDustAndCap(pricedCandidates);
  filtered.skippedDust += zeroCount;
  filtered.accountsSeen = raw.length;

  if (!rateLimited) {
    const retry = await retryUnresolvedMarkets(
      filtered.kept.map((holding) => holding.mint),
      markets,
      lookup,
    );
    rateLimited = retry.rateLimited;
  }

  if (filtered.kept.length === 0) {
    notes.push("No holdings remained after dust and spam filtering.");
  }
  if (rateLimited) {
    notes.push("DexScreener rate-limited the scan, so remaining retries stopped and unverified mints were left unpriced.");
  }

  const kept = priceHoldings(filtered.kept, markets);
  const unpriced = countUnpricedKept(kept, markets);
  if (unpriced > 0) {
    notes.push(`${unpriced} mint${unpriced === 1 ? "" : "s"} stayed unpriced after DexScreener retries and were not marked dead.`);
  }

  const rugs = await mapPool(kept, 3, (holding) => loadOneRugcheck(holding.mint, signal), signal);
  const unavailable = rugs.filter((r) => !r.available).length;
  if (unavailable > 0) {
    notes.push(`${unavailable} token${unavailable === 1 ? "" : "s"} show an honest RugCheck unavailable badge.`);
  }

  const tokens: ScoredToken[] = kept.map((holding, index) => {
    const market = markets.get(holding.mint) ?? emptyMarket(holding.mint, false);
    const rug = rugs[index] ?? unavailableRugcheck(holding.mint);
    const classified = classifyHolding({ holding, market, rug });
    return {
      mint: holding.mint,
      symbol: holding.symbol,
      name: holding.name,
      amount: holding.amount,
      decimals: holding.decimals,
      program: holding.program,
      simulated: false,
      priceUsd: holding.priceUsd,
      valueUsd: holding.valueUsd,
      liquidityUsd: classified.liquidityUsd,
      lpLockedPct: rug.lpLockedPct,
      bucket: classified.bucket,
      flags: classified.flags,
      reasons: classified.reasons,
      pairUrl: market?.url ?? null,
      rugcheckAvailable: rug.available,
    };
  });

  return assembleScanResult({
    source: "live",
    wallet,
    presetId: null,
    presetName: null,
    tokens,
    stats: {
      accountsSeen: filtered.accountsSeen,
      scanned: tokens.length,
      skippedDust: filtered.skippedDust,
      skippedOverflow: filtered.skippedOverflow,
    },
    notes,
  });
}
