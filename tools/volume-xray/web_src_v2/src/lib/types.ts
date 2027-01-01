export type TradeSide = "buy" | "sell";

export type VerdictKind = "organic" | "mixed" | "wash" | "insufficient";

export type ScanSource = "live" | "scenario";

export interface Trade {
  wallet: string;
  side: TradeSide;
  volumeUsd: number;
  timestamp: number;
  txHash?: string;
}

export interface SideCounts {
  buys: number;
  sells: number;
}

export interface MarketSnapshot {
  chainId: string;
  dexId: string;
  pairAddress: string;
  tokenAddress: string;
  tokenName: string;
  tokenSymbol: string;
  priceUsd: number | null;
  liquidityUsd: number;
  volume: { m5: number; h1: number; h6: number; h24: number };
  txns: { m5: SideCounts; h1: SideCounts; h6: SideCounts; h24: SideCounts };
  pairUrl?: string;
}

export interface SignalScore {
  id: string;
  name: string;
  organicScore: number;
  weight: number;
  severity: "low" | "medium" | "high";
  summary: string;
  detail: string;
}

export interface TraderRow {
  wallet: string;
  buys: number;
  sells: number;
  trades: number;
  volumeUsd: number;
  tradeShare: number;
  volumeShare: number;
  pingPong: boolean;
}

export interface HistogramBin {
  label: string;
  min: number;
  max: number;
  count: number;
  volumeUsd: number;
  spike: boolean;
}

export interface UniqueTradersSignal {
  uniqueWallets: number;
  tradeCount: number;
  uniqueRatio: number;
  organicScore: number;
}

export interface ConcentrationSignal {
  topWallet: string | null;
  topWalletTrades: number;
  topWalletTradeShare: number;
  topWalletVolumeShare: number;
  top3TradeShare: number;
  top3VolumeShare: number;
  organicScore: number;
}

export interface PingPongPair {
  wallet: string;
  buyIndex: number;
  sellIndex: number;
  buyUsd: number;
  sellUsd: number;
  gapMs: number;
}

export interface PingPongSignal {
  pairs: PingPongPair[];
  pairCount: number;
  pingPongTrades: number;
  pingPongTradeShare: number;
  pingPongWallets: string[];
  organicScore: number;
}

export interface IdenticalSizeSignal {
  clusterCount: number;
  clusterShare: number;
  clusterUsd: number | null;
  organicScore: number;
}

export interface CadenceSignal {
  buys: number;
  sells: number;
  buyShare: number;
  alternationRate: number;
  roboticFiftyFifty: boolean;
  honeypotTape: boolean;
  organicScore: number;
}

export interface VolLiqSignal {
  volume24h: number;
  liquidityUsd: number;
  ratio: number | null;
  organicScore: number;
}

export interface AnalysisResult {
  organicScore: number;
  verdict: VerdictKind;
  verdictLabel: string;
  plainEnglish: string;
  technicalSummary: string;
  findings: string[];
  signals: SignalScore[];
  uniqueWallets: number;
  tradeCount: number;
  topWalletTradeShare: number;
  topWalletVolumeShare: number;
  top3TradeShare: number;
  pingPongPairs: number;
  pingPongTradeShare: number;
  identicalClusterCount: number;
  identicalClusterShare: number;
  identicalClusterUsd: number | null;
  buyShare: number;
  volLiqRatio: number | null;
  traders: TraderRow[];
  histogram: HistogramBin[];
  market: MarketSnapshot | null;
  source: ScanSource;
  scenarioId?: string;
  tokenLabel: string;
  tokenAddress: string;
  limitedTape: boolean;
}

export interface ScenarioDefinition {
  id: string;
  name: string;
  blurb: string;
  expectedVerdict: Exclude<VerdictKind, "insufficient">;
  tokenSymbol: string;
  tokenName: string;
  tokenAddress: string;
  trades: Trade[];
  market: MarketSnapshot;
}
