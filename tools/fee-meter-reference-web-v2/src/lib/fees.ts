export const BASE_NETWORK_FEE_SOL = 0.000005;
export const DAYS_PER_YEAR = 365;
export const WEEKS_PER_YEAR = 52;
export const MONTHS_PER_YEAR = 12;

export type FrequencyMode = "day" | "week";
export type VenueId = "jupiter" | "phantom" | "metamask" | "bots" | "custom";

export interface CustomVenueInput {
  platformFeePct: number;
  priorityFeeSol: number;
  jitoTipSol: number;
  slippagePct: number;
}

export interface TradeInputs {
  tradeSizeUsd: number;
  frequencyMode: FrequencyMode;
  tradesPerPeriod: number;
  solPriceUsd: number;
  priorityFeeSol: number;
  jitoTipSol: number;
  slippagePct: number;
  custom: CustomVenueInput;
}

export interface VenueDefinition {
  id: VenueId;
  name: string;
  shortName: string;
  platformFeePct: number;
  usesBotJitoTip: boolean;
  usesCustomFees: boolean;
}

export interface VenueCost {
  id: VenueId;
  name: string;
  shortName: string;
  platformFeePct: number;
  priorityFeeSol: number;
  jitoTipSol: number;
  slippagePct: number;
  oneWayUsd: number;
  roundTripUsd: number;
  roundTripRate: number;
  breakEvenGainRate: number;
  monthlyBurnUsd: number;
  annualBurnUsd: number;
  savingsVsCheapestAnnualUsd: number;
  rank: number;
}

export interface ComparisonResult {
  tradesPerYear: number;
  venues: VenueCost[];
  cheapest: VenueCost;
  mostExpensive: VenueCost;
}

export const VENUES: readonly VenueDefinition[] = [
  {
    id: "jupiter",
    name: "Jupiter Direct",
    shortName: "Jupiter",
    platformFeePct: 0,
    usesBotJitoTip: false,
    usesCustomFees: false,
  },
  {
    id: "phantom",
    name: "Phantom In-Wallet Swap",
    shortName: "Phantom",
    platformFeePct: 0.85,
    usesBotJitoTip: false,
    usesCustomFees: false,
  },
  {
    id: "metamask",
    name: "MetaMask / Wallet Swap",
    shortName: "MetaMask",
    platformFeePct: 0.875,
    usesBotJitoTip: false,
    usesCustomFees: false,
  },
  {
    id: "bots",
    name: "Solana Trading Bots (Axiom / Photon / BullX / Trojan)",
    shortName: "Trading bots",
    platformFeePct: 1,
    usesBotJitoTip: true,
    usesCustomFees: false,
  },
  {
    id: "custom",
    name: "Custom Venue",
    shortName: "Custom",
    platformFeePct: 0,
    usesBotJitoTip: false,
    usesCustomFees: true,
  },
];

export function finiteNonNegative(value: number): number {
  if (!Number.isFinite(value) || value < 0) {
    return 0;
  }
  return value;
}

export function tradesPerYear(
  frequencyMode: FrequencyMode,
  tradesPerPeriod: number,
): number {
  const count = finiteNonNegative(tradesPerPeriod);
  return frequencyMode === "week" ? count * WEEKS_PER_YEAR : count * DAYS_PER_YEAR;
}

export function oneWayFeeUsd(args: {
  tradeSizeUsd: number;
  platformFeePct: number;
  priorityFeeSol: number;
  jitoTipSol: number;
  slippagePct: number;
  solPriceUsd: number;
}): number {
  const tradeSizeUsd = finiteNonNegative(args.tradeSizeUsd);
  const platformFeePct = finiteNonNegative(args.platformFeePct);
  const priorityFeeSol = finiteNonNegative(args.priorityFeeSol);
  const jitoTipSol = finiteNonNegative(args.jitoTipSol);
  const slippagePct = finiteNonNegative(args.slippagePct);
  const solPriceUsd = finiteNonNegative(args.solPriceUsd);

  const platformUsd = tradeSizeUsd * (platformFeePct / 100);
  const slippageUsd = tradeSizeUsd * (slippagePct / 100);
  const networkUsd =
    (BASE_NETWORK_FEE_SOL + priorityFeeSol + jitoTipSol) * solPriceUsd;

  return platformUsd + slippageUsd + networkUsd;
}

export function roundTripFeeUsd(oneWayUsd: number): number {
  return finiteNonNegative(oneWayUsd) * 2;
}

export function roundTripFeeRate(
  roundTripUsd: number,
  tradeSizeUsd: number,
): number {
  const size = finiteNonNegative(tradeSizeUsd);
  const cost = finiteNonNegative(roundTripUsd);
  if (size === 0) {
    return 0;
  }
  const rate = cost / size;
  return Number.isFinite(rate) ? rate : 0;
}

export function breakEvenGainRate(roundTripRate: number): number {
  const rate = finiteNonNegative(roundTripRate);
  if (rate === 0) {
    return 0;
  }
  if (rate >= 1) {
    return 0;
  }
  const gain = rate / (1 - rate);
  return Number.isFinite(gain) ? gain : 0;
}

export function annualBurnUsd(oneWayUsd: number, yearlyTrades: number): number {
  const burn = finiteNonNegative(oneWayUsd) * finiteNonNegative(yearlyTrades);
  return Number.isFinite(burn) ? burn : 0;
}

export function monthlyBurnUsd(annualUsd: number): number {
  const monthly = finiteNonNegative(annualUsd) / MONTHS_PER_YEAR;
  return Number.isFinite(monthly) ? monthly : 0;
}

export function savingsVsCheapestAnnualUsd(
  venueAnnualUsd: number,
  cheapestAnnualUsd: number,
): number {
  const savings =
    finiteNonNegative(venueAnnualUsd) - finiteNonNegative(cheapestAnnualUsd);
  if (!Number.isFinite(savings) || savings < 0) {
    return 0;
  }
  return savings;
}

function feesForVenue(
  venue: VenueDefinition,
  inputs: TradeInputs,
): {
  platformFeePct: number;
  priorityFeeSol: number;
  jitoTipSol: number;
  slippagePct: number;
} {
  if (venue.usesCustomFees) {
    return {
      platformFeePct: finiteNonNegative(inputs.custom.platformFeePct),
      priorityFeeSol: finiteNonNegative(inputs.custom.priorityFeeSol),
      jitoTipSol: finiteNonNegative(inputs.custom.jitoTipSol),
      slippagePct: finiteNonNegative(inputs.custom.slippagePct),
    };
  }

  return {
    platformFeePct: venue.platformFeePct,
    priorityFeeSol: finiteNonNegative(inputs.priorityFeeSol),
    jitoTipSol: venue.usesBotJitoTip ? finiteNonNegative(inputs.jitoTipSol) : 0,
    slippagePct: finiteNonNegative(inputs.slippagePct),
  };
}

export function compareVenues(inputs: TradeInputs): ComparisonResult {
  const yearlyTrades = tradesPerYear(inputs.frequencyMode, inputs.tradesPerPeriod);
  const tradeSizeUsd = finiteNonNegative(inputs.tradeSizeUsd);
  const solPriceUsd = finiteNonNegative(inputs.solPriceUsd);

  const unsorted: VenueCost[] = VENUES.map((venue) => {
    const fees = feesForVenue(venue, inputs);
    const oneWayUsd = oneWayFeeUsd({
      tradeSizeUsd,
      solPriceUsd,
      ...fees,
    });
    const roundTripUsd = roundTripFeeUsd(oneWayUsd);
    const roundTripRate = roundTripFeeRate(roundTripUsd, tradeSizeUsd);
    const annual = annualBurnUsd(oneWayUsd, yearlyTrades);

    return {
      id: venue.id,
      name: venue.name,
      shortName: venue.shortName,
      ...fees,
      oneWayUsd,
      roundTripUsd,
      roundTripRate,
      breakEvenGainRate: breakEvenGainRate(roundTripRate),
      monthlyBurnUsd: monthlyBurnUsd(annual),
      annualBurnUsd: annual,
      savingsVsCheapestAnnualUsd: 0,
      rank: 0,
    };
  });

  const ranked = [...unsorted].sort((a, b) => {
    if (a.annualBurnUsd !== b.annualBurnUsd) {
      return a.annualBurnUsd - b.annualBurnUsd;
    }
    if (a.oneWayUsd !== b.oneWayUsd) {
      return a.oneWayUsd - b.oneWayUsd;
    }
    return a.name.localeCompare(b.name);
  });

  const cheapestAnnual = ranked[0]?.annualBurnUsd ?? 0;
  const venues = ranked.map((venue, index) => ({
    ...venue,
    rank: index + 1,
    savingsVsCheapestAnnualUsd: savingsVsCheapestAnnualUsd(
      venue.annualBurnUsd,
      cheapestAnnual,
    ),
  }));

  const cheapest = venues[0];
  const mostExpensive = venues[venues.length - 1];
  if (!cheapest || !mostExpensive) {
    throw new Error("Venue comparison produced no results");
  }

  return {
    tradesPerYear: yearlyTrades,
    venues,
    cheapest,
    mostExpensive,
  };
}

export function venueById(
  comparison: ComparisonResult,
  id: VenueId,
): VenueCost {
  const match = comparison.venues.find((venue) => venue.id === id);
  if (!match) {
    throw new Error(`Unknown venue: ${id}`);
  }
  return match;
}

export function recommendedSwitchVenue(
  comparison: ComparisonResult,
  currentId: VenueId,
): VenueCost {
  const pool =
    currentId === "custom"
      ? comparison.venues
      : comparison.venues.filter((venue) => venue.id !== "custom");
  const ranked = [...pool].sort((a, b) => {
    if (a.annualBurnUsd !== b.annualBurnUsd) {
      return a.annualBurnUsd - b.annualBurnUsd;
    }
    if (a.oneWayUsd !== b.oneWayUsd) {
      return a.oneWayUsd - b.oneWayUsd;
    }
    return a.name.localeCompare(b.name);
  });
  const target = ranked[0];
  if (!target) {
    throw new Error("No recommended switch venue");
  }
  return target;
}
