import { formatPct, formatPrice, formatRatio, formatTokens, formatUsd, formatUsdExact } from "./format";
import type { Analysis, Preset, RiskLevel } from "./types";

export const RISK_LABEL: Record<RiskLevel, string> = {
  healthy: "Looks relatively healthy",
  caution: "Some warning signs",
  high: "High risk for late buyers",
  extreme: "Exit liquidity looks like the product",
};

export function floatSentence(analysis: Analysis): string {
  const floatPct = analysis.valuation.floatRatio * 100;
  const overhangPct = analysis.valuation.overhangRatio * 100;
  if (analysis.valuation.totalSupply <= 0) {
    return "Total supply is zero, so float and FDV cannot be measured.";
  }
  if (analysis.valuation.floatRatio >= 0.999) {
    return "All of the supply is already circulating — there is no unlock overhang left.";
  }
  const prefix = floatPct >= 50 ? "" : "Only ";
  return `${prefix}${formatPct(floatPct, 0)} of supply is circulating — ${formatPct(overhangPct, 0)} overhang waiting to unlock.`;
}

export function kidSummary(analysis: Analysis, presetName: string): { headline: string; body: string; tips: string[] } {
  const { valuation, you, whale, insiders, inputs } = analysis;
  const headline = RISK_LABEL[analysis.riskLevel];
  const parts: string[] = [];

  parts.push(
    `${presetName}: market cap is ${formatUsd(valuation.marketCap)} while FDV is ${formatUsd(valuation.fdv)}.`,
  );
  parts.push(floatSentence(analysis));

  if (!(inputs.poolLiquidityUsd > 0)) {
    parts.push("The pool has no liquidity, so a sell cannot get cash out.");
  } else if (you.priceImpactPct >= 10) {
    parts.push(
      `If you sell ${formatUsd(inputs.positionUsd)}, the pool pays about ${formatUsdExact(you.quoteOut)} — that is ${formatPct(you.priceImpactPct)} worse than the chart price.`,
    );
  } else {
    parts.push(
      `A ${formatUsd(inputs.positionUsd)} sell looks manageable here: you would get about ${formatUsdExact(you.quoteOut)} after ${formatPct(you.priceImpactPct)} price impact.`,
    );
  }

  if (whale.priceImpactPct >= 15) {
    parts.push(
      `A whale selling 5% of circulating supply would smash the price by about ${formatPct(whale.priceImpactPct)}.`,
    );
  }

  if (inputs.top10HolderPct >= 45) {
    parts.push(
      `The top 10 wallets hold ${formatPct(inputs.top10HolderPct, 0)}. If insiders dump 20% of supply, impact is about ${formatPct(insiders.priceImpactPct)}.`,
    );
  }

  const last = analysis.unlocks[analysis.unlocks.length - 1];
  if (last && last.circulating > valuation.circulatingSupply && valuation.price > 0) {
    parts.push(
      `If unlocks keep coming, price would need to fall toward ${formatPrice(last.priceToHoldMcap)} just to keep market cap flat in 12 months.`,
    );
  }

  const tips = [
    "Market cap uses only coins that can trade today. FDV pretends every coin is already out.",
    "A constant-product pool (x · y = k) pays less per coin as your sell gets bigger.",
    "Unlocks add new coins. If demand stays the same, price has to drop to hold market cap still.",
  ];

  return { headline, body: parts.join(" "), tips };
}

export function technicalLines(analysis: Analysis): string[] {
  const { valuation, pool, you, inputs } = analysis;
  return [
    `Market cap = circulating × price = ${formatTokens(valuation.circulatingSupply)} × ${formatPrice(valuation.price)} = ${formatUsdExact(valuation.marketCap)}`,
    `FDV = total supply × price = ${formatTokens(valuation.totalSupply)} × ${formatPrice(valuation.price)} = ${formatUsdExact(valuation.fdv)}`,
    `Float ratio = circulating / total = ${formatPct(valuation.floatRatio * 100, 2)}`,
    `Overhang multiplier (FDV / market cap) = ${formatRatio(valuation.overhangMultiplier)}`,
    `LP-to-market-cap = ${formatUsdExact(inputs.poolLiquidityUsd)} / ${formatUsdExact(valuation.marketCap)} = ${formatPct(valuation.lpToMcap * 100, 2)}`,
    `Pool split 50/50: token reserve x = ${formatTokens(pool.tokenReserve)}, quote reserve y = ${formatUsdExact(pool.quoteReserve)}`,
    `k = x · y = ${pool.k.toExponential(6)}`,
    `Your sell: tokens in = ${formatTokens(you.tokensIn)}, quote out = y − k / (x + tokens in) = ${formatUsdExact(you.quoteOut)}`,
    `Effective exit price = quote out / tokens in = ${formatPrice(you.effectivePrice)}`,
    `Price impact = 1 − effective / spot = ${formatPct(you.priceImpactPct, 2)}`,
    "Educational model uses a fee-free constant-product AMM. Real pools also charge swap fees.",
  ];
}

export function plainTextSummary(analysis: Analysis, preset: Preset, stamp: string): string {
  const kid = kidSummary(analysis, preset.name);
  const { valuation, you, whale, insiders, inputs } = analysis;
  return [
    "Costco Cat Tokenomics Lab",
    stamp,
    `Scenario: ${preset.name}`,
    `Verdict: ${kid.headline} (score ${analysis.riskScore}/100)`,
    kid.body,
    "",
    `Price: ${formatPrice(inputs.price)}`,
    `Circulating / total: ${formatTokens(inputs.circulatingSupply)} / ${formatTokens(inputs.totalSupply)}`,
    `Market cap: ${formatUsdExact(valuation.marketCap)}`,
    `FDV: ${formatUsdExact(valuation.fdv)}`,
    `Float: ${formatPct(valuation.floatRatio * 100, 2)}`,
    `Pool liquidity: ${formatUsdExact(inputs.poolLiquidityUsd)}`,
    `LP / market cap: ${formatPct(valuation.lpToMcap * 100, 2)}`,
    `Top-10 holders: ${formatPct(inputs.top10HolderPct, 1)}`,
    `Monthly unlock: ${formatPct(inputs.monthlyUnlockPct, 2)} · next cliff: ${formatPct(inputs.nextCliffPct, 2)}`,
    `Your sell ${formatUsdExact(inputs.positionUsd)} → receive ${formatUsdExact(you.quoteOut)} (impact ${formatPct(you.priceImpactPct, 2)})`,
    `5% whale impact: ${formatPct(whale.priceImpactPct, 2)} · receive ${formatUsdExact(whale.quoteOut)}`,
    `Insider 20% dump impact: ${formatPct(insiders.priceImpactPct, 2)} · receive ${formatUsdExact(insiders.quoteOut)}`,
    "",
    "NFA · Research aid only. Not affiliated with Costco Wholesale.",
  ].join("\n");
}
