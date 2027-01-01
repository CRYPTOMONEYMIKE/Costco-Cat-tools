import { describe, expect, it } from "vitest";
import {
  annualBurnUsd,
  breakEvenGainRate,
  compareVenues,
  monthlyBurnUsd,
  oneWayFeeUsd,
  roundTripFeeRate,
  roundTripFeeUsd,
  recommendedSwitchVenue,
  savingsVsCheapestAnnualUsd,
  tradesPerYear,
  venueById,
  type TradeInputs,
} from "./fees";
import { formatBreakEvenLabel } from "./format";
import { buildHeadline } from "./headline";
import { inputsFromPreset, PRESETS, presetById } from "./presets";
import { pickSolPriceUsd } from "./solPrice";

const baseInputs: TradeInputs = {
  tradeSizeUsd: 100,
  frequencyMode: "day",
  tradesPerPeriod: 2,
  solPriceUsd: 100,
  priorityFeeSol: 0,
  jitoTipSol: 0,
  slippagePct: 0,
  custom: {
    platformFeePct: 0.5,
    priorityFeeSol: 0,
    jitoTipSol: 0,
    slippagePct: 0,
  },
};

function assertFiniteTree(value: unknown): void {
  if (typeof value === "number") {
    expect(Number.isFinite(value)).toBe(true);
    expect(Number.isNaN(value)).toBe(false);
    return;
  }
  if (Array.isArray(value)) {
    value.forEach(assertFiniteTree);
    return;
  }
  if (value && typeof value === "object") {
    Object.values(value).forEach(assertFiniteTree);
  }
}

describe("round-trip fee math", () => {
  it("charges platform fee and slippage on both the buy and the sell", () => {
    const oneWay = oneWayFeeUsd({
      tradeSizeUsd: 100,
      platformFeePct: 1,
      priorityFeeSol: 0,
      jitoTipSol: 0,
      slippagePct: 0.5,
      solPriceUsd: 100,
    });
    // Base network fee is 0.000005 SOL * $100 = $0.0005
    expect(oneWay).toBeCloseTo(1 + 0.5 + 0.0005, 8);
    expect(roundTripFeeUsd(oneWay)).toBeCloseTo(3.001, 8);
    expect(roundTripFeeRate(roundTripFeeUsd(oneWay), 100)).toBeCloseTo(0.03001, 8);
  });

  it("adds priority fees and Jito tips in dollars on each swap", () => {
    const oneWay = oneWayFeeUsd({
      tradeSizeUsd: 50,
      platformFeePct: 1,
      priorityFeeSol: 0.0001,
      jitoTipSol: 0.002,
      slippagePct: 0,
      solPriceUsd: 80,
    });
    const network = (0.000005 + 0.0001 + 0.002) * 80;
    expect(oneWay).toBeCloseTo(0.5 + network, 8);
    expect(roundTripFeeUsd(oneWay)).toBeCloseTo(2 * (0.5 + network), 8);
  });
});

describe("zero-size trade edge case", () => {
  it("never returns NaN or Infinity when trade size is zero", () => {
    const comparison = compareVenues({
      ...baseInputs,
      tradeSizeUsd: 0,
      priorityFeeSol: 0.0001,
      jitoTipSol: 0.002,
      slippagePct: 1,
    });
    assertFiniteTree(comparison);
    for (const venue of comparison.venues) {
      expect(venue.roundTripRate).toBe(0);
      expect(venue.breakEvenGainRate).toBe(0);
    }
  });

  it("treats non-finite inputs as zero instead of poisoning the math", () => {
    const comparison = compareVenues({
      ...baseInputs,
      tradeSizeUsd: Number.NaN,
      tradesPerPeriod: Number.POSITIVE_INFINITY,
      solPriceUsd: Number.NEGATIVE_INFINITY,
    });
    assertFiniteTree(comparison);
  });
});

describe("break-even gain math", () => {
  it("shows why a 15% round-trip fee needs about a 17.6% pump", () => {
    expect(breakEvenGainRate(0.15)).toBeCloseTo(0.15 / 0.85, 10);
    expect(breakEvenGainRate(0.15) * 100).toBeCloseTo(17.647, 3);
  });

  it("returns zero when the round-trip fee is zero or cannot be recovered", () => {
    expect(breakEvenGainRate(0)).toBe(0);
    expect(breakEvenGainRate(1)).toBe(0);
    expect(breakEvenGainRate(1.4)).toBe(0);
    expect(Number.isFinite(breakEvenGainRate(0.99))).toBe(true);
  });

  it("labels an unrecoverable round trip instead of showing 0.0%", () => {
    expect(formatBreakEvenLabel(1, breakEvenGainRate(1))).toBe("Fees >= trade");
    expect(formatBreakEvenLabel(1.25, breakEvenGainRate(1.25))).toBe("Fees >= trade");
    expect(formatBreakEvenLabel(0.15, breakEvenGainRate(0.15))).toBe("17.6%");
  });
});

describe("monthly and annual burn", () => {
  it("counts daily trades across 365 days and splits annual burn into 12 months", () => {
    expect(tradesPerYear("day", 3)).toBe(1095);
    const oneWay = 1.25;
    const annual = annualBurnUsd(oneWay, tradesPerYear("day", 3));
    expect(annual).toBeCloseTo(1.25 * 1095, 8);
    expect(monthlyBurnUsd(annual)).toBeCloseTo(annual / 12, 8);
  });

  it("counts weekly trades across 52 weeks", () => {
    expect(tradesPerYear("week", 4)).toBe(208);
    const comparison = compareVenues({
      ...baseInputs,
      frequencyMode: "week",
      tradesPerPeriod: 4,
      tradeSizeUsd: 250,
    });
    const jupiter = venueById(comparison, "jupiter");
    expect(jupiter.annualBurnUsd).toBeCloseTo(jupiter.oneWayUsd * 208, 8);
    expect(jupiter.monthlyBurnUsd).toBeCloseTo(jupiter.annualBurnUsd / 12, 8);
  });
});

describe("savings calculation", () => {
  it("measures annual savings against the cheapest route and never goes negative", () => {
    expect(savingsVsCheapestAnnualUsd(500, 200)).toBe(300);
    expect(savingsVsCheapestAnnualUsd(200, 200)).toBe(0);
    expect(savingsVsCheapestAnnualUsd(100, 250)).toBe(0);
  });

  it("gives the selected venue a savings figure versus the cheapest venue", () => {
    const comparison = compareVenues({
      ...baseInputs,
      jitoTipSol: 0.002,
      slippagePct: 0.5,
    });
    const bots = venueById(comparison, "bots");
    const cheapest = comparison.cheapest;
    expect(bots.savingsVsCheapestAnnualUsd).toBeCloseTo(
      bots.annualBurnUsd - cheapest.annualBurnUsd,
      8,
    );
    expect(cheapest.savingsVsCheapestAnnualUsd).toBe(0);
  });
});

describe("venue ranking", () => {
  it("ranks Jupiter cheapest when every venue shares the same slippage and priority fee", () => {
    const comparison = compareVenues({
      ...baseInputs,
      slippagePct: 0.4,
      priorityFeeSol: 0.0001,
      jitoTipSol: 0.002,
    });
    expect(comparison.venues.map((venue) => venue.rank)).toEqual([1, 2, 3, 4, 5]);
    expect(comparison.cheapest.id).toBe("jupiter");
    expect(venueById(comparison, "phantom").platformFeePct).toBe(0.85);
    expect(venueById(comparison, "metamask").platformFeePct).toBe(0.875);
    expect(venueById(comparison, "bots").platformFeePct).toBe(1);
    expect(venueById(comparison, "bots").annualBurnUsd).toBeGreaterThan(
      venueById(comparison, "phantom").annualBurnUsd,
    );
    expect(comparison.mostExpensive.annualBurnUsd).toBeGreaterThanOrEqual(
      comparison.cheapest.annualBurnUsd,
    );
  });

  it("lets a cheaper custom venue outrank the built-in routes", () => {
    const comparison = compareVenues({
      ...baseInputs,
      custom: {
        platformFeePct: 0,
        priorityFeeSol: 0,
        jitoTipSol: 0,
        slippagePct: 0,
      },
    });
    expect(["jupiter", "custom"]).toContain(comparison.cheapest.id);
    expect(venueById(comparison, "custom").annualBurnUsd).toBeCloseTo(
      venueById(comparison, "jupiter").annualBurnUsd,
      8,
    );
  });

  it("ranks Jupiter ahead of Custom when trades per period is zero", () => {
    const comparison = compareVenues({
      ...baseInputs,
      tradesPerPeriod: 0,
      custom: {
        platformFeePct: 0.5,
        priorityFeeSol: 0,
        jitoTipSol: 0,
        slippagePct: 0,
      },
    });
    expect(comparison.tradesPerYear).toBe(0);
    expect(comparison.venues.every((venue) => venue.annualBurnUsd === 0)).toBe(true);
    expect(comparison.cheapest.id).toBe("jupiter");
    expect(comparison.venues[0]?.name).toBe("Jupiter Direct");
    expect(venueById(comparison, "jupiter").oneWayUsd).toBeLessThan(
      venueById(comparison, "custom").oneWayUsd,
    );
  });

  it("does not recommend Custom unless Custom is the selected venue", () => {
    const comparison = compareVenues({
      ...baseInputs,
      custom: {
        platformFeePct: 0,
        priorityFeeSol: 0,
        jitoTipSol: 0,
        slippagePct: 0,
      },
      priorityFeeSol: 0.0001,
    });
    expect(venueById(comparison, "custom").oneWayUsd).toBeLessThan(
      venueById(comparison, "jupiter").oneWayUsd,
    );
    expect(recommendedSwitchVenue(comparison, "bots").id).toBe("jupiter");
    expect(recommendedSwitchVenue(comparison, "custom").id).toBe("custom");
  });
});

describe("built-in trader presets", () => {
  it("loads the small-bag memecoin scalper trap", () => {
    const preset = presetById("small-bag");
    expect(preset.tradeSizeUsd).toBe(25);
    expect(preset.tradesPerPeriod).toBe(5);
    expect(preset.frequencyMode).toBe("day");
    expect(preset.venueId).toBe("bots");
    expect(preset.jitoTipSol).toBe(0.002);

    const comparison = compareVenues(inputsFromPreset(preset, 100));
    const bots = venueById(comparison, "bots");
    const jupiter = venueById(comparison, "jupiter");
    expect(bots.roundTripUsd).toBeGreaterThan(jupiter.roundTripUsd);
    expect(bots.monthlyBurnUsd).toBeGreaterThan(0);
    expect(bots.breakEvenGainRate).toBeGreaterThan(0);
    expect(comparison.cheapest.id).toBe("jupiter");
    assertFiniteTree(comparison);
  });

  it("loads the casual weekly swapper on Phantom", () => {
    const preset = presetById("casual");
    expect(preset.tradeSizeUsd).toBe(250);
    expect(preset.tradesPerPeriod).toBe(4);
    expect(preset.frequencyMode).toBe("week");
    expect(preset.venueId).toBe("phantom");

    const comparison = compareVenues(inputsFromPreset(preset, 100));
    const phantom = venueById(comparison, "phantom");
    const jupiter = venueById(comparison, "jupiter");
    expect(phantom.platformFeePct).toBe(0.85);
    expect(phantom.annualBurnUsd).toBeGreaterThan(jupiter.annualBurnUsd);
    expect(phantom.savingsVsCheapestAnnualUsd).toBeGreaterThan(0);
  });

  it("loads the active degen trencher with a 0.005 SOL Jito tip", () => {
    const preset = presetById("degen");
    expect(preset.tradeSizeUsd).toBe(300);
    expect(preset.tradesPerPeriod).toBe(8);
    expect(preset.frequencyMode).toBe("day");
    expect(preset.jitoTipSol).toBe(0.005);
    expect(preset.venueId).toBe("bots");

    const comparison = compareVenues(inputsFromPreset(preset, 100));
    const bots = venueById(comparison, "bots");
    expect(bots.jitoTipSol).toBe(0.005);
    expect(bots.annualBurnUsd).toBeGreaterThan(1000);
    expect(PRESETS).toHaveLength(3);
  });
});

describe("headline and SOL price parsing", () => {
  it("writes a plain-English monthly burn headline", () => {
    const comparison = compareVenues({
      ...baseInputs,
      tradeSizeUsd: 150,
      tradesPerPeriod: 3,
      jitoTipSol: 0.002,
    });
    const headline = buildHeadline({
      tradeSizeUsd: 150,
      frequencyMode: "day",
      tradesPerPeriod: 3,
      current: venueById(comparison, "bots"),
      cheapest: comparison.cheapest,
    });
    expect(headline).toContain("Trading $150.00 per swap 3 times a day");
    expect(headline).toContain("/month");
    expect(headline.toLowerCase()).toContain("jupiter");
  });

  it("uses singular wording for one trade", () => {
    const comparison = compareVenues({
      ...baseInputs,
      tradesPerPeriod: 1,
    });
    const daily = buildHeadline({
      tradeSizeUsd: 100,
      frequencyMode: "day",
      tradesPerPeriod: 1,
      current: venueById(comparison, "bots"),
      cheapest: comparison.cheapest,
    });
    const weekly = buildHeadline({
      tradeSizeUsd: 100,
      frequencyMode: "week",
      tradesPerPeriod: 1,
      current: venueById(comparison, "phantom"),
      cheapest: comparison.cheapest,
    });
    expect(daily).toContain("1 time a day");
    expect(daily).not.toContain("1 times");
    expect(weekly).toContain("1 time a week");
  });

  it("picks the most liquid SOL/USDC DexScreener pair", () => {
    const price = pickSolPriceUsd({
      pairs: [
        {
          priceUsd: "10",
          liquidity: { usd: 100 },
          baseToken: { symbol: "SOL" },
          quoteToken: { symbol: "USDC" },
        },
        {
          priceUsd: "59.5",
          liquidity: { usd: 9_000_000 },
          baseToken: { symbol: "SOL" },
          quoteToken: { symbol: "USDC" },
        },
        {
          priceUsd: "1",
          liquidity: { usd: 99_000_000 },
          baseToken: { symbol: "BONK" },
          quoteToken: { symbol: "SOL" },
        },
      ],
    });
    expect(price).toBe(59.5);
  });

  it("prefers a Solana chain pair over a more liquid non-Solana pair", () => {
    const price = pickSolPriceUsd({
      pairs: [
        {
          chainId: "ethereum",
          priceUsd: "12",
          liquidity: { usd: 50_000_000 },
          baseToken: { symbol: "SOL" },
          quoteToken: { symbol: "USDC" },
        },
        {
          chainId: "solana",
          priceUsd: "59.2",
          liquidity: { usd: 8_000_000 },
          baseToken: { symbol: "SOL" },
          quoteToken: { symbol: "USDC" },
        },
      ],
    });
    expect(price).toBe(59.2);
  });
});
