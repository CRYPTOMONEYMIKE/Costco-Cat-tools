import type { FrequencyMode, TradeInputs, VenueId } from "./fees";

export interface TraderPreset {
  id: "small-bag" | "casual" | "degen";
  label: string;
  blurb: string;
  venueId: VenueId;
  tradeSizeUsd: number;
  frequencyMode: FrequencyMode;
  tradesPerPeriod: number;
  priorityFeeSol: number;
  jitoTipSol: number;
  slippagePct: number;
}

export const DEFAULT_CUSTOM = {
  platformFeePct: 0.5,
  priorityFeeSol: 0.0001,
  jitoTipSol: 0,
  slippagePct: 1.5,
};

export const PRESETS: readonly TraderPreset[] = [
  {
    id: "small-bag",
    label: "Small-Bag Memecoin Scalper",
    blurb: "$25 trades, 5 a day, 1% bot + 0.002 SOL tip",
    venueId: "bots",
    tradeSizeUsd: 25,
    frequencyMode: "day",
    tradesPerPeriod: 5,
    priorityFeeSol: 0.0001,
    jitoTipSol: 0.002,
    slippagePct: 1.5,
  },
  {
    id: "casual",
    label: "Casual Weekly Swapper",
    blurb: "$250 trades, 4 a week, Phantom 0.85% vs Jupiter",
    venueId: "phantom",
    tradeSizeUsd: 250,
    frequencyMode: "week",
    tradesPerPeriod: 4,
    priorityFeeSol: 0.0001,
    jitoTipSol: 0,
    slippagePct: 0.3,
  },
  {
    id: "degen",
    label: "Active Degen Trencher",
    blurb: "$300 trades, 8 a day, 1% bot + 0.005 SOL Jito tip",
    venueId: "bots",
    tradeSizeUsd: 300,
    frequencyMode: "day",
    tradesPerPeriod: 8,
    priorityFeeSol: 0.00015,
    jitoTipSol: 0.005,
    slippagePct: 1,
  },
];

export function inputsFromPreset(
  preset: TraderPreset,
  solPriceUsd: number,
): TradeInputs {
  return {
    tradeSizeUsd: preset.tradeSizeUsd,
    frequencyMode: preset.frequencyMode,
    tradesPerPeriod: preset.tradesPerPeriod,
    solPriceUsd,
    priorityFeeSol: preset.priorityFeeSol,
    jitoTipSol: preset.jitoTipSol,
    slippagePct: preset.slippagePct,
    custom: {
      ...DEFAULT_CUSTOM,
      priorityFeeSol: preset.priorityFeeSol,
      slippagePct: preset.slippagePct,
    },
  };
}

export function presetById(id: TraderPreset["id"]): TraderPreset {
  const preset = PRESETS.find((item) => item.id === id);
  if (!preset) {
    throw new Error(`Unknown preset: ${id}`);
  }
  return preset;
}
