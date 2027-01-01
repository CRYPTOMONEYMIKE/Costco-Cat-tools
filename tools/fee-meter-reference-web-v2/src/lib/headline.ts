import type { FrequencyMode, VenueCost } from "./fees";
import { formatUsd } from "./format";

export function buildHeadline(args: {
  tradeSizeUsd: number;
  frequencyMode: FrequencyMode;
  tradesPerPeriod: number;
  current: VenueCost;
  cheapest: VenueCost;
}): string {
  const size = Number.isFinite(args.tradeSizeUsd) ? args.tradeSizeUsd : 0;
  const count = Number.isFinite(args.tradesPerPeriod) ? args.tradesPerPeriod : 0;
  const cadence = cadencePhrase(count, args.frequencyMode);
  const venueBit = describeVenue(args.current);
  const monthly = formatUsd(args.current.monthlyBurnUsd);
  const lead = `Trading ${formatUsd(size)} per swap ${cadence} on ${venueBit} quietly costs you ${monthly}/month`;

  if (args.current.id === args.cheapest.id || args.current.savingsVsCheapestAnnualUsd <= 0) {
    return `${lead}. That is already the cheapest route in this comparison.`;
  }

  const monthlySave = args.current.monthlyBurnUsd - args.cheapest.monthlyBurnUsd;
  const switchName =
    args.cheapest.id === "jupiter" ? "Jupiter direct" : args.cheapest.shortName;
  return `${lead} — you'd save ${formatUsd(Math.max(0, monthlySave))}/month switching to ${switchName}.`;
}

function describeVenue(venue: VenueCost): string {
  if (venue.id === "bots") {
    const tip =
      venue.jitoTipSol > 0 ? ` + ${venue.jitoTipSol} SOL Jito tip` : "";
    return `a ${venue.platformFeePct}% bot${tip}`;
  }
  if (venue.id === "jupiter") {
    return "Jupiter direct (0% platform fee)";
  }
  if (venue.platformFeePct > 0) {
    return `${venue.shortName} (${venue.platformFeePct}% platform fee)`;
  }
  return venue.shortName;
}

function cadencePhrase(count: number, mode: FrequencyMode): string {
  const unit = mode === "week" ? "week" : "day";
  if (count === 1) {
    return `1 time a ${unit}`;
  }
  return `${trimCount(count)} times a ${unit}`;
}

function trimCount(count: number): string {
  return Number.isInteger(count) ? String(count) : count.toFixed(1);
}
