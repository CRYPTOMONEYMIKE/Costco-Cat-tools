export type QueryKind = "empty" | "mint" | "ticker" | "blocked" | "invalid";

export interface ClassifiedQuery {
  kind: QueryKind;
  raw: string;
  normalized: string;
  display: string;
}

export interface DexTokenRef {
  address: string;
  name: string;
  symbol: string;
}

export interface DexPair {
  chainId?: string;
  dexId?: string;
  url?: string;
  pairAddress?: string;
  baseToken?: DexTokenRef;
  quoteToken?: DexTokenRef;
  liquidity?: { usd?: number | null } | null;
  volume?: { h24?: number | null } | null;
  pairCreatedAt?: number | null;
  info?: {
    websites?: Array<{ url?: string }>;
    socials?: Array<{ url?: string; type?: string }>;
  } | null;
}

export interface RugRisk {
  name: string;
  level: string;
  description: string;
  score: number;
}

export interface RugSummary {
  mint: string;
  creator: string | null;
  score: number | null;
  scoreNormalised: number | null;
  risks: RugRisk[];
  mintAuthorityActive: boolean;
  freezeAuthorityActive: boolean;
  mutableMetadata: boolean;
  jupVerified: boolean;
  name: string | null;
  symbol: string | null;
  totalMarketLiquidity: number | null;
  copycatFlag: boolean;
  insiderFlag: boolean;
  dangerFlag: boolean;
}

export interface TokenSnapshot {
  mint: string;
  symbol: string;
  name: string;
  liquidityUsd: number;
  volume24h: number;
  pairCreatedAt: number | null;
  pairCount: number;
  hasSocials: boolean;
  hasWebsite: boolean;
  dexUrl: string | null;
  rug: RugSummary | null;
  rugError: string | null;
}

export type TokenRole = "original" | "clone" | "related";

export interface RankedToken extends TokenSnapshot {
  score: number;
  role: TokenRole;
  warnings: string[];
}

export interface CreatorGroup {
  creator: string;
  mints: string[];
  symbols: string[];
  serial: boolean;
  danger: boolean;
}

export interface GapSignal {
  liquidityGap: number | null;
  ageGapDays: number | null;
  originalLiquidity: number;
  cloneLiquidity: number;
  originalAgeDays: number | null;
  cloneAgeDays: number | null;
}

export type VerdictKind = "clean" | "caution" | "warning" | "official" | "empty" | "error";

export interface ScanResult {
  ok: boolean;
  fictional: boolean;
  query: ClassifiedQuery;
  officialReference: boolean;
  officialMint: string | null;
  verdict: VerdictKind;
  headline: string;
  plainEnglish: string;
  cloneCount: number;
  tokens: RankedToken[];
  original: RankedToken | null;
  clones: RankedToken[];
  creatorGroups: CreatorGroup[];
  gap: GapSignal | null;
  spoofWarnings: string[];
  notices: string[];
  errors: string[];
  scannedAt: number;
  sources: {
    dexscreener: "ok" | "partial" | "failed" | "skipped";
    rugcheck: "ok" | "partial" | "failed" | "skipped";
  };
}

export interface ScanDeps {
  fetchImpl?: typeof fetch;
  now?: number;
  timeoutMs?: number;
}
