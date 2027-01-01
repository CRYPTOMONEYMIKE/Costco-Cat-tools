import type { DexPair, RugRisk, RugSummary } from "../types";

export class ApiError extends Error {
  readonly kind: "network" | "http" | "parse" | "timeout" | "rate_limit";
  readonly status: number | null;

  constructor(kind: ApiError["kind"], message: string, status: number | null = null) {
    super(message);
    this.name = "ApiError";
    this.kind = kind;
    this.status = status;
  }
}

export interface FetchJsonOptions {
  fetchImpl?: typeof fetch;
  timeoutMs?: number;
  signal?: AbortSignal;
}

export async function fetchJson<T>(url: string, options: FetchJsonOptions = {}): Promise<T> {
  const fetchImpl = options.fetchImpl ?? fetch;
  const timeoutMs = options.timeoutMs ?? 12_000;
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  const onAbort = () => controller.abort();
  options.signal?.addEventListener("abort", onAbort);

  try {
    const response = await fetchImpl(url, {
      method: "GET",
      headers: { Accept: "application/json" },
      signal: controller.signal,
    });
    if (response.status === 429) {
      throw new ApiError("rate_limit", "The public data service asked us to slow down. Try again in a minute.", 429);
    }
    if (!response.ok) {
      throw new ApiError("http", `Public lookup failed (${response.status}).`, response.status);
    }
    try {
      return (await response.json()) as T;
    } catch {
      throw new ApiError("parse", "The public lookup returned data we could not read.", response.status);
    }
  } catch (error) {
    if (error instanceof ApiError) throw error;
    if (error instanceof DOMException && error.name === "AbortError") {
      throw new ApiError("timeout", "The public lookup took too long. Check your connection and try again.");
    }
    throw new ApiError("network", "Could not reach the public lookup service. Check your connection and try again.");
  } finally {
    clearTimeout(timer);
    options.signal?.removeEventListener("abort", onAbort);
  }
}

export function dexSearchUrl(query: string): string {
  return `https://api.dexscreener.com/latest/dex/search?q=${encodeURIComponent(query)}`;
}

export function dexTokensUrl(mint: string): string {
  return `https://api.dexscreener.com/latest/dex/tokens/${encodeURIComponent(mint)}`;
}

export function rugcheckReportUrl(mint: string): string {
  return `https://api.rugcheck.xyz/v1/tokens/${encodeURIComponent(mint)}/report`;
}

function asRecord(value: unknown): Record<string, unknown> | null {
  return value && typeof value === "object" ? (value as Record<string, unknown>) : null;
}

function asString(value: unknown): string | null {
  return typeof value === "string" && value.trim() ? value : null;
}

function asNumber(value: unknown): number | null {
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}

function authorityActive(value: unknown): boolean {
  if (value == null) return false;
  if (typeof value === "string") return value.length > 0 && value !== "null";
  if (typeof value === "object") return true;
  return Boolean(value);
}

export function parseDexPairs(payload: unknown): DexPair[] {
  const record = asRecord(payload);
  const pairs = record?.pairs;
  if (!Array.isArray(pairs)) return [];
  return pairs.filter((item) => item && typeof item === "object") as DexPair[];
}

export function parseRugReport(payload: unknown, mint: string): RugSummary {
  const record = asRecord(payload) ?? {};
  const token = asRecord(record.token);
  const meta = asRecord(record.tokenMeta);
  const verification = asRecord(record.verification);
  const risksRaw = Array.isArray(record.risks) ? record.risks : [];
  const risks: RugRisk[] = risksRaw
    .map((item) => asRecord(item))
    .filter((item): item is Record<string, unknown> => Boolean(item))
    .map((item) => ({
      name: asString(item.name) ?? "Unknown risk",
      level: asString(item.level) ?? "warn",
      description: asString(item.description) ?? "",
      score: asNumber(item.score) ?? 0,
    }));

  const mintAuthority = record.mintAuthority ?? token?.mintAuthority;
  const freezeAuthority = record.freezeAuthority ?? token?.freezeAuthority;
  const copycatFlag = risks.some((risk) => /copycat/i.test(risk.name) || /copycat/i.test(risk.description));
  const insiderFlag =
    risks.some((risk) => /insider|single holder|holder/i.test(risk.name)) ||
    (Array.isArray(record.insiderNetworks) && record.insiderNetworks.length > 0) ||
    record.graphInsidersDetected === true;
  const dangerFlag = risks.some((risk) => risk.level === "danger");

  return {
    mint: asString(record.mint) ?? mint,
    creator: asString(record.creator),
    score: asNumber(record.score),
    scoreNormalised: asNumber(record.score_normalised),
    risks,
    mintAuthorityActive: authorityActive(mintAuthority),
    freezeAuthorityActive: authorityActive(freezeAuthority),
    mutableMetadata: meta?.mutable === true,
    jupVerified: verification?.jup_verified === true || verification?.jup_strict === true,
    name: asString(meta?.name),
    symbol: asString(meta?.symbol),
    totalMarketLiquidity: asNumber(record.totalMarketLiquidity),
    copycatFlag,
    insiderFlag,
    dangerFlag,
  };
}

export async function fetchDexSearch(query: string, options: FetchJsonOptions = {}): Promise<DexPair[]> {
  const payload = await fetchJson<unknown>(dexSearchUrl(query), options);
  return parseDexPairs(payload);
}

export async function fetchDexToken(mint: string, options: FetchJsonOptions = {}): Promise<DexPair[]> {
  const payload = await fetchJson<unknown>(dexTokensUrl(mint), options);
  return parseDexPairs(payload);
}

export async function fetchRugReport(mint: string, options: FetchJsonOptions = {}): Promise<RugSummary> {
  const payload = await fetchJson<unknown>(rugcheckReportUrl(mint), options);
  return parseRugReport(payload, mint);
}
