export type RiskMode = 'percent' | 'maxLoss'
export type StopMode = 'percent' | 'rugZero'
export type LadderPresetId = 'initialOut' | 'scalper' | 'degen' | 'custom'
export type TargetMode = 'multiplier' | 'mcap'
export type WarningLevel = 'ok' | 'amber' | 'red'

export interface LadderRungInput {
  id: string
  label: string
  targetMode: TargetMode
  multiplier: number
  targetMcap: number
  sellPct: number
}

export interface FeeInputs {
  botFeePct: number
  slippagePct: number
  priorityFeeSol: number
  solPriceUsd: number
}

export interface TradeInputs {
  bankrollUsd: number
  riskMode: RiskMode
  riskPct: number
  maxLossUsd: number
  stopMode: StopMode
  stopLossPct: number
  entryPriceUsd: number | null
  entryMcapUsd: number | null
  tokenSymbol: string
  tokenName: string
  mint: string
  fees: FeeInputs
  rungs: LadderRungInput[]
  ladderPreset: LadderPresetId
}

export interface FeeDrag {
  priorityFeeUsd: number
  buyRetention: number
  sellRetention: number
  cashOutlayUsd: number
  tokensMidValueUsd: number
  immediateSellNetUsd: number
  roundTripDragUsd: number
  roundTripDragPctOfPosition: number
  roundTripDragPctOfCash: number
}

export interface PositionPlan {
  riskBudgetUsd: number
  stopFraction: number
  positionUsd: number
  cashOutlayUsd: number
  positionPctOfBankroll: number
  maxLossUsd: number
  maxLossPctOfBankroll: number
  tokensBought: number | null
  warningLevel: WarningLevel
  warningTitle: string
  warningDetail: string
  notes: string[]
}

export interface LadderRungResult {
  id: string
  label: string
  multiplier: number
  targetPriceUsd: number | null
  targetMcapUsd: number | null
  sellPct: number
  tokensSold: number | null
  grossProceedsUsd: number
  feesAndSlippageUsd: number
  netProceedsUsd: number
  costBasisUsd: number
  netProfitUsd: number
  cumulativeNetUsd: number
  cumulativeGrossUsd: number
  remainingPct: number
  remainingTokens: number | null
  moonbagMidValueUsd: number
  moonbagNetIfSoldUsd: number
  isHouseMoney: boolean
  isClassicInitialOut: boolean
}

export interface LadderPlan {
  valid: boolean
  allocatedPct: number
  moonbagPct: number
  errors: string[]
  rungs: LadderRungResult[]
  houseMoneyRungId: string | null
  houseMoneyMultiplier: number | null
  classicInitialOutRungId: string | null
  totalNetIfLadderCompletesUsd: number
}

export interface DrawdownRow {
  dropPct: number
  remainingPct: number
  gainToRecoverPct: number
}

export interface RugSurvival {
  lossPerFullRugUsd: number
  rugsBeforeDrop25: number
  rugsBeforeDrop50: number
  rugsBeforeDrop75: number
  bankrollAfterOneRugUsd: number
  bankrollAfterOneRugPct: number
}

export interface TradePlan {
  inputs: TradeInputs
  fees: FeeDrag
  position: PositionPlan
  ladder: LadderPlan
  drawdowns: DrawdownRow[]
  survival: RugSurvival
  headline: string
  subhead: string
}
