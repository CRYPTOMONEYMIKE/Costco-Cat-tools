export type RiskBucket = "safe" | "caution" | "high";
export type HealthGrade = "A" | "B" | "C" | "D" | "F";
export type ScanSource = "live" | "demo";

export type RiskFlagId =
  | "mintAuthority"
  | "freezeAuthority"
  | "unlockedLp"
  | "pulledLp"
  | "thinLp"
  | "dead"
  | "rugged"
  | "token2022"
  | "transferFee"
  | "permanentDelegate"
  | "transferHook"
  | "insiderConcentration"
  | "mutableMetadata"
  | "rugcheckUnavailable"
  | "priceUnavailable"
  | "unpriced";

export interface RiskFlag {
  id: RiskFlagId;
  label: string;
  severity: "info" | "caution" | "high";
  detail: string;
}

export interface TokenHoldingInput {
  mint: string;
  symbol: string;
  name: string;
  amount: number;
  decimals: number;
  program: "spl" | "token2022" | "native";
  simulated?: boolean;
}

export interface DexMarket {
  mint: string;
  priceUsd: number | null;
  liquidityUsd: number | null;
  pairAddress: string | null;
  dexId: string | null;
  symbol: string | null;
  name: string | null;
  url: string | null;
  resolved?: boolean;
}

export interface RugcheckSummary {
  mint: string;
  available: boolean;
  tokenProgram: string | null;
  mintAuthority: string | null;
  freezeAuthority: string | null;
  lpLockedPct: number | null;
  scoreNormalised: number | null;
  rugged: boolean;
  risks: Array<{ name: string; level: string; description: string; value: string }>;
  topHolderPct: number | null;
  top10Pct: number | null;
  transferFeeBps: number | null;
  permanentDelegate: string | null;
  transferHook: string | null;
  totalMarketLiquidity: number | null;
}

export interface ScoredToken {
  mint: string;
  symbol: string;
  name: string;
  amount: number;
  decimals: number;
  program: "spl" | "token2022" | "native";
  simulated: boolean;
  priceUsd: number | null;
  valueUsd: number | null;
  liquidityUsd: number | null;
  lpLockedPct: number | null;
  bucket: RiskBucket;
  flags: RiskFlag[];
  reasons: string[];
  pairUrl: string | null;
  rugcheckAvailable: boolean;
}

export interface ExposureBreakdown {
  safePct: number;
  cautionPct: number;
  highPct: number;
  safeUsd: number;
  cautionUsd: number;
  highUsd: number;
  totalUsd: number;
}

export interface PriorityItem {
  rank: number;
  title: string;
  detail: string;
  mint?: string;
  symbol?: string;
}

export interface ScanStats {
  accountsSeen: number;
  scanned: number;
  skippedDust: number;
  skippedOverflow: number;
}

export interface PortfolioScanResult {
  source: ScanSource;
  wallet: string | null;
  presetId: string | null;
  presetName: string | null;
  scannedAt: string;
  tokens: ScoredToken[];
  stats: ScanStats;
  exposure: ExposureBreakdown;
  livesLeft: number;
  grade: HealthGrade;
  valueAtRiskPct: number;
  summary: string;
  priorities: PriorityItem[];
  topFlags: string[];
  notes: string[];
}

export interface DemoTokenSeed {
  mint: string;
  symbol: string;
  name: string;
  amount: number;
  decimals: number;
  program: "spl" | "token2022" | "native";
  priceUsd: number;
  liquidityUsd: number;
  lpLockedPct: number | null;
  mintAuthority: string | null;
  freezeAuthority: string | null;
  rugged: boolean;
  topHolderPct: number | null;
  transferFeeBps: number | null;
  permanentDelegate: string | null;
  transferHook: string | null;
  extraRisks?: Array<{ name: string; level: string; description: string }>;
}

export interface DemoPreset {
  id: string;
  name: string;
  blurb: string;
  expectedLives: number;
  expectedGrade: HealthGrade;
  tokens: DemoTokenSeed[];
}
