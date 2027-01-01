import { describe, expect, it } from 'vitest'
import {
  buildLadder,
  computeFeeDrag,
  drawdownTable,
  planTrade,
  recoveryGainPct,
  rugsUntilDrawdown,
  sellPctToRecoverCash,
  sizePosition,
  validateLadder,
} from './math'
import { defaultInputs, LADDER_PRESETS, rung, SCENARIOS, scenarioById } from './scenarios'
import type { TradeInputs } from './types'

function zeroFee(overrides: Partial<TradeInputs> = {}): TradeInputs {
  const base = defaultInputs()
  return {
    ...base,
    ...overrides,
    fees: {
      botFeePct: 0,
      slippagePct: 0,
      priorityFeeSol: 0,
      solPriceUsd: 150,
      ...overrides.fees,
    },
  }
}

describe('position sizing math', () => {
  it('sizes a 25% stop so a $60 risk budget buys a $240 position when fees are zero', () => {
    const inputs = zeroFee({
      bankrollUsd: 2000,
      riskMode: 'percent',
      riskPct: 3,
      stopMode: 'percent',
      stopLossPct: 25,
    })
    const position = sizePosition(inputs)
    expect(position.riskBudgetUsd).toBeCloseTo(60, 8)
    expect(position.positionUsd).toBeCloseTo(240, 8)
    expect(position.maxLossUsd).toBeCloseTo(60, 8)
    expect(position.positionPctOfBankroll).toBeCloseTo(12, 8)
  })

  it('uses a dollar max-loss budget instead of the percent risk', () => {
    const inputs = zeroFee({
      bankrollUsd: 2000,
      riskMode: 'maxLoss',
      maxLossUsd: 50,
      riskPct: 3,
      stopMode: 'percent',
      stopLossPct: 20,
    })
    const position = sizePosition(inputs)
    expect(position.riskBudgetUsd).toBeCloseTo(50, 8)
    expect(position.positionUsd).toBeCloseTo(250, 8)
    expect(position.maxLossUsd).toBeCloseTo(50, 8)
  })

  it('keeps a filled stop inside the risk budget after bot fees, slippage, and priority fees', () => {
    const inputs = defaultInputs()
    inputs.stopMode = 'percent'
    inputs.stopLossPct = 25
    inputs.riskMode = 'percent'
    inputs.riskPct = 3
    inputs.fees = { botFeePct: 1, slippagePct: 2, priorityFeeSol: 0.001, solPriceUsd: 150 }
    const position = sizePosition(inputs)
    expect(position.maxLossUsd).toBeCloseTo(60, 6)
    expect(position.positionUsd).toBeGreaterThan(0)
    expect(position.positionUsd).toBeLessThan(240)
  })

  it('caps the position so the buy plus priority fee cannot exceed the bankroll', () => {
    const inputs = zeroFee({
      bankrollUsd: 100,
      riskMode: 'maxLoss',
      maxLossUsd: 100,
      stopMode: 'percent',
      stopLossPct: 10,
    })
    const position = sizePosition(inputs)
    expect(position.positionUsd).toBeCloseTo(100, 8)
    expect(position.notes.some((note) => note.includes('capped'))).toBe(true)
  })
})

describe('rug-zero mode', () => {
  it('sets position size equal to the max-loss budget when fees are zero', () => {
    const inputs = zeroFee({
      bankrollUsd: 2000,
      riskMode: 'percent',
      riskPct: 3,
      stopMode: 'rugZero',
    })
    const position = sizePosition(inputs)
    expect(position.stopFraction).toBe(1)
    expect(position.positionUsd).toBeCloseTo(60, 8)
    expect(position.maxLossUsd).toBeCloseTo(60, 8)
  })

  it('subtracts the buy-side priority fee so a full rug still lands on the risk budget', () => {
    const inputs = defaultInputs()
    inputs.stopMode = 'rugZero'
    inputs.riskMode = 'maxLoss'
    inputs.maxLossUsd = 60
    inputs.fees = { botFeePct: 1, slippagePct: 4, priorityFeeSol: 0.002, solPriceUsd: 150 }
    const position = sizePosition(inputs)
    expect(position.cashOutlayUsd).toBeCloseTo(60, 8)
    expect(position.maxLossUsd).toBeCloseTo(60, 8)
    expect(position.positionUsd).toBeCloseTo(59.7, 8)
  })
})

describe('take-profit ladder allocation', () => {
  it('accepts a ladder that sells 90% and leaves a 10% moonbag', () => {
    const check = validateLadder(LADDER_PRESETS.initialOut.rungs)
    expect(check.valid).toBe(true)
    expect(check.allocatedPct).toBeCloseTo(90, 8)
    expect(check.moonbagPct).toBeCloseTo(10, 8)
  })

  it('rejects a ladder whose sells exceed 100% of the bag', () => {
    const check = validateLadder([
      rung('a', 'Too much', 2, 60),
      rung('b', 'Also too much', 3, 50),
    ])
    expect(check.valid).toBe(false)
    expect(check.allocatedPct).toBeCloseTo(110, 8)
    expect(check.errors.join(' ')).toMatch(/must not exceed 100%/)
  })

  it('rejects a non-positive target multiplier', () => {
    const check = validateLadder([rung('bad', 'Bad', 0, 10)])
    expect(check.valid).toBe(false)
  })

  it('marks house money on the first rung where net cash back covers the cash outlay', () => {
    const inputs = zeroFee({
      stopMode: 'rugZero',
      riskMode: 'maxLoss',
      maxLossUsd: 100,
      bankrollUsd: 2000,
      rungs: LADDER_PRESETS.initialOut.rungs,
    })
    const plan = planTrade(inputs)
    expect(plan.position.positionUsd).toBeCloseTo(100, 8)
    expect(plan.ladder.rungs[0]?.cumulativeGrossUsd).toBeCloseTo(100, 8)
    expect(plan.ladder.houseMoneyRungId).toBe('io-2x')
    expect(plan.ladder.rungs[0]?.isHouseMoney).toBe(true)
    expect(plan.ladder.moonbagPct).toBeCloseTo(10, 8)
    expect(plan.ladder.rungs[2]?.remainingPct).toBeCloseTo(10, 8)
  })

  it('computes the sell percent needed to recover cash at a chosen multiple after fees', () => {
    const inputs = zeroFee({
      stopMode: 'rugZero',
      riskMode: 'maxLoss',
      maxLossUsd: 100,
    })
    const position = sizePosition(inputs)
    expect(sellPctToRecoverCash(inputs, position, 2)).toBeCloseTo(50, 8)
  })

  it('does not build rung rows when allocation is invalid', () => {
    const inputs = zeroFee({
      rungs: [rung('a', 'A', 2, 80), rung('b', 'B', 3, 40)],
    })
    const ladder = buildLadder(inputs, sizePosition(inputs))
    expect(ladder.valid).toBe(false)
    expect(ladder.rungs).toHaveLength(0)
  })
})

describe('fee and slippage drag math', () => {
  it('measures round-trip drag from bot fee, slippage, and both priority fees', () => {
    const drag = computeFeeDrag(100, {
      botFeePct: 1,
      slippagePct: 2,
      priorityFeeSol: 0.001,
      solPriceUsd: 150,
    })
    const keep = 0.99 * 0.98
    expect(drag.priorityFeeUsd).toBeCloseTo(0.15, 8)
    expect(drag.cashOutlayUsd).toBeCloseTo(100.15, 8)
    expect(drag.tokensMidValueUsd).toBeCloseTo(100 * keep, 8)
    expect(drag.immediateSellNetUsd).toBeCloseTo(100 * keep * keep - 0.15, 8)
    expect(drag.roundTripDragUsd).toBeCloseTo(100.15 - (100 * keep * keep - 0.15), 8)
    expect(drag.roundTripDragPctOfPosition).toBeGreaterThan(5)
  })

  it('reports zero drag when every fee input is zero', () => {
    const drag = computeFeeDrag(250, {
      botFeePct: 0,
      slippagePct: 0,
      priorityFeeSol: 0,
      solPriceUsd: 150,
    })
    expect(drag.roundTripDragUsd).toBeCloseTo(0, 8)
    expect(drag.immediateSellNetUsd).toBeCloseTo(250, 8)
  })
})

describe('drawdown recovery math', () => {
  it('matches the classic recovery table', () => {
    expect(recoveryGainPct(50)).toBeCloseTo(100, 8)
    expect(recoveryGainPct(80)).toBeCloseTo(400, 8)
    expect(recoveryGainPct(90)).toBeCloseTo(900, 8)
    expect(recoveryGainPct(0)).toBe(0)
    expect(recoveryGainPct(100)).toBe(Number.POSITIVE_INFINITY)
  })

  it('builds a table with remaining capital and the gain needed to get back', () => {
    const rows = drawdownTable([50, 80, 90])
    expect(rows.map((row) => row.dropPct)).toEqual([50, 80, 90])
    expect(rows.map((row) => row.remainingPct)).toEqual([50, 20, 10])
    expect(rows[0]?.gainToRecoverPct).toBeCloseTo(100, 8)
    expect(rows[1]?.gainToRecoverPct).toBeCloseTo(400, 8)
    expect(rows[2]?.gainToRecoverPct).toBeCloseTo(900, 8)
  })
})

describe('consecutive-rug survival math', () => {
  it('counts how many fixed-size full rugs fit before a 25%, 50%, or 75% bankroll drop', () => {
    expect(rugsUntilDrawdown(2000, 60, 25)).toBe(8)
    expect(rugsUntilDrawdown(2000, 60, 50)).toBe(16)
    expect(rugsUntilDrawdown(2000, 60, 75)).toBe(25)
  })

  it('returns zero when one rug already drops the bankroll past the line', () => {
    expect(rugsUntilDrawdown(2000, 800, 25)).toBe(0)
  })

  it('uses the cash outlay of the current plan as the full-rug loss', () => {
    const plan = planTrade(scenarioById('micro').inputs)
    expect(plan.survival.lossPerFullRugUsd).toBeCloseTo(plan.position.cashOutlayUsd, 8)
    expect(plan.survival.rugsBeforeDrop25).toBe(
      rugsUntilDrawdown(2000, plan.position.cashOutlayUsd, 25),
    )
  })
})

describe('scenario presets', () => {
  it('loads the micro-cap launch with rug-zero risk, $150k mcap, and a 1% bot fee', () => {
    const scenario = scenarioById('micro')
    expect(scenario.inputs.entryMcapUsd).toBe(150000)
    expect(scenario.inputs.stopMode).toBe('rugZero')
    expect(scenario.inputs.fees.botFeePct).toBe(1)
    const plan = planTrade(scenario.inputs)
    expect(plan.position.maxLossUsd).toBeCloseTo(60, 6)
    expect(plan.ladder.valid).toBe(true)
    expect(plan.headline).toMatch(/bankroll/)
  })

  it('loads the mid-cap swing with a 25% stop and a 3-rung ladder', () => {
    const scenario = scenarioById('swing')
    expect(scenario.inputs.entryMcapUsd).toBe(25_000_000)
    expect(scenario.inputs.stopMode).toBe('percent')
    expect(scenario.inputs.stopLossPct).toBe(25)
    expect(scenario.inputs.rungs).toHaveLength(3)
    const plan = planTrade(scenario.inputs)
    expect(plan.ladder.valid).toBe(true)
    expect(plan.position.maxLossUsd).toBeCloseTo(40, 5)
    expect(plan.position.warningLevel).not.toBe('red')
  })

  it('loads the FOMO case at 40% of a $2,000 bankroll and raises a red over-size warning', () => {
    const scenario = scenarioById('fomo')
    expect(scenario.inputs.bankrollUsd).toBe(2000)
    const plan = planTrade(scenario.inputs)
    expect(plan.position.positionUsd).toBeCloseTo(800, 6)
    expect(plan.position.positionPctOfBankroll).toBeCloseTo(40, 6)
    expect(plan.position.warningLevel).toBe('red')
    expect(plan.position.warningTitle).toMatch(/Over-sized/)
    expect(plan.survival.rugsBeforeDrop25).toBe(0)
  })

  it('returns zero fee drag and zero percents when position size is 0', () => {
    const drag = computeFeeDrag(0, {
      botFeePct: 1,
      slippagePct: 2,
      priorityFeeSol: 0.001,
      solPriceUsd: 150,
    })
    expect(drag.cashOutlayUsd).toBe(0)
    expect(drag.roundTripDragUsd).toBe(0)
    expect(drag.roundTripDragPctOfPosition).toBe(0)
    expect(drag.roundTripDragPctOfCash).toBe(0)
    expect(Number.isFinite(drag.roundTripDragPctOfPosition)).toBe(true)
    expect(Number.isNaN(drag.roundTripDragUsd)).toBe(false)
  })

  it('explains a $0 stop-loss position when priority fees consume the risk budget', () => {
    const inputs = defaultInputs()
    inputs.stopMode = 'percent'
    inputs.stopLossPct = 25
    inputs.riskMode = 'maxLoss'
    inputs.maxLossUsd = 0.2
    inputs.bankrollUsd = 2000
    inputs.fees = { botFeePct: 1, slippagePct: 2, priorityFeeSol: 0.001, solPriceUsd: 150 }
    const position = sizePosition(inputs)
    expect(position.positionUsd).toBe(0)
    expect(position.notes.join(' ')).toMatch(/planned position is \$0/)
  })

  it('rejects a market-cap rung whose target market cap is not above 0', () => {
    const check = validateLadder([
      {
        id: 'mcap-bad',
        label: 'Bad mcap',
        targetMode: 'mcap',
        multiplier: 2,
        targetMcap: 0,
        sellPct: 10,
      },
    ])
    expect(check.valid).toBe(false)
    expect(check.errors.join(' ')).toMatch(/target market cap above 0/)
  })

  it('uses the same max-loss dollars and percent in the headline', () => {
    const inputs = zeroFee({
      bankrollUsd: 100,
      riskMode: 'maxLoss',
      maxLossUsd: 100,
      stopMode: 'percent',
      stopLossPct: 10,
    })
    const plan = planTrade(inputs)
    expect(plan.position.maxLossUsd).toBeCloseTo(10, 8)
    expect(plan.headline).toContain('Risking 10%')
    expect(plan.headline).toContain('$10 max loss')
    expect(plan.headline).not.toContain('Risking 100%')
  })

  it('uses neutral scenario names and tickers', () => {
    const names = SCENARIOS.map((scenario) => `${scenario.name} ${scenario.inputs.tokenSymbol} ${scenario.inputs.tokenName}`)
    expect(names).toEqual([
      'Micro-Cap Memecoin Launch MICRO Micro-cap launch',
      'Mid-Cap Swing Trade SWING Mid-cap swing',
      'Over-Sized FOMO Warning FOMO Over-sized example',
    ])
  })
})
