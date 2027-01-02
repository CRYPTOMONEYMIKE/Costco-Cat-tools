export type LossEstimateInput = {
  botProfitSol: number;
  solUsdPrice?: number | null;
};

export type LossEstimate = {
  label: "Estimated MEV loss";
  estimatedSol: number;
  estimatedUsd: number | null;
  note: string;
};

/**
 * Sandwich loss is estimated from the bot's closed-leg profit.
 * Reconstructing the exact counterfactual fill needs pool reserves, so this
 * stays an estimate and is never presented as an exact debit.
 */
export function estimateMevLoss(input: LossEstimateInput): LossEstimate {
  const estimatedSol = Number.isFinite(input.botProfitSol)
    ? Math.max(0, input.botProfitSol)
    : 0;
  const price = input.solUsdPrice;
  const estimatedUsd =
    typeof price === "number" && Number.isFinite(price) && price > 0
      ? estimatedSol * price
      : null;

  return {
    label: "Estimated MEV loss",
    estimatedSol,
    estimatedUsd,
    note: "Estimated from the bot's profit on the front-run and back-run. This is not an exact wallet debit.",
  };
}

export function formatSol(amount: number): string {
  if (!Number.isFinite(amount)) return "0";
  if (amount === 0) return "0";
  const digits = amount >= 1 ? 4 : amount >= 0.001 ? 6 : 9;
  return amount.toFixed(digits).replace(/\.?0+$/, "");
}

export function formatUsd(amount: number): string {
  if (!Number.isFinite(amount)) return "$0.00";
  const abs = Math.abs(amount);
  if (abs > 0 && abs < 0.01) {
    const trimmed = abs.toFixed(6).replace(/0+$/, "").replace(/\.$/, "");
    return `${amount < 0 ? "-" : ""}$${trimmed}`;
  }
  return amount.toLocaleString("en-US", {
    style: "currency",
    currency: "USD",
    maximumFractionDigits: 2,
  });
}

export type HeroLossHit = {
  estimatedLossSol: number;
  estimatedLossUsd: number | null;
};

export function formatHeroLoss(hits: HeroLossHit[]): {
  amount: string;
  detail: string;
} {
  const totalSol = hits.reduce((sum, hit) => sum + (hit.estimatedLossSol || 0), 0);
  const usdParts = hits
    .map((hit) => hit.estimatedLossUsd)
    .filter((value): value is number => typeof value === "number" && Number.isFinite(value));
  const totalUsd = usdParts.length > 0 ? usdParts.reduce((sum, value) => sum + value, 0) : null;

  let amount: string;
  if (totalSol === 0 && totalUsd != null) {
    amount = formatUsd(totalUsd);
  } else {
    amount = `${formatSol(totalSol)} SOL`;
    if (totalUsd != null) amount += ` · ${formatUsd(totalUsd)}`;
  }

  const detail =
    hits.length > 1
      ? `Total across ${hits.length} sandwiches. Estimated from each bot's profit. This is not an exact wallet debit.`
      : "Estimated from the bot's profit. This is not an exact wallet debit.";

  return { amount, detail };
}

