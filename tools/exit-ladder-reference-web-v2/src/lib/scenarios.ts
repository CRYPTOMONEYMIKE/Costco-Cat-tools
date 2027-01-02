import type { LadderPresetId, LadderRungInput, TradeInputs } from './types'

export const DEFAULT_SOL_PRICE_USD = 150

export function rung(
  id: string,
  label: string,
  multiplier: number,
  sellPct: number,
): LadderRungInput {
  return {
    id,
    label,
    targetMode: 'multiplier',
    multiplier,
    targetMcap: 0,
    sellPct,
  }
}

export const LADDER_PRESETS: Record<Exclude<LadderPresetId, 'custom'>, { name: string; blurb: string; rungs: LadderRungInput[] }> = {
  initialOut: {
    name: 'Initial-Out 2x + Moonbag',
    blurb: 'Sell 50% at 2x, 25% at 5x, 15% at 10x, and keep 10% as a moonbag.',
    rungs: [
      rung('io-2x', 'Initial out', 2, 50),
      rung('io-5x', 'Second scale', 5, 25),
      rung('io-10x', 'Third scale', 10, 15),
    ],
  },
  scalper: {
    name: 'Conservative Scalper',
    blurb: 'Take 40% at 1.3x, 35% at 1.8x, and the last 25% at 2.5x.',
    rungs: [
      rung('sc-13', 'First scalp', 1.3, 40),
      rung('sc-18', 'Second scalp', 1.8, 35),
      rung('sc-25', 'Final scalp', 2.5, 25),
    ],
  },
  degen: {
    name: 'Degen 10x Hunter',
    blurb: 'Sell 20% at 3x, 25% at 6x, 30% at 10x, 15% at 20x, and keep 10%.',
    rungs: [
      rung('dg-3', 'First runner', 3, 20),
      rung('dg-6', 'Second runner', 6, 25),
      rung('dg-10', '10x target', 10, 30),
      rung('dg-20', 'Stretch target', 20, 15),
    ],
  },
}

export function cloneRungs(rungs: LadderRungInput[]): LadderRungInput[] {
  return rungs.map((item) => ({ ...item }))
}

export function defaultInputs(): TradeInputs {
  return {
    bankrollUsd: 2000,
    riskMode: 'percent',
    riskPct: 3,
    maxLossUsd: 60,
    stopMode: 'rugZero',
    stopLossPct: 100,
    entryPriceUsd: 0.00015,
    entryMcapUsd: 150000,
    tokenSymbol: 'PLAN',
    tokenName: 'Planned token',
    mint: '',
    fees: {
      botFeePct: 1,
      slippagePct: 2,
      priorityFeeSol: 0.001,
      solPriceUsd: DEFAULT_SOL_PRICE_USD,
    },
    rungs: cloneRungs(LADDER_PRESETS.initialOut.rungs),
    ladderPreset: 'initialOut',
  }
}

export interface ScenarioPreset {
  id: 'micro' | 'swing' | 'fomo'
  name: string
  blurb: string
  inputs: TradeInputs
}

export const SCENARIOS: ScenarioPreset[] = [
  {
    id: 'micro',
    name: 'Micro-Cap Memecoin Launch',
    blurb: '$150k market cap, 100% rug-zero risk, 1% bot fee.',
    inputs: {
      ...defaultInputs(),
      bankrollUsd: 2000,
      riskMode: 'percent',
      riskPct: 3,
      maxLossUsd: 60,
      stopMode: 'rugZero',
      stopLossPct: 100,
      entryPriceUsd: 0.00015,
      entryMcapUsd: 150000,
      tokenSymbol: 'MICRO',
      tokenName: 'Micro-cap launch',
      mint: '',
      fees: {
        botFeePct: 1,
        slippagePct: 4,
        priorityFeeSol: 0.002,
        solPriceUsd: DEFAULT_SOL_PRICE_USD,
      },
      rungs: cloneRungs(LADDER_PRESETS.initialOut.rungs),
      ladderPreset: 'initialOut',
    },
  },
  {
    id: 'swing',
    name: 'Mid-Cap Swing Trade',
    blurb: '$25M market cap, 25% stop-loss, 3-rung ladder.',
    inputs: {
      ...defaultInputs(),
      bankrollUsd: 2000,
      riskMode: 'percent',
      riskPct: 2,
      maxLossUsd: 40,
      stopMode: 'percent',
      stopLossPct: 25,
      entryPriceUsd: 0.025,
      entryMcapUsd: 25_000_000,
      tokenSymbol: 'SWING',
      tokenName: 'Mid-cap swing',
      mint: '',
      fees: {
        botFeePct: 1,
        slippagePct: 0.5,
        priorityFeeSol: 0.0005,
        solPriceUsd: DEFAULT_SOL_PRICE_USD,
      },
      rungs: [
        rung('sw-15', 'First trim', 1.5, 40),
        rung('sw-25', 'Second trim', 2.5, 35),
        rung('sw-40', 'Final trim', 4, 25),
      ],
      ladderPreset: 'custom',
    },
  },
  {
    id: 'fomo',
    name: 'Over-Sized FOMO Warning',
    blurb: '$2,000 bankroll with a 40% position size.',
    inputs: {
      ...defaultInputs(),
      bankrollUsd: 2000,
      riskMode: 'maxLoss',
      riskPct: 40,
      maxLossUsd: 800,
      stopMode: 'rugZero',
      stopLossPct: 100,
      entryPriceUsd: 0.002,
      entryMcapUsd: 2_000_000,
      tokenSymbol: 'FOMO',
      tokenName: 'Over-sized example',
      mint: '',
      fees: {
        botFeePct: 1,
        slippagePct: 3,
        priorityFeeSol: 0,
        solPriceUsd: DEFAULT_SOL_PRICE_USD,
      },
      rungs: cloneRungs(LADDER_PRESETS.degen.rungs),
      ladderPreset: 'degen',
    },
  },
]

export function scenarioById(id: ScenarioPreset['id']): ScenarioPreset {
  const found = SCENARIOS.find((scenario) => scenario.id === id)
  if (!found) throw new Error(`Unknown scenario ${id}`)
  return found
}
