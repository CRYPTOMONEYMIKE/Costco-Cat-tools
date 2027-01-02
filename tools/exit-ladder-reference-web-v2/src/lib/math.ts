import type {
  DrawdownRow,
  FeeDrag,
  FeeInputs,
  LadderPlan,
  LadderRungInput,
  LadderRungResult,
  PositionPlan,
  RugSurvival,
  TradeInputs,
  TradePlan,
  WarningLevel,
} from './types'

export const DRAWDOWN_STEPS = [10, 20, 25, 30, 40, 50, 60, 70, 75, 80, 90, 95]

export function clamp(value: number, min: number, max: number): number {
  if (!Number.isFinite(value)) return min
  return Math.min(max, Math.max(min, value))
}

export function finiteOr(value: number, fallback = 0): number {
  return Number.isFinite(value) ? value : fallback
}

export function rateFromPct(pct: number): number {
  return clamp(finiteOr(pct) / 100, 0, 0.95)
}

export function priorityFeeUsd(fees: FeeInputs): number {
  return Math.max(0, finiteOr(fees.priorityFeeSol)) * Math.max(0, finiteOr(fees.solPriceUsd))
}

export function retention(fees: FeeInputs): number {
  return (1 - rateFromPct(fees.botFeePct)) * (1 - rateFromPct(fees.slippagePct))
}

export function riskBudgetUsd(inputs: Pick<TradeInputs, 'bankrollUsd' | 'riskMode' | 'riskPct' | 'maxLossUsd'>): number {
  const bankroll = Math.max(0, finiteOr(inputs.bankrollUsd))
  if (inputs.riskMode === 'maxLoss') {
    return clamp(finiteOr(inputs.maxLossUsd), 0, bankroll)
  }
  return bankroll * clamp(finiteOr(inputs.riskPct), 0, 100) / 100
}

export function stopFraction(inputs: Pick<TradeInputs, 'stopMode' | 'stopLossPct'>): number {
  if (inputs.stopMode === 'rugZero') return 1
  return clamp(finiteOr(inputs.stopLossPct) / 100, 0.01, 1)
}

export function computeFeeDrag(positionUsd: number, fees: FeeInputs): FeeDrag {
  const position = Math.max(0, finiteOr(positionUsd))
  const pri = priorityFeeUsd(fees)
  const keep = retention(fees)
  if (position <= 0) {
    return {
      priorityFeeUsd: pri,
      buyRetention: keep,
      sellRetention: keep,
      cashOutlayUsd: 0,
      tokensMidValueUsd: 0,
      immediateSellNetUsd: 0,
      roundTripDragUsd: 0,
      roundTripDragPctOfPosition: 0,
      roundTripDragPctOfCash: 0,
    }
  }
  const cashOutlayUsd = position + pri
  const tokensMidValueUsd = position * keep
  const immediateSellNetUsd = Math.max(0, tokensMidValueUsd * keep - pri)
  const roundTripDragUsd = cashOutlayUsd - immediateSellNetUsd
  const pctOfPosition = (roundTripDragUsd / position) * 100
  const pctOfCash = cashOutlayUsd > 0 ? (roundTripDragUsd / cashOutlayUsd) * 100 : 0
  return {
    priorityFeeUsd: pri,
    buyRetention: keep,
    sellRetention: keep,
    cashOutlayUsd,
    tokensMidValueUsd,
    immediateSellNetUsd,
    roundTripDragUsd,
    roundTripDragPctOfPosition: Number.isFinite(pctOfPosition) ? pctOfPosition : 0,
    roundTripDragPctOfCash: Number.isFinite(pctOfCash) ? pctOfCash : 0,
  }
}

export function sizePosition(inputs: TradeInputs): PositionPlan {
  const bankroll = Math.max(0, finiteOr(inputs.bankrollUsd))
  const budget = riskBudgetUsd(inputs)
  const stop = stopFraction(inputs)
  const pri = priorityFeeUsd(inputs.fees)
  const keep = retention(inputs.fees)
  const notes: string[] = []

  let positionUsd = 0
  if (inputs.stopMode === 'rugZero') {
    // A full rug means the sell never fills, so the whole cash outlay is lost.
    positionUsd = budget - pri
    notes.push('Rug-zero mode sizes the trade so a 100% wipe stays inside your max-loss budget, including the buy-side priority fee.')
  } else {
    const denom = 1 - keep * keep * (1 - stop)
    if (denom > 0) {
      positionUsd = (budget - 2 * pri) / denom
    }
    notes.push('Stop-loss sizing assumes the stop fills and both the buy and the stop-sell pay bot fees, slippage, and a priority fee.')
  }

  const maxAffordable = Math.max(0, bankroll - pri)
  if (positionUsd > maxAffordable) {
    positionUsd = maxAffordable
    notes.push('Position was capped so the buy plus priority fee fits inside the bankroll.')
  }
  positionUsd = Math.max(0, positionUsd)

  const cashOutlayUsd = positionUsd > 0 ? positionUsd + pri : 0
  let maxLossUsd = 0
  if (positionUsd > 0) {
    if (inputs.stopMode === 'rugZero') {
      maxLossUsd = cashOutlayUsd
    } else {
      const stopSellNet = positionUsd * keep * (1 - stop) * keep - pri
      maxLossUsd = cashOutlayUsd - stopSellNet
    }
  }

  const positionPctOfBankroll = bankroll > 0 ? (cashOutlayUsd / bankroll) * 100 : 0
  const maxLossPctOfBankroll = bankroll > 0 ? (maxLossUsd / bankroll) * 100 : 0
  const warning = sizingWarning(positionPctOfBankroll, maxLossPctOfBankroll, inputs.stopMode)

  const entryPrice = inputs.entryPriceUsd && inputs.entryPriceUsd > 0 ? inputs.entryPriceUsd : null
  const tokensBought = entryPrice ? (positionUsd * keep) / entryPrice : null

  if (positionUsd <= 0 && bankroll > 0) {
    const feeFloor = inputs.stopMode === 'rugZero' ? pri : 2 * pri
    if (budget <= 0) {
      notes.push('The risk budget is $0, so the planned position is $0.')
    } else if (budget <= feeFloor) {
      notes.push('Priority fees already use up the risk budget, so the planned position is $0.')
    } else {
      notes.push('The planned position is $0 after fees and the bankroll cap.')
    }
  }

  return {
    riskBudgetUsd: budget,
    stopFraction: stop,
    positionUsd,
    cashOutlayUsd,
    positionPctOfBankroll,
    maxLossUsd,
    maxLossPctOfBankroll,
    tokensBought,
    warningLevel: warning.level,
    warningTitle: warning.title,
    warningDetail: warning.detail,
    notes,
  }
}

export function sizingWarning(
  positionPctOfBankroll: number,
  maxLossPctOfBankroll: number,
  stopMode: TradeInputs['stopMode'],
): { level: WarningLevel; title: string; detail: string } {
  if (positionPctOfBankroll >= 25 || maxLossPctOfBankroll >= 15) {
    return {
      level: 'red',
      title: 'Over-sized position',
      detail: `This plan puts ${positionPctOfBankroll.toFixed(1)}% of the bankroll into one trade. One bad exit can punch a hole that takes many wins to repair. Cut the size before you buy.`,
    }
  }
  if (positionPctOfBankroll >= 10 || maxLossPctOfBankroll >= 5) {
    return {
      level: 'amber',
      title: 'Large slice of the bankroll',
      detail: `This trade uses ${positionPctOfBankroll.toFixed(1)}% of the bankroll. That can be fine for a planned swing, and it is aggressive for a fresh launch.`,
    }
  }
  if (stopMode === 'rugZero') {
    return {
      level: 'ok',
      title: 'Sized for a stop that may never fill',
      detail: 'Rug-zero mode treats the whole cash outlay as the max loss, because a thin memecoin can gap through any stop.',
    }
  }
  return {
    level: 'ok',
    title: 'Position size is inside a cautious band',
    detail: 'The planned cash outlay stays under 10% of the bankroll, and the max loss stays under 5%.',
  }
}

export function validateLadder(rungs: LadderRungInput[]): { valid: boolean; allocatedPct: number; moonbagPct: number; errors: string[] } {
  const errors: string[] = []
  let allocatedPct = 0
  if (rungs.length === 0) {
    errors.push('Add at least one take-profit rung, or keep the whole bag as a moonbag on purpose.')
  }
  for (const rung of rungs) {
    if (!Number.isFinite(rung.sellPct) || rung.sellPct < 0) {
      errors.push(`${rung.label || 'A rung'} needs a sell percent of 0 or more.`)
    }
    if (!Number.isFinite(rung.multiplier) || rung.multiplier <= 0) {
      errors.push(`${rung.label || 'A rung'} needs a target multiplier above 0.`)
    }
    if (rung.targetMode === 'mcap' && (!Number.isFinite(rung.targetMcap) || rung.targetMcap <= 0)) {
      errors.push(`${rung.label || 'A rung'} needs a target market cap above 0.`)
    }
    if (Number.isFinite(rung.targetMcap) && rung.targetMcap < 0) {
      errors.push(`${rung.label || 'A rung'} needs a target market cap of 0 or more.`)
    }
    allocatedPct += Math.max(0, finiteOr(rung.sellPct))
  }
  if (allocatedPct > 100 + 1e-9) {
    errors.push(`Take-profit sells add up to ${allocatedPct.toFixed(2)}%. They must not exceed 100% of the bag.`)
  }
  return {
    valid: errors.length === 0,
    allocatedPct,
    moonbagPct: Math.max(0, 100 - allocatedPct),
    errors,
  }
}

export function resolveMultiplier(rung: LadderRungInput, entryMcapUsd: number | null): number {
  if (rung.targetMode === 'mcap' && entryMcapUsd && entryMcapUsd > 0 && rung.targetMcap > 0) {
    return rung.targetMcap / entryMcapUsd
  }
  return rung.multiplier
}

export function buildLadder(inputs: TradeInputs, position: PositionPlan): LadderPlan {
  const check = validateLadder(inputs.rungs)
  if (!check.valid || position.positionUsd <= 0) {
    return {
      valid: check.valid && position.positionUsd > 0,
      allocatedPct: check.allocatedPct,
      moonbagPct: check.moonbagPct,
      errors: position.positionUsd <= 0 ? [...check.errors, 'Set a bankroll and risk budget so there is a position to ladder.'] : check.errors,
      rungs: [],
      houseMoneyRungId: null,
      houseMoneyMultiplier: null,
      classicInitialOutRungId: null,
      totalNetIfLadderCompletesUsd: 0,
    }
  }

  const keep = retention(inputs.fees)
  const pri = priorityFeeUsd(inputs.fees)
  const entryPrice = inputs.entryPriceUsd && inputs.entryPriceUsd > 0 ? inputs.entryPriceUsd : null
  const entryMcap = inputs.entryMcapUsd && inputs.entryMcapUsd > 0 ? inputs.entryMcapUsd : null
  const tokensBought = position.tokensBought
  const cashOutlay = position.cashOutlayUsd

  let remainingPct = 100
  let cumulativeNetUsd = 0
  let cumulativeGrossUsd = 0
  let houseMoneyRungId: string | null = null
  let houseMoneyMultiplier: number | null = null
  let classicInitialOutRungId: string | null = null

  const rungs: LadderRungResult[] = inputs.rungs.map((rung, index) => {
    const multiplier = resolveMultiplier(rung, entryMcap)
    const sellPct = Math.max(0, rung.sellPct)
    const soldFrac = sellPct / 100
    remainingPct = Math.max(0, remainingPct - sellPct)

    const grossProceedsUsd = position.positionUsd * keep * soldFrac * multiplier
    const sellCostsUsd = grossProceedsUsd * (1 - keep) + pri
    const netProceedsUsd = Math.max(0, grossProceedsUsd * keep - pri)
    const feesAndSlippageUsd = grossProceedsUsd - netProceedsUsd
    const costBasisUsd = cashOutlay * soldFrac
    const netProfitUsd = netProceedsUsd - costBasisUsd

    cumulativeNetUsd += netProceedsUsd
    cumulativeGrossUsd += position.positionUsd * soldFrac * multiplier

    const isHouseMoney = houseMoneyRungId === null && cumulativeNetUsd + 1e-9 >= cashOutlay
    if (isHouseMoney) {
      houseMoneyRungId = rung.id
      houseMoneyMultiplier = multiplier
    }
    const isClassicInitialOut = classicInitialOutRungId === null && cumulativeGrossUsd + 1e-9 >= position.positionUsd
    if (isClassicInitialOut) classicInitialOutRungId = rung.id

    const remainingFrac = remainingPct / 100
    const moonbagMidValueUsd = position.positionUsd * keep * remainingFrac * multiplier
    const moonbagNetIfSoldUsd = remainingFrac > 0 ? Math.max(0, moonbagMidValueUsd * keep - pri) : 0

    return {
      id: rung.id,
      label: rung.label || `Rung ${index + 1}`,
      multiplier,
      targetPriceUsd: entryPrice ? entryPrice * multiplier : null,
      targetMcapUsd: entryMcap ? entryMcap * multiplier : rung.targetMode === 'mcap' ? rung.targetMcap : null,
      sellPct,
      tokensSold: tokensBought === null ? null : tokensBought * soldFrac,
      grossProceedsUsd,
      feesAndSlippageUsd: Math.max(feesAndSlippageUsd, sellCostsUsd > 0 ? feesAndSlippageUsd : 0),
      netProceedsUsd,
      costBasisUsd,
      netProfitUsd,
      cumulativeNetUsd,
      cumulativeGrossUsd,
      remainingPct,
      remainingTokens: tokensBought === null ? null : tokensBought * remainingFrac,
      moonbagMidValueUsd,
      moonbagNetIfSoldUsd,
      isHouseMoney,
      isClassicInitialOut,
    }
  })

  return {
    valid: true,
    allocatedPct: check.allocatedPct,
    moonbagPct: check.moonbagPct,
    errors: [],
    rungs,
    houseMoneyRungId,
    houseMoneyMultiplier,
    classicInitialOutRungId,
    totalNetIfLadderCompletesUsd: cumulativeNetUsd,
  }
}

export function sellPctToRecoverCash(inputs: TradeInputs, position: PositionPlan, multiplier: number): number | null {
  if (position.positionUsd <= 0 || multiplier <= 0) return null
  const keep = retention(inputs.fees)
  const pri = priorityFeeUsd(inputs.fees)
  const netPerFullBag = position.positionUsd * keep * multiplier * keep
  if (netPerFullBag <= 0) return null
  const needed = ((position.cashOutlayUsd + pri) / netPerFullBag) * 100
  if (!Number.isFinite(needed) || needed <= 0) return null
  return needed
}

export function recoveryGainPct(dropPct: number): number {
  const drop = finiteOr(dropPct) / 100
  if (drop <= 0) return 0
  if (drop >= 1) return Number.POSITIVE_INFINITY
  return (drop / (1 - drop)) * 100
}

export function drawdownTable(steps: number[] = DRAWDOWN_STEPS): DrawdownRow[] {
  return steps.map((dropPct) => ({
    dropPct,
    remainingPct: Math.max(0, 100 - dropPct),
    gainToRecoverPct: recoveryGainPct(dropPct),
  }))
}

export function rugsUntilDrawdown(bankrollUsd: number, lossPerRugUsd: number, dropPct: number): number {
  const bankroll = Math.max(0, finiteOr(bankrollUsd))
  const loss = Math.max(0, finiteOr(lossPerRugUsd))
  if (bankroll <= 0) return 0
  if (loss <= 0) return Number.POSITIVE_INFINITY
  const allowedLoss = bankroll * clamp(finiteOr(dropPct), 0, 100) / 100
  return Math.floor(allowedLoss / loss + 1e-9)
}

export function rugSurvival(bankrollUsd: number, lossPerFullRugUsd: number): RugSurvival {
  const bankroll = Math.max(0, finiteOr(bankrollUsd))
  const loss = Math.max(0, finiteOr(lossPerFullRugUsd))
  const after = Math.max(0, bankroll - loss)
  return {
    lossPerFullRugUsd: loss,
    rugsBeforeDrop25: rugsUntilDrawdown(bankroll, loss, 25),
    rugsBeforeDrop50: rugsUntilDrawdown(bankroll, loss, 50),
    rugsBeforeDrop75: rugsUntilDrawdown(bankroll, loss, 75),
    bankrollAfterOneRugUsd: after,
    bankrollAfterOneRugPct: bankroll > 0 ? (after / bankroll) * 100 : 0,
  }
}

export function buildHeadline(inputs: TradeInputs, position: PositionPlan, ladder: LadderPlan): { headline: string; subhead: string } {
  const bankroll = formatPlainUsd(inputs.bankrollUsd)
  const riskUsd = position.maxLossUsd
  const riskPct = inputs.bankrollUsd > 0 ? (riskUsd / inputs.bankrollUsd) * 100 : 0
  const riskLabel = `${trimNum(riskPct)}%`
  const lossLabel = formatPlainUsd(riskUsd)
  const symbol = inputs.tokenSymbol.trim() || 'this token'

  let action = 'Set a take-profit ladder so you know where cash comes back.'
  if (ladder.houseMoneyMultiplier) {
    const moon = ladder.moonbagPct > 0 ? ' so the rest is a stress-free moonbag' : ' so the rest of the plan is profit'
    action = `pull your initial out at ${trimNum(ladder.houseMoneyMultiplier)}x${moon}`
  } else if (ladder.valid && position.positionUsd > 0) {
    action = 'this ladder never fully returns your cash after fees — raise a rung or sell a bigger first slice'
  }

  const headline = `Risking ${riskLabel} of your ${bankroll} bankroll (${lossLabel} max loss) — ${action}`
  const stopText = inputs.stopMode === 'rugZero'
    ? 'Stops are treated as unable to fill, so the max loss is the whole cash outlay.'
    : `The stop is ${trimNum(inputs.stopLossPct)}% below entry, and the size is solved so a filled stop stays inside the max-loss budget after fees.`
  const subhead = `${symbol}: position ${formatPlainUsd(position.positionUsd)} (${trimNum(position.positionPctOfBankroll)}% of bankroll). ${stopText}`
  return { headline, subhead }
}

export function planTrade(inputs: TradeInputs): TradePlan {
  const position = sizePosition(inputs)
  const fees = computeFeeDrag(position.positionUsd, inputs.fees)
  const ladder = buildLadder(inputs, position)
  const survival = rugSurvival(inputs.bankrollUsd, position.cashOutlayUsd)
  const { headline, subhead } = buildHeadline(inputs, position, ladder)
  return {
    inputs,
    fees,
    position,
    ladder,
    drawdowns: drawdownTable(),
    survival,
    headline,
    subhead,
  }
}

export function formatPlainUsd(value: number): string {
  const abs = Math.abs(value)
  const digits = Number.isInteger(value) || abs >= 100 ? 0 : abs >= 1 ? 2 : 4
  const formatted = abs.toLocaleString('en-US', {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  })
  return `${value < 0 ? '-' : ''}$${formatted}`
}

export function trimNum(value: number): string {
  if (!Number.isFinite(value)) return '—'
  const rounded = Math.round(value * 100) / 100
  return Number.isInteger(rounded) ? String(rounded) : rounded.toFixed(2).replace(/0$/, '').replace(/\.$/, '')
}
