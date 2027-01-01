export type TokenInfo = {
  address: string;
  chainId?: string;
  name: string;
  symbol: string;
  uiSymbol?: string;
  decimals: number;
  logoUrl?: string;
  price?: string;
  updatedAt?: string;
};

export type VaultMetadata = {
  maxLeverage?: boolean;
  nativeStake?: boolean;
  pegged?: boolean;
  hidden?: boolean;
  multiply?: { enabled?: boolean; reduceFactor?: number };
};

export type Vault = {
  id: number;
  address: string;
  type?: number;
  supplyToken: TokenInfo;
  borrowToken: TokenInfo;
  collateralFactor: string;
  liquidationThreshold: string;
  liquidationMaxLimit?: string;
  liquidationPenalty: string;
  oracle?: string;
  oraclePrice: string;
  oraclePriceOperate?: string;
  oraclePriceLiquidate?: string;
  oracleTimestamp?: number;
  metadata?: VaultMetadata;
  borrowRate?: string;
  supplyRate?: string;
};

export type BorrowPosition = {
  id: number;
  vaultId: number;
  address: string;
  supply: string;
  beforeSupply?: string;
  borrow: string;
  beforeBorrow?: string;
  isLiquidated: boolean;
  supplyLiquidation?: string;
  borrowLiquidation?: string;
  isSupplyPosition: boolean;
  tick?: number;
  tickId?: number;
  dustBorrow?: string;
  ownerAddress: string;
  vault: Vault;
  config?: Record<string, unknown>;
};

export type HealthBand = "safe" | "watch" | "danger" | "liquidatable";

export type HealthVerdict = {
  band: HealthBand;
  label: string;
  dropBuffer: number;
};

export type StressRow = {
  dropPct: number;
  projectedLtvPct: number;
  crossesLiquidation: boolean;
};

export type PositionHealth = {
  position: BorrowPosition;
  vault: Vault;
  correlated: boolean;
  collateralSymbol: string;
  debtSymbol: string;
  collateralUi: number;
  debtUi: number;
  collateralUsd: number;
  debtUsd: number;
  oracleUi: number;
  ltv: number;
  ltvPct: number;
  collateralFactorPct: number;
  liquidationThresholdPct: number;
  liquidationPenaltyPct: number;
  liquidationOracle: number | null;
  liquidationPriceUsd: number | null;
  dropBuffer: number;
  verdict: HealthVerdict;
  summary: string;
  stress: StressRow[];
};

export type WhatIfResult = {
  vault: Vault;
  correlated: boolean;
  collateralUi: number;
  debtUi: number;
  collateralUsd: number;
  debtUsd: number;
  oracleUi: number;
  ltv: number;
  ltvPct: number;
  collateralFactorPct: number;
  liquidationThresholdPct: number;
  liquidationPenaltyPct: number;
  liquidationOracle: number | null;
  liquidationPriceUsd: number | null;
  dropBuffer: number;
  verdict: HealthVerdict;
  summary: string;
  stress: StressRow[];
  maxBorrowUi: number;
};

