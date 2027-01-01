export type KnownAccount = {
  name: string;
  type: string;
};

export type TopHolder = {
  address: string;
  owner?: string | null;
  amount?: number;
  decimals?: number;
  pct: number;
  uiAmount?: number;
  uiAmountString?: string;
  insider?: boolean;
};

export type RugRisk = {
  name: string;
  level?: string;
  value?: string;
  description?: string;
  score?: number;
};

export type RugMarket = {
  pubkey?: string;
  marketType?: string;
  liquidityA?: string;
  liquidityB?: string;
  mintA?: string;
  mintB?: string;
};

export type RugReport = {
  mint?: string;
  creator?: string | null;
  token?: {
    supply?: number;
    decimals?: number;
    mintAuthority?: string | null;
    freezeAuthority?: string | null;
  };
  tokenMeta?: {
    name?: string;
    symbol?: string;
    uri?: string;
  };
  fileMeta?: {
    name?: string;
    symbol?: string;
    image?: string;
  };
  topHolders?: TopHolder[] | null;
  knownAccounts?: Record<string, KnownAccount> | null;
  risks?: RugRisk[] | null;
  score?: number;
  score_normalised?: number;
  totalHolders?: number;
  price?: number;
  totalMarketLiquidity?: number;
  markets?: RugMarket[] | null;
  lockers?: Record<string, unknown> | null;
  lockerOwners?: string[] | Record<string, unknown> | null;
  graphInsidersDetected?: number;
  rugged?: boolean;
};

export type GraphNode = {
  id: string;
  participant?: boolean;
  holdings?: number;
};

export type GraphLink = {
  source: string | { id: string };
  target: string | { id: string };
};

export type InsiderNetwork = {
  net_id?: string;
  network_type?: string;
  nodes?: GraphNode[];
  links?: GraphLink[];
};

export type DexTokenRef = {
  address?: string;
  name?: string;
  symbol?: string;
};

export type DexPair = {
  chainId?: string;
  dexId?: string;
  pairAddress?: string;
  baseToken?: DexTokenRef;
  quoteToken?: DexTokenRef;
  priceUsd?: string | number | null;
  liquidity?: { usd?: number | null } | null;
  marketCap?: number | null;
  fdv?: number | null;
  volume?: { h24?: number | null } | null;
};

export type DexResponse = {
  pairs?: DexPair[] | null;
};

export type MarketSummary = {
  priceUsd: number | null;
  liquidityUsd: number;
  marketCap: number | null;
  volume24h: number | null;
  pairCount: number;
  dexId: string | null;
  pairAddress: string | null;
};

export type HolderRole = "cluster" | "infra" | "regular";

export type AccountLabel = {
  name: string;
  type: string;
  source: "knownAccounts" | "market" | "locker" | "wellKnown";
};

export type HolderNode = {
  id: string;
  address: string;
  owner: string | null;
  pct: number;
  uiAmount: number | null;
  role: HolderRole;
  label: AccountLabel | null;
  clusterId: string | null;
  clusterIndex: number | null;
  linkedIds: string[];
  insiderFlag: boolean;
  fromGraphOnly: boolean;
};

export type ClusterRollup = {
  id: string;
  index: number;
  walletIds: string[];
  walletCount: number;
  supplyPct: number;
  hue: number;
};

export type HolderAnalysis = {
  nodes: HolderNode[];
  edges: Array<{ source: string; target: string; clusterId: string }>;
  clusters: ClusterRollup[];
  top10RawPct: number;
  top10ExInfraPct: number;
  linkedClusterCount: number;
  linkedWalletCount: number;
  linkedSupplyPct: number;
  topClusterPct: number;
  infraCount: number;
};

export type ScanSource = "live" | "demo";

export type ScanResult = {
  mint: string;
  source: ScanSource;
  scannedAt: string;
  name: string;
  symbol: string;
  report: RugReport | null;
  graph: InsiderNetwork[];
  market: MarketSummary;
  analysis: HolderAnalysis;
  warnings: string[];
  graphEmpty: boolean;
  graphFailed: boolean;
  holdersMissing: boolean;
};

export type PresetId = "live-jup" | "live-usdc" | "demo-bundle";
