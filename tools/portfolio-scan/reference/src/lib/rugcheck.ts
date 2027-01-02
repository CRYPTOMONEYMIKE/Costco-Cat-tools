import { SYSTEM_PROGRAM_ID, TOKEN_2022_PROGRAM_ID } from "./constants";
import type { RugcheckSummary } from "./types";

export interface RugcheckRiskLike {
  name?: string;
  level?: string;
  description?: string;
  value?: string;
}

export interface RugcheckMarketLike {
  pubkey?: string;
  marketType?: string;
  liquidityA?: string;
  lp?: {
    lpLockedPct?: number | null;
    lpLockedUSD?: number | null;
    baseUSD?: number | null;
    quoteUSD?: number | null;
  } | null;
}

export interface RugcheckReportLike {
  mint?: string;
  tokenProgram?: string;
  mintAuthority?: unknown;
  freezeAuthority?: unknown;
  lpLockedPct?: number | null;
  score_normalised?: number | null;
  rugged?: boolean;
  risks?: RugcheckRiskLike[] | null;
  topHolders?: Array<{ pct?: number | null; insider?: boolean | null }> | null;
  transferFee?: { pct?: number | null; feeBps?: number | null } | number | null;
  token_extensions?: Record<string, unknown> | null;
  token?: {
    mintAuthority?: unknown;
    freezeAuthority?: unknown;
  } | null;
  markets?: RugcheckMarketLike[] | null;
  totalMarketLiquidity?: number | null;
}

function riskText(risks: RugcheckRiskLike[]): string {
  return risks.map((r) => `${r.name ?? ""} ${r.description ?? ""} ${r.value ?? ""}`).join(" | ").toLowerCase();
}

export function normalizeAuthority(value: unknown): string | null {
  if (value == null) return null;
  if (typeof value === "string") {
    const trimmed = value.trim();
    if (!trimmed || trimmed === SYSTEM_PROGRAM_ID) return null;
    return trimmed;
  }
  if (typeof value === "object") {
    const rec = value as Record<string, unknown>;
    for (const key of ["pubkey", "authority", "address", "mintAuthority", "freezeAuthority"]) {
      if (typeof rec[key] === "string") return normalizeAuthority(rec[key]);
    }
    // Full /report payloads often return the authority account object itself.
    // That object is not proof the mint/freeze authority is still active.
    return null;
  }
  return null;
}

function readAuthority(report: RugcheckReportLike, kind: "mint" | "freeze"): string | null {
  const tokenValue = kind === "mint" ? report.token?.mintAuthority : report.token?.freezeAuthority;
  const topValue = kind === "mint" ? report.mintAuthority : report.freezeAuthority;
  return normalizeAuthority(tokenValue) ?? normalizeAuthority(topValue);
}

function marketLiquidityUsd(market: RugcheckMarketLike): number {
  const base = market.lp?.baseUSD ?? 0;
  const quote = market.lp?.quoteUSD ?? 0;
  return (Number.isFinite(base) ? base : 0) + (Number.isFinite(quote) ? quote : 0);
}

export function readLpLockedPct(report: RugcheckReportLike): number | null {
  const markets = report.markets ?? [];
  const withLock = markets.filter((market) => typeof market.lp?.lpLockedPct === "number");
  if (withLock.length > 0) {
    const primary = [...withLock].sort((a, b) => marketLiquidityUsd(b) - marketLiquidityUsd(a))[0];
    const primaryLock = primary?.lp?.lpLockedPct;
    if (typeof primaryLock === "number") return primaryLock;
    const highest = Math.max(...withLock.map((market) => market.lp?.lpLockedPct ?? 0));
    return Number.isFinite(highest) ? highest : null;
  }
  return typeof report.lpLockedPct === "number" ? report.lpLockedPct : null;
}

function readExtensionAddress(extensions: Record<string, unknown> | null | undefined, keys: string[]): string | null {
  if (!extensions) return null;
  for (const key of keys) {
    const value = extensions[key];
    if (typeof value === "string" && value) return value;
    if (value && typeof value === "object") {
      const rec = value as Record<string, unknown>;
      for (const inner of ["delegate", "authority", "programId", "transferHookProgram", "address"]) {
        if (typeof rec[inner] === "string" && rec[inner]) return rec[inner] as string;
      }
    }
  }
  return null;
}

function readTransferFeeBps(report: RugcheckReportLike, risks: RugcheckRiskLike[]): number | null {
  if (typeof report.transferFee === "number" && Number.isFinite(report.transferFee)) {
    return report.transferFee;
  }
  if (report.transferFee && typeof report.transferFee === "object") {
    if (typeof report.transferFee.feeBps === "number") return report.transferFee.feeBps;
    if (typeof report.transferFee.pct === "number") return Math.round(report.transferFee.pct * 100);
  }
  const text = riskText(risks);
  const match = text.match(/transfer fee[^0-9]*([0-9]+(?:\.[0-9]+)?)\s*%/);
  if (match?.[1]) return Math.round(Number(match[1]) * 100);
  if (text.includes("transfer fee")) return 1;
  return null;
}

export function unavailableRugcheck(mint: string): RugcheckSummary {
  return {
    mint,
    available: false,
    tokenProgram: null,
    mintAuthority: null,
    freezeAuthority: null,
    lpLockedPct: null,
    scoreNormalised: null,
    rugged: false,
    risks: [],
    topHolderPct: null,
    top10Pct: null,
    transferFeeBps: null,
    permanentDelegate: null,
    transferHook: null,
    totalMarketLiquidity: null,
  };
}

export function mapRugcheckReport(mint: string, report: RugcheckReportLike | null | undefined): RugcheckSummary {
  if (!report) return unavailableRugcheck(mint);
  const risks = (report.risks ?? []).map((risk) => ({
    name: risk.name ?? "Unknown risk",
    level: risk.level ?? "warn",
    description: risk.description ?? "",
    value: risk.value ?? "",
  }));
  const holders = report.topHolders ?? [];
  const topHolderPct = holders[0]?.pct ?? null;
  const top10Pct = holders.length
    ? holders.slice(0, 10).reduce((sum, h) => sum + (h.pct ?? 0), 0)
    : null;
  const text = riskText(risks);
  const mintAuthority = readAuthority(report, "mint");
  const freezeAuthority = readAuthority(report, "freeze");
  const permanentDelegate =
    readExtensionAddress(report.token_extensions ?? null, [
      "permanentDelegate",
      "permanent_delegate",
      "PermanentDelegate",
    ]) ?? (text.includes("permanent delegate") ? "detected" : null);
  const transferHook =
    readExtensionAddress(report.token_extensions ?? null, ["transferHook", "transfer_hook", "TransferHook"]) ??
    (text.includes("transfer hook") ? "detected" : null);

  return {
    mint,
    available: true,
    tokenProgram: report.tokenProgram ?? null,
    mintAuthority: mintAuthority || (text.includes("mint authority") && !text.includes("mint authority disabled") ? "active" : null),
    freezeAuthority:
      freezeAuthority || (text.includes("freeze authority") && !text.includes("freeze authority disabled") ? "active" : null),
    lpLockedPct: readLpLockedPct(report),
    scoreNormalised: typeof report.score_normalised === "number" ? report.score_normalised : null,
    rugged: Boolean(report.rugged) || text.includes("rugged") || text.includes("liquidity removed"),
    risks,
    topHolderPct,
    top10Pct,
    transferFeeBps: readTransferFeeBps(report, risks),
    permanentDelegate,
    transferHook,
    totalMarketLiquidity:
      typeof report.totalMarketLiquidity === "number" ? report.totalMarketLiquidity : null,
  };
}

export function isToken2022Program(program: string | null | undefined): boolean {
  return program === TOKEN_2022_PROGRAM_ID;
}

export function rugcheckSummaryUrl(mint: string): string {
  return `https://api.rugcheck.xyz/v1/tokens/${encodeURIComponent(mint)}/report/summary`;
}

export function rugcheckReportUrl(mint: string): string {
  return `https://api.rugcheck.xyz/v1/tokens/${encodeURIComponent(mint)}/report`;
}
