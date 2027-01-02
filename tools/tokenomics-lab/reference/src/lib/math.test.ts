import { describe, expect, it } from "vitest";
import {
  analyze,
  clampCirculatingToTotal,
  computeValuation,
  draftInputs,
  poolFromInputs,
  priceFromMarketCap,
  sellTokens,
  sellUsdNotional,
  unlockTimeline,
} from "./math";
import { PRESETS } from "./presets";
import type { TokenInputs } from "./types";

const base: TokenInputs = {
  circulatingSupply: 1_000,
  totalSupply: 1_000,
  price: 1,
  poolLiquidityUsd: 2_000,
  top10HolderPct: 20,
  monthlyUnlockPct: 0,
  nextCliffPct: 0,
  positionUsd: 100,
};

describe("constant-product slippage", () => {
  it("matches x * y = k for a known sell", () => {
    const pool = poolFromInputs(base);
    expect(pool.quoteReserve).toBe(1_000);
    expect(pool.tokenReserve).toBe(1_000);
    expect(pool.k).toBe(1_000_000);

    const sell = sellTokens(pool, 100);
    expect(sell.quoteOut).toBeCloseTo(1_000 * 100 / 1_100, 10);
    expect(sell.effectivePrice).toBeCloseTo(sell.quoteOut / 100, 10);
    expect(sell.priceImpactPct).toBeCloseTo((1 - sell.effectivePrice / 1) * 100, 10);
    expect(sell.newSpotPrice).toBeCloseTo((1_000 - sell.quoteOut) / 1_100, 10);
    expect(pool.tokenReserve * pool.quoteReserve).toBeCloseTo(
      (pool.tokenReserve + 100) * (pool.quoteReserve - sell.quoteOut),
      8,
    );
  });

  it("converts a USD notional sell at the spot price", () => {
    const pool = poolFromInputs(base);
    const sell = sellUsdNotional(pool, 100);
    expect(sell.tokensIn).toBeCloseTo(100, 10);
    expect(sell.quoteOut).toBeCloseTo(1_000 * 100 / 1_100, 10);
  });

  it("returns zero impact for a zero-size sell", () => {
    const sell = sellTokens(poolFromInputs(base), 0);
    expect(sell.quoteOut).toBe(0);
    expect(sell.priceImpactPct).toBe(0);
    expect(sell.canExit).toBe(true);
  });

  it("treats zero liquidity as a failed exit", () => {
    const pool = poolFromInputs({ ...base, poolLiquidityUsd: 0 });
    const sell = sellUsdNotional(pool, 250);
    expect(sell.canExit).toBe(false);
    expect(sell.quoteOut).toBe(0);
    expect(sell.priceImpactPct).toBe(100);
    expect(sell.effectivePrice).toBe(0);
  });

  it("never pays more quote than the pool holds on a huge sell", () => {
    const pool = poolFromInputs(base);
    const sell = sellTokens(pool, 1e12);
    expect(sell.quoteOut).toBeLessThan(pool.quoteReserve);
    expect(sell.quoteOut).toBeGreaterThan(pool.quoteReserve * 0.999);
    expect(sell.priceImpactPct).toBeGreaterThan(99);
    expect(sell.effectivePrice).toBeLessThan(0.01);
  });
});

describe("FDV, float, and overhang", () => {
  it("computes market cap, FDV, float, and overhang multiplier", () => {
    const valuation = computeValuation({
      ...base,
      circulatingSupply: 120,
      totalSupply: 1_000,
      price: 0.5,
    });
    expect(valuation.marketCap).toBeCloseTo(60, 10);
    expect(valuation.fdv).toBeCloseTo(500, 10);
    expect(valuation.floatRatio).toBeCloseTo(0.12, 10);
    expect(valuation.overhangRatio).toBeCloseTo(0.88, 10);
    expect(valuation.overhangMultiplier).toBeCloseTo(1_000 / 120, 10);
    expect(valuation.lockedSupply).toBe(880);
  });

  it("sets FDV equal to market cap when 100% is circulating", () => {
    const valuation = computeValuation({ ...base, circulatingSupply: 1_000, totalSupply: 1_000, price: 2 });
    expect(valuation.floatRatio).toBe(1);
    expect(valuation.overhangRatio).toBe(0);
    expect(valuation.overhangMultiplier).toBe(1);
    expect(valuation.fdv).toBe(valuation.marketCap);
  });

  it("clamps circulating supply to total supply", () => {
    const valuation = computeValuation({ ...base, circulatingSupply: 5_000, totalSupply: 1_000 });
    expect(valuation.circulatingSupply).toBe(1_000);
    expect(valuation.floatRatio).toBe(1);
  });

  it("does not wipe circulating supply when total supply is cleared while typing", () => {
    const drafted = draftInputs({ ...base, circulatingSupply: 800, totalSupply: 0 });
    expect(drafted.circulatingSupply).toBe(800);
    expect(drafted.totalSupply).toBe(0);
    expect(analyze(drafted).inputs.circulatingSupply).toBe(800);
    expect(analyze(drafted).valuation.totalSupply).toBe(0);
  });

  it("clamps circulating supply to total only after editing finishes", () => {
    const blurred = clampCirculatingToTotal({ ...base, circulatingSupply: 1_200, totalSupply: 1_000 });
    expect(blurred.circulatingSupply).toBe(1_000);
    const cleared = clampCirculatingToTotal({ ...base, circulatingSupply: 800, totalSupply: 0 });
    expect(cleared.circulatingSupply).toBe(800);
  });

  it("derives price from market cap", () => {
    expect(priceFromMarketCap(200, 50)).toBeCloseTo(0.25, 10);
    expect(priceFromMarketCap(0, 50)).toBe(0);
  });
});

describe("unlock dilution", () => {
  it("grows circulating supply and lowers the hold-mcap price", () => {
    const points = unlockTimeline({
      ...base,
      circulatingSupply: 100,
      totalSupply: 200,
      price: 10,
      monthlyUnlockPct: 10,
      nextCliffPct: 0,
    });
    expect(points).toHaveLength(13);
    expect(points[0].circulating).toBe(100);
    expect(points[0].priceToHoldMcap).toBeCloseTo(10, 10);
    expect(points[1].unlockedThisMonth).toBe(20);
    expect(points[1].circulating).toBe(120);
    expect(points[1].priceToHoldMcap).toBeCloseTo(1_000 / 120, 10);
    expect(points[5].circulating).toBe(200);
    expect(points[6].circulating).toBe(200);
    expect(points[12].priceToHoldMcap).toBeCloseTo(5, 10);
  });

  it("applies the next cliff in month 1, then monthly unlocks", () => {
    const points = unlockTimeline({
      ...base,
      circulatingSupply: 100,
      totalSupply: 1_000,
      price: 1,
      monthlyUnlockPct: 2,
      nextCliffPct: 8,
    });
    expect(points[1].unlockedThisMonth).toBe(100);
    expect(points[1].circulating).toBe(200);
    expect(points[2].unlockedThisMonth).toBe(20);
    expect(points[2].circulating).toBe(220);
  });

  it("leaves supply unchanged when unlocks are zero and float is full", () => {
    const points = unlockTimeline({
      ...base,
      circulatingSupply: 1_000,
      totalSupply: 1_000,
      monthlyUnlockPct: 5,
      nextCliffPct: 10,
    });
    expect(points.every((point) => point.circulating === 1_000)).toBe(true);
    expect(points.every((point) => point.unlockedThisMonth === 0)).toBe(true);
  });
});

describe("analyze scenarios", () => {
  it("sizes whale and insider sells from supply", () => {
    const analysis = analyze({
      ...base,
      circulatingSupply: 1_000,
      totalSupply: 2_000,
      price: 1,
      poolLiquidityUsd: 2_000,
      positionUsd: 20,
    });
    expect(analysis.you.tokensIn).toBeCloseTo(20, 10);
    expect(analysis.whale.tokensIn).toBeCloseTo(50, 10);
    expect(analysis.insiders.tokensIn).toBeCloseTo(400, 10);
    expect(analysis.whale.priceImpactPct).toBeGreaterThan(analysis.you.priceImpactPct);
    expect(analysis.insiders.priceImpactPct).toBeGreaterThan(analysis.whale.priceImpactPct);
  });

  it("flags empty liquidity as extreme risk", () => {
    const analysis = analyze({ ...base, poolLiquidityUsd: 0, positionUsd: 100 });
    expect(analysis.you.canExit).toBe(false);
    expect(analysis.riskLevel).toBe("extreme");
  });
});

describe("preset integrity", () => {
  it("ships 4–5 educational presets including custom", () => {
    expect(PRESETS.length).toBeGreaterThanOrEqual(4);
    expect(PRESETS.length).toBeLessThanOrEqual(5);
    expect(PRESETS.map((preset) => preset.id)).toEqual([
      "healthy-fair-launch",
      "low-float-unlock",
      "thin-lp-microcap",
      "bundled-insider",
      "custom",
    ]);
  });

  it("keeps every preset internally consistent", () => {
    for (const preset of PRESETS) {
      const { inputs } = preset;
      expect(preset.name.length).toBeGreaterThan(3);
      expect(inputs.totalSupply).toBeGreaterThan(0);
      expect(inputs.circulatingSupply).toBeGreaterThan(0);
      expect(inputs.circulatingSupply).toBeLessThanOrEqual(inputs.totalSupply);
      expect(inputs.price).toBeGreaterThan(0);
      expect(inputs.poolLiquidityUsd).toBeGreaterThanOrEqual(0);
      expect(inputs.top10HolderPct).toBeGreaterThanOrEqual(0);
      expect(inputs.top10HolderPct).toBeLessThanOrEqual(100);
      expect(inputs.monthlyUnlockPct).toBeGreaterThanOrEqual(0);
      expect(inputs.nextCliffPct).toBeGreaterThanOrEqual(0);
      expect(inputs.positionUsd).toBeGreaterThan(0);
      const analysis = analyze(inputs);
      expect(analysis.valuation.fdv).toBeGreaterThanOrEqual(analysis.valuation.marketCap);
      expect(analysis.unlocks).toHaveLength(13);
    }
  });

  it("makes the healthy preset safer than the trap presets", () => {
    const healthy = analyze(PRESETS[0].inputs);
    const lowFloat = analyze(PRESETS[1].inputs);
    const thinLp = analyze(PRESETS[2].inputs);
    const insider = analyze(PRESETS[3].inputs);
    expect(healthy.riskScore).toBeLessThan(lowFloat.riskScore);
    expect(healthy.riskScore).toBeLessThan(thinLp.riskScore);
    expect(healthy.riskScore).toBeLessThan(insider.riskScore);
    expect(healthy.valuation.floatRatio).toBeGreaterThan(0.7);
    expect(lowFloat.valuation.floatRatio).toBeLessThan(0.2);
    expect(thinLp.valuation.lpToMcap).toBeLessThan(0.03);
    expect(insider.inputs.top10HolderPct).toBeGreaterThan(70);
  });

  it("never uses banned example names or phrases in preset copy", () => {
    const blob = JSON.stringify(PRESETS).toLowerCase();
    expect(blob).not.toContain("$ccat");
    expect(blob).not.toContain("costco cat");
    expect(blob).not.toContain("rug");
    expect(blob).not.toContain("scam");
  });
});
