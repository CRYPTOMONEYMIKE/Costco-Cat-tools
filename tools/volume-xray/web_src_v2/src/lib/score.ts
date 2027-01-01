import {
  LIMITED_TAPE_TRADES,
  MIN_TRADES_FOR_VERDICT,
  ROBOTIC_SPIKE_COUNT,
  THIN_TAPE_TRADES,
  buildHistogram,
  buildTraderRows,
  detectCadence,
  detectConcentration,
  detectIdenticalSizes,
  detectPingPong,
  detectUniqueTraders,
  detectVolLiq,
} from "./detectors";
import { softenMajorMarketScores } from "./soften";
import { buildFindings, buildPlainEnglish, buildTechnicalSummary, verdictLabel } from "./explain";
import { formatPct, formatRatio, formatUsd } from "./format";
import type { AnalysisResult, MarketSnapshot, ScanSource, SignalScore, Trade, VerdictKind } from "./types";

export const SCORE_WEIGHTS = {
  unique: 0.22,
  concentration: 0.18,
  pingPong: 0.22,
  identical: 0.16,
  cadence: 0.1,
  volLiq: 0.12,
} as const;

export const ORGANIC_THRESHOLD = 72;
export const MIXED_THRESHOLD = 42;

export function verdictFromScore(score: number, tradeCount: number): VerdictKind {
  if (tradeCount < MIN_TRADES_FOR_VERDICT) return "insufficient";
  if (score >= ORGANIC_THRESHOLD) return "organic";
  if (score >= MIXED_THRESHOLD) return "mixed";
  return "wash";
}

function severityFromOrganic(score: number): SignalScore["severity"] {
  if (score >= 70) return "low";
  if (score >= 40) return "medium";
  return "high";
}

export function analyzeTape(input: {
  trades: Trade[];
  market: MarketSnapshot | null;
  source: ScanSource;
  scenarioId?: string;
  tokenLabel?: string;
  tokenAddress?: string;
  limitedTape?: boolean;
}): AnalysisResult {
  const trades = input.trades.slice(-300);
  const unique = detectUniqueTraders(trades);
  const concentration = detectConcentration(trades);
  const pingPong = detectPingPong(trades);
  const identical = detectIdenticalSizes(trades);
  const cadence = detectCadence(trades);
  const volLiq = detectVolLiq(input.market, unique.uniqueRatio, trades.length);
  const softened = softenMajorMarketScores({
    market: input.market,
    uniqueWallets: unique.uniqueWallets,
    uniqueRatio: unique.uniqueRatio,
    tradeCount: trades.length,
    pingPongTradeShare: pingPong.pingPongTradeShare,
    uniqueScore: unique.organicScore,
    concentrationScore: concentration.organicScore,
    identicalScore: identical.organicScore,
    pingPongScore: pingPong.organicScore,
  });
  unique.organicScore = softened.uniqueScore;
  concentration.organicScore = softened.concentrationScore;
  identical.organicScore = softened.identicalScore;
  pingPong.organicScore = softened.pingPongScore;

  const signals: SignalScore[] = [
    {
      id: "unique",
      name: "Unique traders vs trade count",
      organicScore: unique.organicScore,
      weight: SCORE_WEIGHTS.unique,
      severity: severityFromOrganic(unique.organicScore),
      summary: `${unique.uniqueWallets} wallets / ${unique.tradeCount} trades`,
      detail:
        unique.tradeCount === 0
          ? "No trades to compare."
          : `${formatPct(unique.uniqueRatio)} of trades came from a new wallet. A tiny unique-wallet ratio is a bot tell.`,
    },
    {
      id: "concentration",
      name: "Top wallet concentration",
      organicScore: concentration.organicScore,
      weight: SCORE_WEIGHTS.concentration,
      severity: severityFromOrganic(concentration.organicScore),
      summary: `Top wallet ${formatPct(concentration.topWalletTradeShare)} of trades`,
      detail: `Top wallet holds ${formatPct(concentration.topWalletTradeShare)} of trades and ${formatPct(concentration.topWalletVolumeShare)} of USD volume. Top 3 wallets hold ${formatPct(concentration.top3TradeShare)} of trades.`,
    },
    {
      id: "pingpong",
      name: "Ping-pong / round-trip wash",
      organicScore: pingPong.organicScore,
      weight: SCORE_WEIGHTS.pingPong,
      severity: severityFromOrganic(pingPong.organicScore),
      summary: `${pingPong.pairCount} ping-pong pairs`,
      detail: `${pingPong.pairCount} buy/sell round trips landed within 5 minutes and 15% size. Those loops cover ${formatPct(pingPong.pingPongTradeShare)} of inspected trades.`,
    },
    {
      id: "identical",
      name: "Repeated identical trade sizes",
      organicScore: identical.organicScore,
      weight: SCORE_WEIGHTS.identical,
      severity: severityFromOrganic(identical.organicScore),
      summary:
        identical.clusterUsd == null
          ? "No size cluster"
          : `${identical.clusterCount} trades near ${formatUsd(identical.clusterUsd)}`,
      detail:
        identical.clusterUsd == null
          ? "No repeated size cluster stood out."
          : `${identical.clusterCount} trades (${formatPct(identical.clusterShare)}) sat within 1% of ${formatUsd(identical.clusterUsd)}. 40+ copy-paste sizes is a robot fingerprint.`,
    },
    {
      id: "cadence",
      name: "Buy/sell imbalance and cadence",
      organicScore: cadence.organicScore,
      weight: SCORE_WEIGHTS.cadence,
      severity: severityFromOrganic(cadence.organicScore),
      summary: `${formatPct(cadence.buyShare)} buys`,
      detail: cadence.honeypotTape
        ? "The tape is almost entirely one-sided, which can hide a honeypot-style market."
        : cadence.roboticFiftyFifty
          ? "Buys and sells landed in a robotic 50/50 drumbeat from a tiny wallet set."
          : `Buy share is ${formatPct(cadence.buyShare)}. Same-wallet side flips ran at ${formatPct(cadence.alternationRate)}.`,
    },
    {
      id: "volliq",
      name: "Volume-to-liquidity ratio",
      organicScore: volLiq.organicScore,
      weight: SCORE_WEIGHTS.volLiq,
      severity: severityFromOrganic(volLiq.organicScore),
      summary: volLiq.ratio == null ? "Ratio unavailable" : `${formatRatio(volLiq.ratio)} vol/liq`,
      detail:
        volLiq.liquidityUsd <= 0
          ? "Liquidity is zero or missing, so 24h volume cannot be trusted against pool depth."
          : `24h volume ${formatUsd(volLiq.volume24h)} versus liquidity ${formatUsd(volLiq.liquidityUsd)} is ${formatRatio(volLiq.ratio ?? 0)}. Extreme ratios plus few wallets often mean painted volume.`,
    },
  ];

  const organicScore =
    unique.organicScore * SCORE_WEIGHTS.unique +
    concentration.organicScore * SCORE_WEIGHTS.concentration +
    pingPong.organicScore * SCORE_WEIGHTS.pingPong +
    identical.organicScore * SCORE_WEIGHTS.identical +
    cadence.organicScore * SCORE_WEIGHTS.cadence +
    volLiq.organicScore * SCORE_WEIGHTS.volLiq;

  let verdict = verdictFromScore(organicScore, trades.length);
  const thinBuyOnly =
    trades.length > 0 &&
    trades.length < THIN_TAPE_TRADES &&
    (cadence.buyShare >= 0.9 || cadence.buyShare <= 0.1);
  if (thinBuyOnly && verdict === "organic") verdict = "insufficient";
  if (trades.length < THIN_TAPE_TRADES && verdict === "organic") verdict = "mixed";
  const pingPongWalletCount = pingPong.pingPongWallets.length;
  const topWalletCountForShare = Math.min(3, Math.max(1, unique.uniqueWallets));
  const topShareTrades = Math.round(concentration.top3TradeShare * trades.length);
  const limitedTape = Boolean(input.limitedTape) || trades.length < LIMITED_TAPE_TRADES;
  const roboticSpike = identical.clusterCount >= ROBOTIC_SPIKE_COUNT;

  const tokenLabel =
    input.tokenLabel ||
    input.market?.tokenSymbol ||
    (input.tokenAddress ? input.tokenAddress.slice(0, 6) : "TOKEN");

  const draft: AnalysisResult = {
    organicScore: trades.length < MIN_TRADES_FOR_VERDICT ? 0 : organicScore,
    verdict,
    verdictLabel: verdictLabel(verdict),
    plainEnglish: "",
    technicalSummary: "",
    findings: [],
    signals,
    uniqueWallets: unique.uniqueWallets,
    tradeCount: trades.length,
    topWalletTradeShare: concentration.topWalletTradeShare,
    topWalletVolumeShare: concentration.topWalletVolumeShare,
    top3TradeShare: concentration.top3TradeShare,
    pingPongPairs: pingPong.pairCount,
    pingPongTradeShare: pingPong.pingPongTradeShare,
    identicalClusterCount: identical.clusterCount,
    identicalClusterShare: identical.clusterShare,
    identicalClusterUsd: identical.clusterUsd,
    buyShare: cadence.buyShare,
    volLiqRatio: volLiq.ratio != null && Number.isFinite(volLiq.ratio) ? volLiq.ratio : null,
    traders: buildTraderRows(trades, new Set(pingPong.pingPongWallets)),
    histogram: buildHistogram(trades, roboticSpike ? identical.clusterUsd : null),
    market: input.market,
    source: input.source,
    scenarioId: input.scenarioId,
    tokenLabel,
    tokenAddress: input.tokenAddress || input.market?.tokenAddress || "",
    limitedTape,
  };

  draft.plainEnglish = buildPlainEnglish({
    verdict,
    tradeCount: trades.length,
    uniqueWallets: unique.uniqueWallets,
    pingPongTrades: pingPong.pingPongTrades,
    pingPongWalletCount: pingPongWalletCount || topWalletCountForShare,
    topWalletCountForShare,
    topShareTrades,
    identicalCount: identical.clusterCount,
    identicalUsd: identical.clusterUsd,
    buyShare: cadence.buyShare,
    volLiqRatio: draft.volLiqRatio,
    limitedTape,
  });
  draft.findings = buildFindings(draft);
  draft.technicalSummary = buildTechnicalSummary(draft);
  return draft;
}
