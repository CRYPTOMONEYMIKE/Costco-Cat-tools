import type { HealthBand, HealthVerdict, StressRow, Vault } from "./types";

/** Jupiter Lend stores collateralFactor and liquidationThreshold on a 1e3 scale: 800 = 80%. */
export const PARAM_SCALE = 1000;
/** liquidationPenalty is stored in basis points: 100 = 1.00%. */
export const PENALTY_BPS_SCALE = 100;
/** Jupiter Lend oracle prices are scaled by 1e15. */
export const ORACLE_SCALE = 1e15;

export function paramToRatio(raw: string | number): number {
  return Number(raw) / PARAM_SCALE;
}

export function paramToPercent(raw: string | number): number {
  return Number(raw) / 10;
}

export function bpsToPercent(raw: string | number): number {
  return Number(raw) / PENALTY_BPS_SCALE;
}

export function oracleToUi(raw: string | number | undefined): number {
  const value = Number(raw ?? 0);
  if (!Number.isFinite(value) || value <= 0) return 0;
  return value / ORACLE_SCALE;
}

export function rawToUi(raw: string | number | undefined, decimals: number): number {
  const value = Number(raw ?? 0);
  if (!Number.isFinite(value)) return 0;
  return value / 10 ** decimals;
}

export function totalDebtRaw(borrow: string | undefined, dustBorrow: string | undefined): bigint {
  return BigInt(borrow || "0") + BigInt(dustBorrow || "0");
}

export function liquidationOraclePrice(
  collateralUi: number,
  debtUi: number,
  liquidationThresholdRatio: number,
): number | null {
  if (collateralUi <= 0 || debtUi <= 0 || liquidationThresholdRatio <= 0) return null;
  return debtUi / (collateralUi * liquidationThresholdRatio);
}

export function loanToValue(collateralUi: number, debtUi: number, oracleUi: number): number {
  if (debtUi <= 0) return 0;
  if (collateralUi <= 0 || oracleUi <= 0) return Number.POSITIVE_INFINITY;
  return debtUi / (collateralUi * oracleUi);
}

export function dropBuffer(ltv: number, liquidationThresholdRatio: number): number {
  if (ltv <= 0) return 1;
  if (!Number.isFinite(ltv) || liquidationThresholdRatio <= 0) return 0;
  return 1 - ltv / liquidationThresholdRatio;
}

export function classifyHealth(
  ltv: number,
  liquidationThresholdRatio: number,
  isLiquidated: boolean,
): HealthVerdict {
  const buffer = dropBuffer(ltv, liquidationThresholdRatio);
  if (isLiquidated || ltv >= liquidationThresholdRatio) {
    return {
      band: "liquidatable",
      label: isLiquidated ? "Liquidated" : "Liquidatable",
      dropBuffer: buffer,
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

export function stressDrops(correlated: boolean): number[] {
  return correlated ? [0.01, 0.02, 0.05] : [0.1, 0.2, 0.3];
}

export function buildStressTable(
  ltv: number,
  liquidationThresholdRatio: number,
  correlated: boolean,
): StressRow[] {
  return stressDrops(correlated).map((drop) => {
    const projected = drop >= 1 ? Number.POSITIVE_INFINITY : ltv / (1 - drop);
    return {
      dropPct: drop * 100,
      projectedLtvPct: projected * 100,
      crossesLiquidation: projected >= liquidationThresholdRatio,
    };
  });
}

export function vaultOracleUi(vault: Vault): number {
  return oracleToUi(vault.oraclePriceLiquidate || vault.oraclePrice);
}

export function tokenUsdPrice(price: string | undefined): number {
  const value = Number(price ?? 0);
  return Number.isFinite(value) ? value : 0;
}

export function formatPct(value: number, digits = 2): string {
  if (!Number.isFinite(value)) return "n/a";
  return `${value.toFixed(digits)}%`;
}

export function formatAmount(value: number, digits = 6): string {
  if (!Number.isFinite(value)) return "n/a";
  if (value === 0) return "0";
  if (Math.abs(value) >= 1000) return value.toLocaleString("en-US", { maximumFractionDigits: 2 });
  if (Math.abs(value) >= 1) return value.toLocaleString("en-US", { maximumFractionDigits: 4 });
  return value.toLocaleString("en-US", { maximumFractionDigits: digits });
}

export function formatUsd(value: number): string {
  if (!Number.isFinite(value)) return "n/a";
  return value.toLocaleString("en-US", { style: "currency", currency: "USD", maximumFractionDigits: 2 });
}

export function formatAsOf(date: Date): string {
  const year = date.getUTCFullYear();
  const month = String(date.getUTCMonth() + 1).padStart(2, "0");
  const day = String(date.getUTCDate()).padStart(2, "0");
  const hours = String(date.getUTCHours()).padStart(2, "0");
  const minutes = String(date.getUTCMinutes()).padStart(2, "0");
  return `${year}-${month}-${day} ${hours}:${minutes} UTC`;
}

export function worstBand(bands: HealthBand[]): HealthBand | null {
  const rank: Record<HealthBand, number> = {
    safe: 0,
    watch: 1,
    danger: 2,
    liquidatable: 3,
  };
  if (bands.length === 0) return null;
  return bands.reduce((worst, band) => (rank[band] > rank[worst] ? band : worst));
}

