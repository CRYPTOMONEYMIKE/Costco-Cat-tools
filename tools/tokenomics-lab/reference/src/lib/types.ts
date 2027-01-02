export type TokenInputs = {
  circulatingSupply: number;
  totalSupply: number;
  price: number;
  poolLiquidityUsd: number;
  top10HolderPct: number;
  monthlyUnlockPct: number;
  nextCliffPct: number;
  positionUsd: number;
};

export type PresetId =
  | "healthy-fair-launch"
  | "low-float-unlock"
  | "thin-lp-microcap"
  | "bundled-insider"
  | "custom";

export type Preset = {
  id: PresetId;
  name: string;
  blurb: string;
  inputs: TokenInputs;
};

export type RiskLevel = "healthy" | "caution" | "high" | "extreme";

export type PoolState = {
  tokenReserve: number;
  quoteReserve: number;
  spotPrice: number;
  k: number;
};

export type SellResult = {
  tokensIn: number;
  quoteOut: number;
  effectivePrice: number;
  priceImpactPct: number;
  newSpotPrice: number;
  canExit: boolean;
  sellUsdAtSpot: number;
};

export type Valuation = {
  circulatingSupply: number;
  totalSupply: number;
  price: number;
  marketCap: number;
  fdv: number;
  floatRatio: number;
  overhangRatio: number;
  overhangMultiplier: number;
  lpToMcap: number;
  lockedSupply: number;
};

export type UnlockPoint = {
  month: number;
  circulating: number;
  locked: number;
  unlockedThisMonth: number;
  priceToHoldMcap: number;
  floatRatio: number;
};

export type CurvePoint = {
  sellUsd: number;
  impactPct: number;
  quoteOut: number;
};

export type ScenarioId = "you" | "whale" | "insiders";

export type ScenarioResult = {
  id: ScenarioId;
  label: string;
  tokensSold: number;
  sell: SellResult;
};

export type Analysis = {
  inputs: TokenInputs;
  valuation: Valuation;
  pool: PoolState;
  you: SellResult;
  whale: SellResult;
  insiders: SellResult;
  scenarios: ScenarioResult[];
  unlocks: UnlockPoint[];
  curve: CurvePoint[];
  riskLevel: RiskLevel;
  riskScore: number;
};
