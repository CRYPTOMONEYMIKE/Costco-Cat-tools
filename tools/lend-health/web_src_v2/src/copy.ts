import { formatAmount, formatPct, formatUsd } from "./math";
import type { HealthVerdict } from "./types";

export type SummaryInput = {
  collateralUi: number;
  debtUi: number;
  collateralUsd: number;
  debtUsd: number;
  collateralSymbol: string;
  debtSymbol: string;
  ltvPct: number;
  liquidationThresholdPct: number;
  dropBuffer: number;
  liquidationPriceUsd: number | null;
  liquidationOracle: number | null;
  liquidationPenaltyPct: number;
  correlated: boolean;
  verdict: HealthVerdict;
};

export function buildPlainEnglishSummary(input: SummaryInput): string {
  const putIn = `You put in ${formatAmount(input.collateralUi)} ${input.collateralSymbol} (~${formatUsd(input.collateralUsd)}) and borrowed ${formatAmount(input.debtUi)} ${input.debtSymbol} (~${formatUsd(input.debtUsd)}).`;
  const ratios = `Your loan is ${formatPct(input.ltvPct)} of your collateral, and liquidation starts at ${formatPct(input.liquidationThresholdPct)}.`;
  const penalty = `If that happens, a ${formatPct(input.liquidationPenaltyPct)} penalty comes out of your collateral.`;

  if (input.debtUi <= 0) {
    return `${putIn} Nothing is borrowed, so there is no liquidation risk on this loan.`;
  }

  if (input.verdict.band === "liquidatable") {
    const alreadyPast = input.ltvPct >= input.liquidationThresholdPct;
    const status = alreadyPast
      ? "This loan is already at or past the liquidation line."
      : "Jupiter Lend marks this position as liquidated.";
    if (input.correlated) {
      return `${putIn} ${ratios} ${status} Because ${input.collateralSymbol} and ${input.debtSymbol} move together, the risk is the collateral-to-debt ratio, not a dollar-price drop. ${penalty}`;
    }
    return `${putIn} ${ratios} ${status} ${penalty}`;
  }

  const dropPct = Math.max(0, input.dropBuffer * 100);
  if (input.correlated) {
    const ratioText =
      input.liquidationOracle === null
        ? "the vault ratio"
        : `about ${formatAmount(input.liquidationOracle, 6)} ${input.debtSymbol} per ${input.collateralSymbol}`;
    return `${putIn} ${ratios} This is a correlated vault, so a dollar move in ${input.debtSymbol === "SOL" ? "SOL" : "the shared asset"} does not by itself push you toward liquidation. The ${input.collateralSymbol}-to-${input.debtSymbol} ratio would have to fall about ${formatPct(dropPct)} (to ${ratioText}) before liquidation. Borrow interest creeping up can also shrink that cushion. ${penalty}`;
  }

  const priceText =
    input.liquidationPriceUsd === null ? "the liquidation price" : `~${formatUsd(input.liquidationPriceUsd)}`;
  return `${putIn} ${ratios} ${input.collateralSymbol} would have to fall about ${formatPct(dropPct)} (to ${priceText}) before liquidation. ${penalty}`;
}

export function correlatedExplainer(collateralSymbol: string, debtSymbol: string): string {
  return `This vault is correlated: ${collateralSymbol} and ${debtSymbol} are meant to stay in step. A dollar move in a shared asset usually moves both sides together, so the real risk is the collateral-to-debt ratio — for example a ${collateralSymbol}/${debtSymbol} peg slip, or the borrow interest rate creeping up.`;
}

