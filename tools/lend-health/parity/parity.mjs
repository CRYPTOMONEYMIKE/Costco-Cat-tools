// parity.ts
import { readFileSync } from "fs";

// src/math.ts
var PARAM_SCALE = 1e3;
var PENALTY_BPS_SCALE = 100;
var ORACLE_SCALE = 1e15;
function paramToRatio(raw) {
  return Number(raw) / PARAM_SCALE;
}
function paramToPercent(raw) {
  return Number(raw) / 10;
}
function bpsToPercent(raw) {
  return Number(raw) / PENALTY_BPS_SCALE;
}
function oracleToUi(raw) {
  const value = Number(raw ?? 0);
  if (!Number.isFinite(value) || value <= 0) return 0;
  return value / ORACLE_SCALE;
}
function rawToUi(raw, decimals) {
  const value = Number(raw ?? 0);
  if (!Number.isFinite(value)) return 0;
  return value / 10 ** decimals;
}
function totalDebtRaw(borrow, dustBorrow) {
  return BigInt(borrow || "0") + BigInt(dustBorrow || "0");
}
function liquidationOraclePrice(collateralUi, debtUi, liquidationThresholdRatio) {
  if (collateralUi <= 0 || debtUi <= 0 || liquidationThresholdRatio <= 0) return null;
  return debtUi / (collateralUi * liquidationThresholdRatio);
}
function loanToValue(collateralUi, debtUi, oracleUi) {
  if (debtUi <= 0) return 0;
  if (collateralUi <= 0 || oracleUi <= 0) return Number.POSITIVE_INFINITY;
  return debtUi / (collateralUi * oracleUi);
}
function dropBuffer(ltv, liquidationThresholdRatio) {
  if (ltv <= 0) return 1;
  if (!Number.isFinite(ltv) || liquidationThresholdRatio <= 0) return 0;
  return 1 - ltv / liquidationThresholdRatio;
}
function classifyHealth(ltv, liquidationThresholdRatio, isLiquidated) {
  const buffer = dropBuffer(ltv, liquidationThresholdRatio);
  if (isLiquidated || ltv >= liquidationThresholdRatio) {
    return {
      band: "liquidatable",
      label: isLiquidated ? "Liquidated" : "Liquidatable",
      dropBuffer: buffer
    };
  }
  if (buffer > 0.3) {
    return { band: "safe", label: "Safe Cushion", dropBuffer: buffer };
  }
  if (buffer >= 0.1) {
    return { band: "watch", label: "Watch Closely", dropBuffer: buffer };
  }
  return { band: "danger", label: "Danger Zone", dropBuffer: buffer };
}
function stressDrops(correlated) {
  return correlated ? [0.01, 0.02, 0.05] : [0.1, 0.2, 0.3];
}
function buildStressTable(ltv, liquidationThresholdRatio, correlated) {
  return stressDrops(correlated).map((drop) => {
    const projected = drop >= 1 ? Number.POSITIVE_INFINITY : ltv / (1 - drop);
    return {
      dropPct: drop * 100,
      projectedLtvPct: projected * 100,
      crossesLiquidation: projected >= liquidationThresholdRatio
    };
  });
}
function vaultOracleUi(vault) {
  return oracleToUi(vault.oraclePriceLiquidate || vault.oraclePrice);
}
function tokenUsdPrice(price) {
  const value = Number(price ?? 0);
  return Number.isFinite(value) ? value : 0;
}
function formatPct(value, digits = 2) {
  if (!Number.isFinite(value)) return "n/a";
  return `${value.toFixed(digits)}%`;
}
function formatAmount(value, digits = 6) {
  if (!Number.isFinite(value)) return "n/a";
  if (value === 0) return "0";
  if (Math.abs(value) >= 1e3) return value.toLocaleString("en-US", { maximumFractionDigits: 2 });
  if (Math.abs(value) >= 1) return value.toLocaleString("en-US", { maximumFractionDigits: 4 });
  return value.toLocaleString("en-US", { maximumFractionDigits: digits });
}
function formatUsd(value) {
  if (!Number.isFinite(value)) return "n/a";
  return value.toLocaleString("en-US", { style: "currency", currency: "USD", maximumFractionDigits: 2 });
}

// src/copy.ts
function buildPlainEnglishSummary(input) {
  const putIn = `You put in ${formatAmount(input.collateralUi)} ${input.collateralSymbol} (~${formatUsd(input.collateralUsd)}) and borrowed ${formatAmount(input.debtUi)} ${input.debtSymbol} (~${formatUsd(input.debtUsd)}).`;
  const ratios = `Your loan is ${formatPct(input.ltvPct)} of your collateral, and liquidation starts at ${formatPct(input.liquidationThresholdPct)}.`;
  const penalty = `If that happens, a ${formatPct(input.liquidationPenaltyPct)} penalty comes out of your collateral.`;
  if (input.debtUi <= 0) {
    return `${putIn} Nothing is borrowed, so there is no liquidation risk on this loan.`;
  }
  if (input.verdict.band === "liquidatable") {
    const alreadyPast = input.ltvPct >= input.liquidationThresholdPct;
    const status = alreadyPast ? "This loan is already at or past the liquidation line." : "Jupiter Lend marks this position as liquidated.";
    if (input.correlated) {
      return `${putIn} ${ratios} ${status} Because ${input.collateralSymbol} and ${input.debtSymbol} move together, the risk is the collateral-to-debt ratio, not a dollar-price drop. ${penalty}`;
    }
    return `${putIn} ${ratios} ${status} ${penalty}`;
  }
  const dropPct = Math.max(0, input.dropBuffer * 100);
  if (input.correlated) {
    const ratioText = input.liquidationOracle === null ? "the vault ratio" : `about ${formatAmount(input.liquidationOracle, 6)} ${input.debtSymbol} per ${input.collateralSymbol}`;
    return `${putIn} ${ratios} This is a correlated vault, so a dollar move in ${input.debtSymbol === "SOL" ? "SOL" : "the shared asset"} does not by itself push you toward liquidation. The ${input.collateralSymbol}-to-${input.debtSymbol} ratio would have to fall about ${formatPct(dropPct)} (to ${ratioText}) before liquidation. Borrow interest creeping up can also shrink that cushion. ${penalty}`;
  }
  const priceText = input.liquidationPriceUsd === null ? "the liquidation price" : `~${formatUsd(input.liquidationPriceUsd)}`;
  return `${putIn} ${ratios} ${input.collateralSymbol} would have to fall about ${formatPct(dropPct)} (to ${priceText}) before liquidation. ${penalty}`;
}

// src/vault.ts
var SOL_LIKE = /* @__PURE__ */ new Set([
  "SOL",
  "WSOL",
  "JUPSOL",
  "JITOSOL",
  "MSOL",
  "INF",
  "FWDSOL",
  "DFDVSOL",
  "JAPANSOL",
  "RKUSOL",
  "BSOL",
  "HSOL",
  "JSOL",
  "LAINESOL",
  "EDGESOL"
]);
var STABLES = /* @__PURE__ */ new Set(["USDC", "USDT", "USDG", "USDS", "JUPUSD", "USDGO", "PYUSD", "USDE", "UXD", "EURC"]);
var BTC_LIKE = /* @__PURE__ */ new Set(["CBBTC", "WBTC", "XBTC", "LBTC", "ZBTC", "TBTC"]);
function tokenSymbol(token) {
  return token.uiSymbol || token.symbol;
}
function normalize(symbol) {
  return symbol.replace(/[^a-zA-Z0-9]/g, "").toUpperCase();
}
function isSolLike(symbol) {
  const key = normalize(symbol);
  return SOL_LIKE.has(key) || key.endsWith("SOL") || key.startsWith("NS");
}
function isCorrelatedVault(vault) {
  if (vault.metadata?.pegged) return true;
  const collateral = tokenSymbol(vault.supplyToken);
  const debt = tokenSymbol(vault.borrowToken);
  const left = normalize(collateral);
  const right = normalize(debt);
  if (left === right) return true;
  if ((left === "SOL" || left === "WSOL") && (right === "SOL" || right === "WSOL")) return true;
  if (isSolLike(collateral) && isSolLike(debt)) return true;
  if (STABLES.has(left) && STABLES.has(right)) return true;
  if (BTC_LIKE.has(left) && BTC_LIKE.has(right)) return true;
  return false;
}

// src/health.ts
function debtUsdValue(debtUi, vault, oracleUi, collateralUsd) {
  if (debtUi <= 0) return 0;
  const priced = debtUi * tokenUsdPrice(vault.borrowToken.price);
  if (priced > 0) return priced;
  if (oracleUi > 0) return debtUi;
  return collateralUsd;
}
function analyzeAmounts(vault, collateralUi, debtUi, isLiquidated = false) {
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
  const liquidationPriceUsd = liqOracle === null ? null : debtPrice > 0 ? liqOracle * debtPrice : liqOracle;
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
    verdict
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
    stress: buildStressTable(ltv, ltRatio, correlated)
  };
}
function analyzePosition(position) {
  const vault = position.vault;
  const collateralUi = rawToUi(position.supply, vault.supplyToken.decimals);
  const debtRaw = totalDebtRaw(position.borrow, position.dustBorrow);
  const debtUi = rawToUi(debtRaw.toString(), vault.borrowToken.decimals);
  const analyzed = analyzeAmounts(vault, collateralUi, debtUi, position.isLiquidated);
  return {
    position,
    ...analyzed,
    collateralSymbol: tokenSymbol(vault.supplyToken),
    debtSymbol: tokenSymbol(vault.borrowToken)
  };
}

// src/positions.ts
function borrowAmountRaw(position) {
  return BigInt(position.borrow || "0");
}
function isActiveBorrowPosition(position) {
  return borrowAmountRaw(position) > 0n;
}
function filterActiveBorrowPositions(positions) {
  return positions.filter(isActiveBorrowPosition);
}

// parity.ts
var files = process.argv.slice(2);
for (const f of files) {
  const positions = JSON.parse(readFileSync(f, "utf8"));
  const hs = filterActiveBorrowPositions(positions).map(analyzePosition);
  for (const h of hs) console.log(JSON.stringify({ file: f, vault: h.vault.id, band: h.verdict.band, label: h.verdict.label, ltvPct: h.ltvPct, drop: h.dropBuffer, liqUsd: h.liquidationPriceUsd, liqOracle: h.liquidationOracle, penalty: h.liquidationPenaltyPct, correlated: h.correlated, summary: h.summary, stress: h.stress }));
}
