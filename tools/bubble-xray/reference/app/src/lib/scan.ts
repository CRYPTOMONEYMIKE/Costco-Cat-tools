import { analyzeHolders } from "./clusters";
import { dexTokenUrl, summarizeDexMarket } from "./dexscreener";
import type {
  DexResponse,
  InsiderNetwork,
  MarketSummary,
  RugReport,
  ScanResult,
} from "./types";

export function rugcheckReportUrl(mint: string): string {
  return `https://api.rugcheck.xyz/v1/tokens/${encodeURIComponent(mint)}/report`;
}

export function rugcheckGraphUrl(mint: string): string {
  return `https://api.rugcheck.xyz/v1/tokens/${encodeURIComponent(mint)}/insiders/graph`;
}

async function fetchJson<T>(url: string, signal: AbortSignal): Promise<T> {
  const response = await fetch(url, {
    signal,
    headers: { Accept: "application/json" },
  });
  if (!response.ok) {
    throw new Error(`Request failed (${response.status})`);
  }
  return (await response.json()) as T;
}

function tokenName(report: RugReport | null, marketName?: string | null): string {
  return report?.tokenMeta?.name || report?.fileMeta?.name || marketName || "Unknown token";
}

function tokenSymbol(report: RugReport | null, marketSymbol?: string | null): string {
  return report?.tokenMeta?.symbol || report?.fileMeta?.symbol || marketSymbol || "TOKEN";
}

function emptyMarket(): MarketSummary {
  return {
    priceUsd: null,
    liquidityUsd: 0,
    marketCap: null,
    volume24h: null,
    pairCount: 0,
    dexId: null,
    pairAddress: null,
  };
}

export async function scanLiveMint(mint: string, signal: AbortSignal): Promise<ScanResult> {
  const warnings: string[] = [];
  const [reportResult, graphResult, dexResult] = await Promise.allSettled([
    fetchJson<RugReport>(rugcheckReportUrl(mint), signal),
    fetchJson<InsiderNetwork[] | { error?: string }>(rugcheckGraphUrl(mint), signal),
    fetchJson<DexResponse>(dexTokenUrl(mint), signal),
  ]);

  if (signal.aborted) {
    throw new DOMException("Scan aborted", "AbortError");
  }

  let report: RugReport | null = null;
  if (reportResult.status === "fulfilled") {
    report = reportResult.value;
  } else if (reportResult.reason instanceof DOMException && reportResult.reason.name === "AbortError") {
    throw reportResult.reason;
  } else {
    warnings.push("RugCheck report could not be loaded. Holder data may be missing.");
  }

  let graph: InsiderNetwork[] = [];
  let graphFailed = false;
  if (graphResult.status === "fulfilled") {
    if (Array.isArray(graphResult.value)) {
      graph = graphResult.value;
    } else {
      graphFailed = true;
      warnings.push("Insider graph could not be loaded. Linked clusters may be incomplete.");
    }
  } else if (graphResult.reason instanceof DOMException && graphResult.reason.name === "AbortError") {
    throw graphResult.reason;
  } else {
    graphFailed = true;
    warnings.push("Insider graph could not be loaded. Linked clusters may be incomplete.");
  }

  let market = emptyMarket();
  let dexName: string | null = null;
  let dexSymbol: string | null = null;
  if (dexResult.status === "fulfilled") {
    market = summarizeDexMarket(dexResult.value, mint);
    const matched = (dexResult.value.pairs ?? []).find(
      (pair) => pair.chainId === "solana" && pair.baseToken?.address === mint,
    );
    dexName = matched?.baseToken?.name ?? null;
    dexSymbol = matched?.baseToken?.symbol ?? null;
    if (market.pairCount === 0) {
      warnings.push("DexScreener had no Solana pair with this mint as the base token.");
    } else if (market.liquidityUsd <= 0) {
      warnings.push("Matched pairs report zero liquidity.");
    }
  } else if (dexResult.reason instanceof DOMException && dexResult.reason.name === "AbortError") {
    throw dexResult.reason;
  } else {
    warnings.push("DexScreener market data could not be loaded.");
  }

  if (!report && market.pairCount === 0) {
    throw new Error("Live scan failed. Try a preset, or retry in a moment if a free API is rate-limiting.");
  }

  const holdersMissing = !report?.topHolders || report.topHolders.length === 0;
  if (holdersMissing) {
    warnings.push("No top holders were returned for this mint.");
  }

  const analysis = analyzeHolders(report, graph);
  return {
    mint,
    source: "live",
    scannedAt: new Date().toISOString(),
    name: tokenName(report, dexName),
    symbol: tokenSymbol(report, dexSymbol),
    report,
    graph,
    market,
    analysis,
    warnings,
    graphEmpty: graph.length === 0,
    graphFailed,
    holdersMissing,
  };
}
