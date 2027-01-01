import { analyzeHolders } from "./clusters";
import { summarizeDexMarket } from "./dexscreener";
import type {
  DexResponse,
  InsiderNetwork,
  PresetId,
  RugReport,
  ScanResult,
  TopHolder,
} from "./types";

export const LIVE_JUP_MINT = "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN";
export const LIVE_USDC_MINT = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v";
export const DEMO_BUNDLE_MINT = "DemoBundle1111111111111111111111111111111";

export type Preset = {
  id: PresetId;
  label: string;
  hint: string;
  mint: string;
  live: boolean;
};

export const PRESETS: Preset[] = [
  {
    id: "live-jup",
    label: "Live JUP",
    hint: "Scan Jupiter from live free APIs",
    mint: LIVE_JUP_MINT,
    live: true,
  },
  {
    id: "live-usdc",
    label: "Live USDC",
    hint: "Scan USD Coin from live free APIs",
    mint: LIVE_USDC_MINT,
    live: true,
  },
  {
    id: "demo-bundle",
    label: "Simulated bundled cluster",
    hint: "Offline lesson: many wallets, one linked group",
    mint: DEMO_BUNDLE_MINT,
    live: false,
  },
];

const DEMO_HOLDERS: TopHolder[] = [
  { address: "PoolTokn111111111111111111111111111111111", owner: "RaydiumPool111111111111111111111111111111", pct: 11.4, uiAmount: 114_000_000, insider: false },
  { address: "BundA11111111111111111111111111111111111", owner: "BundOwnA11111111111111111111111111111111", pct: 16.8, uiAmount: 168_000_000, insider: true },
  { address: "BundB11111111111111111111111111111111111", owner: "BundOwnB11111111111111111111111111111111", pct: 9.6, uiAmount: 96_000_000, insider: true },
  { address: "LockTokn11111111111111111111111111111111", owner: "StreamLock1111111111111111111111111111111", pct: 6.2, uiAmount: 62_000_000, insider: false },
  { address: "BundC11111111111111111111111111111111111", owner: "BundOwnC11111111111111111111111111111111", pct: 7.1, uiAmount: 71_000_000, insider: true },
  { address: "ReguA11111111111111111111111111111111111", owner: "RegOwnA111111111111111111111111111111111", pct: 4.8, uiAmount: 48_000_000, insider: false },
  { address: "BundD11111111111111111111111111111111111", owner: "BundOwnD11111111111111111111111111111111", pct: 4.4, uiAmount: 44_000_000, insider: true },
  { address: "SideA11111111111111111111111111111111111", owner: "SideOwnA11111111111111111111111111111111", pct: 3.9, uiAmount: 39_000_000, insider: true },
  { address: "ReguB11111111111111111111111111111111111", owner: "RegOwnB111111111111111111111111111111111", pct: 3.3, uiAmount: 33_000_000, insider: false },
  { address: "SideB11111111111111111111111111111111111", owner: "SideOwnB11111111111111111111111111111111", pct: 2.7, uiAmount: 27_000_000, insider: true },
  { address: "ReguC11111111111111111111111111111111111", owner: "RegOwnC111111111111111111111111111111111", pct: 2.4, uiAmount: 24_000_000, insider: false },
  { address: "ExchTokn11111111111111111111111111111111", owner: "9WzDXwBbmkg8ZTbNMqUxvQRAyrZzDsGYdLVL9zYtAWWM", pct: 2.2, uiAmount: 22_000_000, insider: false },
  { address: "ReguD11111111111111111111111111111111111", owner: "RegOwnD111111111111111111111111111111111", pct: 1.9, uiAmount: 19_000_000, insider: false },
  { address: "ReguE11111111111111111111111111111111111", owner: "RegOwnE111111111111111111111111111111111", pct: 1.6, uiAmount: 16_000_000, insider: false },
  { address: "ReguF11111111111111111111111111111111111", owner: "RegOwnF111111111111111111111111111111111", pct: 1.4, uiAmount: 14_000_000, insider: false },
  { address: "ReguG11111111111111111111111111111111111", owner: "RegOwnG111111111111111111111111111111111", pct: 1.2, uiAmount: 12_000_000, insider: false },
  { address: "ReguH11111111111111111111111111111111111", owner: "RegOwnH111111111111111111111111111111111", pct: 1.1, uiAmount: 11_000_000, insider: false },
  { address: "ReguI11111111111111111111111111111111111", owner: "RegOwnI111111111111111111111111111111111", pct: 0.9, uiAmount: 9_000_000, insider: false },
  { address: "ReguJ11111111111111111111111111111111111", owner: "RegOwnJ111111111111111111111111111111111", pct: 0.8, uiAmount: 8_000_000, insider: false },
  { address: "BurnTokn11111111111111111111111111111111", owner: "1nc1nerator11111111111111111111111111111111", pct: 0.7, uiAmount: 7_000_000, insider: false },
];

const DEMO_REPORT: RugReport = {
  mint: DEMO_BUNDLE_MINT,
  token: { supply: 1_000_000_000_000_000, decimals: 6 },
  tokenMeta: { name: "Sample Bundle Token", symbol: "BUNDLE" },
  fileMeta: { name: "Sample Bundle Token", symbol: "BUNDLE" },
  topHolders: DEMO_HOLDERS,
  knownAccounts: {
    RaydiumPool111111111111111111111111111111: { name: "Raydium Pool", type: "AMM" },
    StreamLock1111111111111111111111111111111: { name: "Streamflow Vault", type: "LOCKER" },
  },
  risks: [
    {
      name: "High holder concentration",
      level: "warn",
      description: "A few wallets hold a large share of supply.",
      score: 2500,
    },
    {
      name: "Linked holder cluster",
      level: "danger",
      description: "Several top wallets transferred tokens to each other.",
      score: 4000,
    },
  ],
  score: 8200,
  score_normalised: 61,
  totalHolders: 1284,
  price: 0.0042,
  totalMarketLiquidity: 186000,
  markets: [],
  lockers: {},
};

const DEMO_GRAPH: InsiderNetwork[] = [
  {
    net_id: "demo-main-bundle",
    network_type: "transfer",
    nodes: [
      { id: "BundOwnA11111111111111111111111111111111", participant: true, holdings: 168_000_000_000_000 },
      { id: "BundOwnB11111111111111111111111111111111", participant: true, holdings: 96_000_000_000_000 },
      { id: "BundOwnC11111111111111111111111111111111", participant: true, holdings: 71_000_000_000_000 },
      { id: "BundOwnD11111111111111111111111111111111", participant: true, holdings: 44_000_000_000_000 },
    ],
    links: [
      { source: "BundOwnA11111111111111111111111111111111", target: "BundOwnB11111111111111111111111111111111" },
      { source: "BundOwnB11111111111111111111111111111111", target: "BundOwnC11111111111111111111111111111111" },
      { source: "BundOwnC11111111111111111111111111111111", target: "BundOwnD11111111111111111111111111111111" },
      { source: "BundOwnA11111111111111111111111111111111", target: "BundOwnD11111111111111111111111111111111" },
    ],
  },
  {
    net_id: "demo-side-bundle",
    network_type: "transfer",
    nodes: [
      { id: "SideOwnA11111111111111111111111111111111", participant: true, holdings: 39_000_000_000_000 },
      { id: "SideOwnB11111111111111111111111111111111", participant: true, holdings: 27_000_000_000_000 },
    ],
    links: [
      { source: "SideOwnA11111111111111111111111111111111", target: "SideOwnB11111111111111111111111111111111" },
    ],
  },
];

const DEMO_DEX: DexResponse = {
  pairs: [
    {
      chainId: "solana",
      dexId: "raydium",
      pairAddress: "DemoPair111111111111111111111111111111111",
      baseToken: { address: DEMO_BUNDLE_MINT, name: "Sample Bundle Token", symbol: "BUNDLE" },
      quoteToken: { address: LIVE_USDC_MINT, name: "USD Coin", symbol: "USDC" },
      priceUsd: "0.0042",
      liquidity: { usd: 186000 },
      marketCap: 4_200_000,
      fdv: 4_200_000,
      volume: { h24: 91000 },
    },
    {
      chainId: "solana",
      dexId: "orca",
      pairAddress: "UnrelatedPair1111111111111111111111111111",
      baseToken: { address: LIVE_JUP_MINT, name: "Jupiter", symbol: "JUP" },
      quoteToken: { address: DEMO_BUNDLE_MINT, name: "Sample Bundle Token", symbol: "BUNDLE" },
      priceUsd: "0.19",
      liquidity: { usd: 999999 },
      marketCap: 1,
      volume: { h24: 1 },
    },
  ],
};

export function buildDemoScan(scannedAt = new Date().toISOString()): ScanResult {
  const analysis = analyzeHolders(DEMO_REPORT, DEMO_GRAPH);
  return {
    mint: DEMO_BUNDLE_MINT,
    source: "demo",
    scannedAt,
    name: "Sample Bundle Token",
    symbol: "BUNDLE",
    report: DEMO_REPORT,
    graph: DEMO_GRAPH,
    market: summarizeDexMarket(DEMO_DEX, DEMO_BUNDLE_MINT),
    analysis,
    warnings: [
      "This is an offline educational preset. The wallets and links are simulated so you can see how a bundled cluster looks.",
    ],
    graphEmpty: false,
    graphFailed: false,
    holdersMissing: false,
  };
}

export function getDemoReport(): RugReport {
  return DEMO_REPORT;
}

export function getDemoGraph(): InsiderNetwork[] {
  return DEMO_GRAPH;
}

export function getDemoDex(): DexResponse {
  return DEMO_DEX;
}
