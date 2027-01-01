import { DEEP_LIQUIDITY_USD } from "./detectors";
import type { MarketSnapshot } from "./types";

export interface SoftenInput {
  market: MarketSnapshot | null;
  uniqueWallets: number;
  uniqueRatio: number;
  tradeCount: number;
  pingPongTradeShare: number;
  uniqueScore: number;
  concentrationScore: number;
  identicalScore: number;
  pingPongScore: number;
}

export function isDeepLiquidMarket(market: MarketSnapshot | null, uniqueWallets: number, tradeCount: number): boolean {
  return Boolean(
    market &&
      market.liquidityUsd >= DEEP_LIQUIDITY_USD &&
      uniqueWallets >= 18 &&
      tradeCount >= 80,
  );
}

export function softenMajorMarketScores(input: SoftenInput): {
  uniqueScore: number;
  concentrationScore: number;
  identicalScore: number;
  pingPongScore: number;
  appliedDeepLiquidity: boolean;
  appliedRoundSizeSoftening: boolean;
} {
  let uniqueScore = input.uniqueScore;
  let concentrationScore = input.concentrationScore;
  let identicalScore = input.identicalScore;
  let pingPongScore = input.pingPongScore;
  const washLike = input.pingPongTradeShare >= 0.35 || input.uniqueWallets <= 10;
  const highDiversity = input.uniqueWallets >= 40 || input.uniqueRatio >= 0.25;
  const appliedDeepLiquidity = isDeepLiquidMarket(input.market, input.uniqueWallets, input.tradeCount) && !washLike;
  const appliedRoundSizeSoftening = highDiversity && !washLike;

  if (appliedDeepLiquidity) {
    uniqueScore = Math.max(uniqueScore, input.uniqueWallets >= 40 ? 78 : 72);
    concentrationScore = Math.max(concentrationScore, 74);
    pingPongScore = Math.max(pingPongScore, 70);
  }

  if (appliedRoundSizeSoftening) {
    identicalScore = Math.max(identicalScore, 80);
  }

  return {
    uniqueScore,
    concentrationScore,
    identicalScore,
    pingPongScore,
    appliedDeepLiquidity,
    appliedRoundSizeSoftening,
  };
}
