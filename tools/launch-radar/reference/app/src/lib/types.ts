export type Verdict = "LOW RISK SIGNALS" | "CAUTION" | "HIGH RISK";
export type CheckStatus = "pass" | "warn" | "fail" | "unknown";
export type CheckId =
  | "liquidity"
  | "age"
  | "fdv"
  | "volume"
  | "pressure"
  | "volatility"
  | "pairs";
export type DataSource = "live" | "demo";

export interface PairSnapshot {
  mint: string;
  name: string;
  symbol: string;
  source: DataSource;
  demoLabel?: string;
  pairAddress: string;
  dexId: string;
  quoteSymbol: string;
  liquidityUsd: number | null;
  fdvUsd: number | null;
  pairCreatedAt: number | null;
  volumeH1: number | null;
  volumeH24: number | null;
  buysH1: number | null;
  sellsH1: number | null;
  buysH24: number | null;
  sellsH24: number | null;
  priceChangeM5: number | null;
  priceChangeH1: number | null;
  priceChangeH24: number | null;
  pairCount: number;
  notes: string[];
  fetchedAt: string;
}

export interface CheckResult {
  id: CheckId;
  title: string;
  score: number;
  max: number;
  status: CheckStatus;
  plain: string;
  why: string;
  metric: string;
}

export interface RadarCard {
  mint: string;
  name: string;
  symbol: string;
  score: number;
  verdict: Verdict;
  checks: CheckResult[];
  takeaway: string;
  source: DataSource;
  demoLabel?: string;
  notes: string[];
  fetchedAt: string;
  snapshot: PairSnapshot;
}

export interface ScanSuccess {
  ok: true;
  card: RadarCard;
}

export interface ScanFailure {
  ok: false;
  error: string;
  notes: string[];
  stopped?: boolean;
}

export type ScanResult = ScanSuccess | ScanFailure;
