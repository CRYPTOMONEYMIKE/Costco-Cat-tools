export type Currency = 'USD' | 'CAD';

export type TokenProgram = 'native' | 'spl-token' | 'spl-token-2022';

export type QuoteState = 'ok' | 'no_route' | 'failed' | 'skipped' | 'cash';

export type ExitLabel = 'Cash' | 'Easy Exit' | 'Costly Exit' | 'Trapped' | 'Unpriced' | 'Quote failed';

export type GuardFailureKind = 'secret' | 'invalid';

export interface GuardOk {
  ok: true;
  address: string;
}

export interface GuardFail {
  ok: false;
  kind: GuardFailureKind;
  message: string;
}

export type GuardResult = GuardOk | GuardFail;

export interface TokenPrice {
  mint: string;
  usd: number;
  symbol?: string;
  name?: string;
  source: 'cash' | 'dexscreener' | 'jupiter' | 'stable';
}

export interface SolPrices {
  usd: number;
  cad: number | null;
  source: 'coingecko' | 'dexscreener';
}

export interface QuoteOk {
  state: 'ok';
  outAmount: string;
  priceImpactPct: number;
  routeLabels: string[];
  inAmount: string;
}

export interface QuoteNoRoute {
  state: 'no_route';
  message: string;
}

export interface QuoteFailed {
  state: 'failed';
  message: string;
}

export type QuoteResult = QuoteOk | QuoteNoRoute | QuoteFailed;

export interface Holding {
  mint: string;
  symbol: string;
  name: string;
  amountRaw: string;
  decimals: number;
  uiAmount: number;
  tokenProgram: TokenProgram;
  paperUsd: number | null;
  exitUsd: number | null;
  priceImpactPct: number | null;
  quoteState: QuoteState;
  label: ExitLabel;
  routeLabels: string[];
  isJunk: boolean;
  quoted: boolean;
}

export interface ScanSummary {
  paperUsd: number;
  exitUsd: number | null;
  gapUsd: number | null;
  gapPct: number | null;
  incomplete: boolean;
  quotedCount: number;
  failedQuoteCount: number;
  noRouteCount: number;
  top40Capped: boolean;
  takeaway: string;
}

export interface ScanResult {
  wallet: string;
  demoId: string | null;
  demoTitle: string | null;
  solLamports: string;
  holdings: Holding[];
  junk: Holding[];
  summary: ScanSummary;
  solPrices: SolPrices;
  scannedAt: number;
}

export interface RoundTripResult {
  mint: string;
  symbol: string;
  spendUsd: number;
  buySolLamports: string;
  tokenRaw: string;
  sellSolLamports: string | null;
  sellUsd: number | null;
  lossUsd: number | null;
  lossPct: number | null;
  buyImpactPct: number | null;
  sellImpactPct: number | null;
  buyRoute: string[];
  sellRoute: string[];
  buyState: QuoteState;
  sellState: QuoteState;
  message: string;
}

export interface VerdictModel {
  title: string;
  paperLabel: string;
  exitLabel: string;
  gapLabel: string;
  gapPctLabel: string;
  topCoinLabel: string;
  takeaway: string;
  footer: string;
  incomplete: boolean;
}
