import { scoreSnapshot } from "./scoring";
import type { PairSnapshot, RadarCard } from "./types";

export const HEALTHY_DEMO_MINT = "D9SMYu6iW5bv21VsepixdDbtG6E2xtdeSy1gJVNvpHv2";
export const THIN_DEMO_MINT = "DAFkhWp2qgYzwpXo4cvGNeRARXwiN1TXfT7ErwkaRcd8";
export const HIGH_RISK_DEMO_MINT = "DAXYJwWj3Mxu4ye89pVJaGwWQduAHGc5EABE5CCTszfC";

export type DemoId = "healthy" | "thin" | "high";

export interface DemoPreset {
  id: DemoId;
  label: string;
  hint: string;
  mint: string;
}

export const DEMO_PRESETS: DemoPreset[] = [
  {
    id: "healthy",
    label: "FICTIONAL DEMO · Healthy Established Pool",
    hint: "Made-up $HARBOR pool with deeper liquidity and calmer trading.",
    mint: HEALTHY_DEMO_MINT,
  },
  {
    id: "thin",
    label: "FICTIONAL DEMO · Thin-Liquidity Fresh Launch",
    hint: "Made-up $POND launch with a small pool and a young pair.",
    mint: THIN_DEMO_MINT,
  },
  {
    id: "high",
    label: "FICTIONAL DEMO · High-Risk Wash/Rug Pattern",
    hint: "Made-up $WASHL first-minutes trap with wash-like volume.",
    mint: HIGH_RISK_DEMO_MINT,
  },
];

export function isDemoMint(mint: string): boolean {
  return mint === HEALTHY_DEMO_MINT || mint === THIN_DEMO_MINT || mint === HIGH_RISK_DEMO_MINT;
}

export function healthySnapshot(now = Date.now()): PairSnapshot {
  return {
    mint: HEALTHY_DEMO_MINT,
    name: "Harbor Pool",
    symbol: "HARBOR",
    source: "demo",
    demoLabel: "FICTIONAL DEMO · Healthy Established Pool",
    pairAddress: "DemoHarborPair1111111111111111111111111",
    dexId: "raydium",
    quoteSymbol: "SOL",
    liquidityUsd: 1_850_000,
    fdvUsd: 9_200_000,
    pairCreatedAt: now - 420 * 24 * 3_600_000,
    volumeH1: 42_000,
    volumeH24: 610_000,
    buysH1: 86,
    sellsH1: 79,
    buysH24: 1_420,
    sellsH24: 1_360,
    priceChangeM5: 0.4,
    priceChangeH1: 1.8,
    priceChangeH24: -3.2,
    pairCount: 2,
    notes: ["Fictional demo data. This is not a live token scan."],
    fetchedAt: new Date(now).toISOString(),
  };
}

export function thinSnapshot(now = Date.now()): PairSnapshot {
  return {
    mint: THIN_DEMO_MINT,
    name: "Paper Pond",
    symbol: "POND",
    source: "demo",
    demoLabel: "FICTIONAL DEMO · Thin-Liquidity Fresh Launch",
    pairAddress: "DemoPondPair111111111111111111111111111",
    dexId: "pumpswap",
    quoteSymbol: "SOL",
    liquidityUsd: 8_400,
    fdvUsd: 420_000,
    pairCreatedAt: now - 18 * 60_000,
    volumeH1: 21_000,
    volumeH24: 21_000,
    buysH1: 64,
    sellsH1: 41,
    buysH24: 64,
    sellsH24: 41,
    priceChangeM5: 12.5,
    priceChangeH1: 48,
    priceChangeH24: 48,
    pairCount: 1,
    notes: ["Fictional demo data. $POND is not a real token and is not a live scan."],
    fetchedAt: new Date(now).toISOString(),
  };
}

export function highRiskSnapshot(now = Date.now()): PairSnapshot {
  return {
    mint: HIGH_RISK_DEMO_MINT,
    name: "Wash Lantern",
    symbol: "WASHL",
    source: "demo",
    demoLabel: "FICTIONAL DEMO · High-Risk Wash/Rug Pattern",
    pairAddress: "DemoWashPair111111111111111111111111111",
    dexId: "raydium",
    quoteSymbol: "SOL",
    liquidityUsd: 3_100,
    fdvUsd: 980_000,
    pairCreatedAt: now - 3 * 60_000,
    volumeH1: 186_000,
    volumeH24: 186_000,
    buysH1: 210,
    sellsH1: 18,
    buysH24: 210,
    sellsH24: 18,
    priceChangeM5: 62,
    priceChangeH1: 140,
    priceChangeH24: 140,
    pairCount: 11,
    notes: ["Fictional demo data. $WASHL is not a real token and is not a live scan."],
    fetchedAt: new Date(now).toISOString(),
  };
}

export function demoSnapshot(id: DemoId, now = Date.now()): PairSnapshot {
  if (id === "healthy") return healthySnapshot(now);
  if (id === "thin") return thinSnapshot(now);
  return highRiskSnapshot(now);
}

export function demoCard(id: DemoId, now = Date.now()): RadarCard {
  return scoreSnapshot(demoSnapshot(id, now), now);
}

export function demoCardForMint(mint: string, now = Date.now()): RadarCard | null {
  if (mint === HEALTHY_DEMO_MINT) return demoCard("healthy", now);
  if (mint === THIN_DEMO_MINT) return demoCard("thin", now);
  if (mint === HIGH_RISK_DEMO_MINT) return demoCard("high", now);
  return null;
}
