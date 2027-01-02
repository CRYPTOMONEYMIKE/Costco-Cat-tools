import type {
  Analysis,
  CurvePoint,
  PoolState,
  RiskLevel,
  ScenarioResult,
  SellResult,
  TokenInputs,
  UnlockPoint,
  Valuation,
} from "./types";

export const WHALE_CIRCULATING_FRACTION = 0.05;
export const INSIDER_TOTAL_FRACTION = 0.2;
export const UNLOCK_MONTHS = 12;

export function clamp(value: number, min: number, max: number): number {
  if (!Number.isFinite(value)) return min;
  return Math.min(max, Math.max(min, value));
}

export function sanitizeInputs(raw: TokenInputs): TokenInputs {
  const drafted = draftInputs(raw);
  const circulatingSupply =
    drafted.totalSupply > 0
      ? clamp(drafted.circulatingSupply, 0, drafted.totalSupply)
      : drafted.circulatingSupply;
  return { ...drafted, circulatingSupply };
}

export function draftInputs(raw: TokenInputs): TokenInputs {
  return {
    circulatingSupply: Math.max(0, finiteOrZero(raw.circulatingSupply)),
    totalSupply: Math.max(0, finiteOrZero(raw.totalSupply)),
    price: Math.max(0, finiteOrZero(raw.price)),
    poolLiquidityUsd: Math.max(0, finiteOrZero(raw.poolLiquidityUsd)),
    top10HolderPct: clamp(finiteOrZero(raw.top10HolderPct), 0, 100),
    monthlyUnlockPct: clamp(finiteOrZero(raw.monthlyUnlockPct), 0, 100),
    nextCliffPct: clamp(finiteOrZero(raw.nextCliffPct), 0, 100),
    positionUsd: Math.max(0, finiteOrZero(raw.positionUsd)),
  };
}

export function clampCirculatingToTotal(raw: TokenInputs): TokenInputs {
  const drafted = draftInputs(raw);
  if (drafted.totalSupply > 0 && drafted.circulatingSupply > drafted.totalSupply) {
    return { ...drafted, circulatingSupply: drafted.totalSupply };
  }
  return drafted;
}

function finiteOrZero(value: number): number {
  return Number.isFinite(value) ? value : 0;
}

export function marketCapFromPrice(circulatingSupply: number, price: number): number {
  return Math.max(0, circulatingSupply) * Math.max(0, price);
}

export function priceFromMarketCap(circulatingSupply: number, marketCap: number): number {
  if (!(circulatingSupply > 0) || !Number.isFinite(marketCap) || marketCap < 0) return 0;
  return marketCap / circulatingSupply;
}

export function computeValuation(raw: TokenInputs): Valuation {
  const inputs = sanitizeInputs(raw);
  const marketCap = marketCapFromPrice(inputs.circulatingSupply, inputs.price);
  const fdv = inputs.totalSupply * inputs.price;
  const floatRatio = inputs.totalSupply > 0 ? inputs.circulatingSupply / inputs.totalSupply : 0;
  const overhangRatio = inputs.totalSupply > 0 ? 1 - floatRatio : 0;
  const overhangMultiplier =
    inputs.circulatingSupply > 0 ? inputs.totalSupply / inputs.circulatingSupply : Number.POSITIVE_INFINITY;
  const lpToMcap = marketCap > 0 ? inputs.poolLiquidityUsd / marketCap : 0;
  return {
    circulatingSupply: inputs.circulatingSupply,
    totalSupply: inputs.totalSupply,
    price: inputs.price,
    marketCap,
    fdv,
    floatRatio,
    overhangRatio,
    overhangMultiplier,
    lpToMcap,
    lockedSupply: Math.max(0, inputs.totalSupply - inputs.circulatingSupply),
  };
}

export function poolFromInputs(raw: TokenInputs): PoolState {
  const inputs = sanitizeInputs(raw);
  const quoteReserve = inputs.poolLiquidityUsd / 2;
  const spotPrice = inputs.price;
  const tokenReserve = spotPrice > 0 ? quoteReserve / spotPrice : 0;
  return {
    tokenReserve,
    quoteReserve,
    spotPrice,
    k: tokenReserve * quoteReserve,
  };
}

export function sellTokens(pool: PoolState, tokensIn: number): SellResult {
  const amount = Math.max(0, finiteOrZero(tokensIn));
  const sellUsdAtSpot = amount * Math.max(0, pool.spotPrice);
  const emptyPool = !(pool.quoteReserve > 0) || !(pool.tokenReserve > 0) || !(pool.spotPrice > 0);

  if (emptyPool) {
    return {
      tokensIn: amount,
      quoteOut: 0,
      effectivePrice: 0,
      priceImpactPct: amount > 0 ? 100 : 0,
      newSpotPrice: 0,
      canExit: false,
      sellUsdAtSpot,
    };
  }

  if (amount === 0) {
    return {
      tokensIn: 0,
      quoteOut: 0,
      effectivePrice: pool.spotPrice,
      priceImpactPct: 0,
      newSpotPrice: pool.spotPrice,
      canExit: true,
      sellUsdAtSpot: 0,
    };
  }

  const quoteOut = (pool.quoteReserve * amount) / (pool.tokenReserve + amount);
  const effectivePrice = quoteOut / amount;
  const priceImpactPct = (1 - effectivePrice / pool.spotPrice) * 100;
  const newQuote = pool.quoteReserve - quoteOut;
  const newTokens = pool.tokenReserve + amount;
  const newSpotPrice = newTokens > 0 ? newQuote / newTokens : 0;

  return {
    tokensIn: amount,
    quoteOut,
    effectivePrice,
    priceImpactPct,
    newSpotPrice,
    canExit: true,
    sellUsdAtSpot,
  };
}

export function sellUsdNotional(pool: PoolState, usdNotional: number): SellResult {
  const usd = Math.max(0, finiteOrZero(usdNotional));
  if (!(pool.spotPrice > 0) || !(pool.tokenReserve > 0) || !(pool.quoteReserve > 0)) {
    return {
      tokensIn: 0,
      quoteOut: 0,
      effectivePrice: 0,
      priceImpactPct: usd > 0 ? 100 : 0,
      newSpotPrice: 0,
      canExit: false,
      sellUsdAtSpot: usd,
    };
  }
  return sellTokens(pool, usd / pool.spotPrice);
}

export function unlockTimeline(raw: TokenInputs, months = UNLOCK_MONTHS): UnlockPoint[] {
  const inputs = sanitizeInputs(raw);
  const total = inputs.totalSupply;
  let circulating = inputs.circulatingSupply;
  const marketCap = marketCapFromPrice(circulating, inputs.price);
  const monthlyTokens = (inputs.monthlyUnlockPct / 100) * total;
  const cliffTokens = (inputs.nextCliffPct / 100) * total;
  const points: UnlockPoint[] = [
    {
      month: 0,
      circulating,
      locked: Math.max(0, total - circulating),
      unlockedThisMonth: 0,
      priceToHoldMcap: circulating > 0 ? marketCap / circulating : 0,
      floatRatio: total > 0 ? circulating / total : 0,
    },
  ];

  for (let month = 1; month <= months; month += 1) {
    const locked = Math.max(0, total - circulating);
    let unlock = monthlyTokens;
    if (month === 1) unlock += cliffTokens;
    unlock = Math.min(unlock, locked);
    circulating += unlock;
    points.push({
      month,
      circulating,
      locked: Math.max(0, total - circulating),
      unlockedThisMonth: unlock,
      priceToHoldMcap: circulating > 0 ? marketCap / circulating : 0,
      floatRatio: total > 0 ? circulating / total : 0,
    });
  }

  return points;
}

export function slippageCurve(pool: PoolState, maxUsd: number, steps = 48): CurvePoint[] {
  const cap = Math.max(0, finiteOrZero(maxUsd));
  const count = Math.max(1, Math.floor(steps));
  const points: CurvePoint[] = [];
  for (let i = 0; i <= count; i += 1) {
    const sellUsd = (cap * i) / count;
    const sell = sellUsdNotional(pool, sellUsd);
    points.push({
      sellUsd,
      impactPct: sell.priceImpactPct,
      quoteOut: sell.quoteOut,
    });
  }
  return points;
}

export function scoreRisk(raw: TokenInputs, valuation: Valuation, you: SellResult, insiders: SellResult): {
  riskScore: number;
  riskLevel: RiskLevel;
} {
  const inputs = sanitizeInputs(raw);
  let score = 0;

  if (valuation.floatRatio < 0.15) score += 28;
  else if (valuation.floatRatio < 0.3) score += 18;
  else if (valuation.floatRatio < 0.5) score += 8;

  if (valuation.lpToMcap < 0.02) score += 26;
  else if (valuation.lpToMcap < 0.05) score += 16;
  else if (valuation.lpToMcap < 0.1) score += 8;

  if (you.priceImpactPct >= 25) score += 22;
  else if (you.priceImpactPct >= 10) score += 14;
  else if (you.priceImpactPct >= 3) score += 6;

  if (inputs.top10HolderPct >= 70) score += 16;
  else if (inputs.top10HolderPct >= 45) score += 10;
  else if (inputs.top10HolderPct >= 30) score += 4;

  if (inputs.nextCliffPct >= 10 || inputs.monthlyUnlockPct >= 5) score += 12;
  else if (inputs.nextCliffPct >= 4 || inputs.monthlyUnlockPct >= 2) score += 6;

  if (insiders.priceImpactPct >= 40) score += 8;

  if (!(inputs.poolLiquidityUsd > 0) || !(inputs.price > 0)) score = Math.max(score, 90);

  const riskScore = clamp(score, 0, 100);
  let riskLevel: RiskLevel = "healthy";
  if (riskScore >= 75) riskLevel = "extreme";
  else if (riskScore >= 50) riskLevel = "high";
  else if (riskScore >= 25) riskLevel = "caution";
  return { riskScore, riskLevel };
}

export function analyze(raw: TokenInputs): Analysis {
  const inputs = sanitizeInputs(raw);
  const valuation = computeValuation(inputs);
  const pool = poolFromInputs(inputs);
  const you = sellUsdNotional(pool, inputs.positionUsd);
  const whaleTokens = inputs.circulatingSupply * WHALE_CIRCULATING_FRACTION;
  const insiderTokens = inputs.totalSupply * INSIDER_TOTAL_FRACTION;
  const whale = sellTokens(pool, whaleTokens);
  const insiders = sellTokens(pool, insiderTokens);
  const scenarios: ScenarioResult[] = [
    { id: "you", label: "You sell your position", tokensSold: you.tokensIn, sell: you },
    { id: "whale", label: "A 5% whale sells", tokensSold: whaleTokens, sell: whale },
    { id: "insiders", label: "Insiders dump 20% of supply", tokensSold: insiderTokens, sell: insiders },
  ];
  const unlocks = unlockTimeline(inputs);
  const curveMax = Math.max(
    inputs.positionUsd * 4,
    whale.sellUsdAtSpot,
    Math.min(insiders.sellUsdAtSpot, Math.max(inputs.poolLiquidityUsd * 2, inputs.positionUsd, 1)),
    1,
  );
  const curve = slippageCurve(pool, curveMax);
  const { riskScore, riskLevel } = scoreRisk(inputs, valuation, you, insiders);
  return {
    inputs,
    valuation,
    pool,
    you,
    whale,
    insiders,
    scenarios,
    unlocks,
    curve,
    riskLevel,
    riskScore,
  };
}
