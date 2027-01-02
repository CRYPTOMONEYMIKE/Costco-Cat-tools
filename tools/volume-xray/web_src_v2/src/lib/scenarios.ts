import type { MarketSnapshot, ScenarioDefinition, Trade } from "./types";

const B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz";

function fakeAddress(seed: number): string {
  let x = (seed * 1103515245 + 12345) >>> 0;
  let out = "";
  for (let i = 0; i < 44; i += 1) {
    x = (x * 1664525 + 1013904223) >>> 0;
    out += B58[x % B58.length];
  }
  return out;
}

function wallet(n: number): string {
  return fakeAddress(9000 + n);
}

function retailWallet(n: number): string {
  return fakeAddress(1000 + n);
}

function market(partial: Partial<MarketSnapshot> & Pick<MarketSnapshot, "tokenSymbol" | "tokenName" | "tokenAddress" | "liquidityUsd" | "volume">): MarketSnapshot {
  return {
    chainId: "solana",
    dexId: "scenario",
    pairAddress: "ScenarioPool111111111111111111111111111111",
    priceUsd: 0.0025,
    txns: {
      m5: { buys: 18, sells: 16 },
      h1: { buys: 90, sells: 84 },
      h6: { buys: 410, sells: 390 },
      h24: { buys: 1500, sells: 1480 },
    },
    ...partial,
  };
}

function buildWashLoop(): Trade[] {
  const trades: Trade[] = [];
  const start = Date.UTC(2026, 11, 22, 12, 0, 0);
  const wallets = [1, 2, 3, 4, 5, 6].map(wallet);

  // 123 ping-pong pairs = 246 trades (82%), then 54 leftover one-sided prints.
  let t = start;
  for (let i = 0; i < 123; i += 1) {
    const w = wallets[i % wallets.length];
    trades.push({ wallet: w, side: "buy", volumeUsd: 25, timestamp: t });
    trades.push({ wallet: w, side: "sell", volumeUsd: 25, timestamp: t + 40_000 });
    t += 55_000;
  }
  for (let i = 0; i < 54; i += 1) {
    const w = wallets[i % wallets.length];
    trades.push({
      wallet: w,
      side: i % 2 === 0 ? "buy" : "sell",
      volumeUsd: 25,
      timestamp: t + i * 12 * 60_000,
    });
  }
  return trades.sort((a, b) => a.timestamp - b.timestamp).slice(0, 300);
}

function buildMixedHype(): Trade[] {
  const trades: Trade[] = [];
  const start = Date.UTC(2026, 11, 22, 15, 0, 0);
  const bots = [wallet(21), wallet(22)];

  for (let i = 0; i < 55; i += 1) {
    const w = bots[i % 2];
    const size = 50;
    trades.push({ wallet: w, side: "buy", volumeUsd: size, timestamp: start + i * 70_000 });
    trades.push({ wallet: w, side: "sell", volumeUsd: size * 0.98, timestamp: start + i * 70_000 + 50_000 });
  }

  const sizes = [12.4, 18.75, 27.1, 33.8, 49.2, 61.5, 88.0, 104.3, 141.6, 176.2, 220.4, 310.9, 455.0, 18.2, 73.4];
  for (let i = 0; i < 190; i += 1) {
    const w = retailWallet((i % 58) + 1);
    trades.push({
      wallet: w,
      side: i % 5 === 0 ? "sell" : i % 3 === 0 ? "sell" : "buy",
      volumeUsd: sizes[i % sizes.length] * (1 + ((i % 7) - 3) * 0.03),
      timestamp: start + 3_000 + i * 18_000,
    });
  }
  return trades.sort((a, b) => a.timestamp - b.timestamp).slice(0, 300);
}

function buildOrganicTape(): Trade[] {
  const trades: Trade[] = [];
  const start = Date.UTC(2026, 11, 22, 18, 0, 0);
  const sizes = [
    8.15, 11.4, 14.9, 19.25, 23.7, 29.05, 34.8, 41.2, 48.6, 57.3, 66.1, 74.9, 89.4, 103.2, 128.5, 151.7, 188.0,
    214.6, 267.3, 319.8, 402.1, 518.4, 640.0, 812.5, 955.2, 1204.0,
  ];
  for (let i = 0; i < 300; i += 1) {
    const w = retailWallet((i % 198) + 1);
    const size = sizes[i % sizes.length] * (0.92 + ((i * 17) % 13) * 0.015);
    trades.push({
      wallet: w,
      side: i % 9 === 0 ? "sell" : i % 2 === 0 ? "buy" : "sell",
      volumeUsd: Number(size.toFixed(2)),
      timestamp: start + i * 21_000 + ((i * 37) % 9_000),
    });
  }
  return trades;
}

export const SCENARIOS: ScenarioDefinition[] = [
  {
    id: "wash-loop",
    name: "Classic Volume-Bot Wash Loop",
    blurb: "300 trades from 6 wallets, heavy ping-pong, identical $25 prints.",
    expectedVerdict: "wash",
    tokenSymbol: "LOOP",
    tokenName: "Sample Wash Loop",
    tokenAddress: "ScenarioWashLoop1111111111111111111111111",
    trades: buildWashLoop(),
    market: market({
      tokenSymbol: "LOOP",
      tokenName: "Sample Wash Loop",
      tokenAddress: "ScenarioWashLoop1111111111111111111111111",
      liquidityUsd: 4200,
      volume: { m5: 1800, h1: 9200, h6: 41000, h24: 189000 },
      txns: {
        m5: { buys: 22, sells: 21 },
        h1: { buys: 140, sells: 138 },
        h6: { buys: 820, sells: 810 },
        h24: { buys: 3100, sells: 3080 },
      },
    }),
  },
  {
    id: "mixed-hype",
    name: "Mixed Launch Hype",
    blurb: "Real retail wallets mixed with a couple of market-maker bots printing $50 loops.",
    expectedVerdict: "mixed",
    tokenSymbol: "HYPE",
    tokenName: "Sample Launch Hype",
    tokenAddress: "ScenarioMixedHype111111111111111111111111",
    trades: buildMixedHype(),
    market: market({
      tokenSymbol: "HYPE",
      tokenName: "Sample Launch Hype",
      tokenAddress: "ScenarioMixedHype111111111111111111111111",
      liquidityUsd: 18000,
      volume: { m5: 2400, h1: 18000, h6: 92000, h24: 340000 },
    }),
  },
  {
    id: "organic-tape",
    name: "Healthy Organic Tape",
    blurb: "Broad unique wallets, varied trade sizes, normal volume versus liquidity.",
    expectedVerdict: "organic",
    tokenSymbol: "MART",
    tokenName: "Sample Organic Market",
    tokenAddress: "ScenarioOrganicTape1111111111111111111111",
    trades: buildOrganicTape(),
    market: market({
      tokenSymbol: "MART",
      tokenName: "Sample Organic Market",
      tokenAddress: "ScenarioOrganicTape1111111111111111111111",
      liquidityUsd: 185000,
      volume: { m5: 2100, h1: 14000, h6: 68000, h24: 410000 },
      txns: {
        m5: { buys: 11, sells: 9 },
        h1: { buys: 70, sells: 62 },
        h6: { buys: 340, sells: 310 },
        h24: { buys: 1280, sells: 1190 },
      },
    }),
  },
];

export function getScenario(id: string): ScenarioDefinition | undefined {
  return SCENARIOS.find((scenario) => scenario.id === id);
}

export const LIVE_EXAMPLES = [
  {
    id: "jup",
    symbol: "JUP",
    name: "Jupiter",
    mint: "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN",
  },
  {
    id: "bonk",
    symbol: "BONK",
    name: "Bonk",
    mint: "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263",
  },
] as const;
