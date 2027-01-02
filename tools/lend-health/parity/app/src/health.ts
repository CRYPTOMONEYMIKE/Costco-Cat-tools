import { buildPlainEnglishSummary } from "./copy";
import {
  buildStressTable,
  classifyHealth,
  loanToValue,
  liquidationOraclePrice,
  bpsToPercent,
  paramToPercent,
  paramToRatio,
  rawToUi,
  tokenUsdPrice,
  totalDebtRaw,
  vaultOracleUi,
} from "./math";
import type { BorrowPosition, PositionHealth, Vault, WhatIfResult } from "./types";
import { isCorrelatedVault, tokenSymbol } from "./vault";

export function debtUsdValue(debtUi: number, vault: Vault, oracleUi: number, collateralUsd: number): number {
  if (debtUi <= 0) return 0;
  const priced = debtUi * tokenUsdPrice(vault.borrowToken.price);
  if (priced > 0) return priced;
  if (oracleUi > 0) return debtUi; // oracle already quotes collateral in debt units
  return collateralUsd;
}

export function analyzeAmounts(
  vault: Vault,
  collateralUi: number,
  debtUi: number,
  isLiquidated = false,
): Omit<WhatIfResult, "maxBorrowUi"> {
  const correlated = isCorrelatedVault(vault);
  const oracleUi = vaultOracleUi(vault);
  const collateralSymbol = tokenSymbol(vault.supplyToken);
  const debtSymbol = tokenSymbol(vault.borrowToken);
  const collateralUsd = collateralUi * tokenUsdPrice(vault.supplyToken.price);
  const debtUsd = debtUsdValue(debtUi, vault, oracleUi, collateralUsd);
  const ltRatio = paramToRatio(vault.liquidationThreshold);
  const ltv = loanToValue(collateralUi, debtUi, oracleUi);
  const liqOracle = liquidationOraclePrice(collateralUi, debtUi, ltRatio);
  const debtPrice = tokenUsdPrice(vault.borrowToken.price);
  const liquidationPriceUsd =
    liqOracle === null ? null : debtPrice > 0 ? liqOracle * debtPrice : liqOracle;
  const verdict = classifyHealth(ltv, ltRatio, isLiquidated);
  const summary = buildPlainEnglishSummary({
    collateralUi,
    debtUi,
    collateralUsd,
    debtUsd,
    collateralSymbol,
    debtSymbol,
    ltvPct: ltv * 100,
    liquidationThresholdPct: paramToPercent(vault.liquidationThreshold),
    dropBuffer: verdict.dropBuffer,
    liquidationPriceUsd,
    liquidationOracle: liqOracle,
    liquidationPenaltyPct: bpsToPercent(vault.liquidationPenalty),
    correlated,
    verdict,
  });

  return {
    vault,
    correlated,
    collateralUi,
    debtUi,
    collateralUsd,
    debtUsd,
    oracleUi,
    ltv,
    ltvPct: ltv * 100,
    collateralFactorPct: paramToPercent(vault.collateralFactor),
    liquidationThresholdPct: paramToPercent(vault.liquidationThreshold),
    liquidationPenaltyPct: bpsToPercent(vault.liquidationPenalty),
    liquidationOracle: liqOracle,
    liquidationPriceUsd,
    dropBuffer: verdict.dropBuffer,
    verdict,
    summary,
    stress: buildStressTable(ltv, ltRatio, correlated),
  };
}

export function analyzePosition(position: BorrowPosition): PositionHealth {
  const vault = position.vault;
  const collateralUi = rawToUi(position.supply, vault.supplyToken.decimals);
  const debtRaw = totalDebtRaw(position.borrow, position.dustBorrow);
  const debtUi = rawToUi(debtRaw.toString(), vault.borrowToken.decimals);
  const analyzed = analyzeAmounts(vault, collateralUi, debtUi, position.isLiquidated);
  return {
    position,
    ...analyzed,
    collateralSymbol: tokenSymbol(vault.supplyToken),
    debtSymbol: tokenSymbol(vault.borrowToken),
  };
}

export function simulateWhatIf(vault: Vault, collateralUi: number, debtUi: number): WhatIfResult {
  const analyzed = analyzeAmounts(vault, collateralUi, debtUi, false);
  const maxBorrowUi =
    collateralUi * analyzed.oracleUi * paramToRatio(vault.collateralFactor);
  return { ...analyzed, maxBorrowUi };
}

