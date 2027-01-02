import { describe, expect, it } from 'vitest'
import { applyRoundTripFees, simulateCopyReplay, simulateCopyTrade } from '../src/lib/copyReplay'
import { snipePricePath, swingPricePath } from '../src/lib/pricePath'
import type { ClosedTrade } from '../src/lib/types'

function snipeTrade(): ClosedTrade {
  return {
    id: 'snipe',
    mint: 'SnipeMint',
    symbol: 'SNP',
    buyTime: 1,
    sellTime: 2,
    buySlot: 10,
    sellSlot: 12,
    holdSeconds: 0.8,
    holdBlocks: 2,
    tokenAmount: 1000,
    costUsd: 200,
    proceedsUsd: 228,
    pnlUsd: 28,
    returnPct: 0.14,
    bought: true,
    transferredIn: false,
    basisKnown: true,
    pricePath: snipePricePath(0.2, 0.228, 0.8),
  }
}

function swingTrade(): ClosedTrade {
  return {
    id: 'swing',
    mint: 'SwingMint',
    symbol: 'RVR',
    buyTime: 1,
    sellTime: 1 + 20 * 3600,
    buySlot: 10,
    sellSlot: 200_000,
    holdSeconds: 20 * 3600,
    holdBlocks: 180_000,
    tokenAmount: 100,
    costUsd: 200,
    proceedsUsd: 240,
    pnlUsd: 40,
    returnPct: 0.2,
    bought: true,
    transferredIn: false,
    basisKnown: true,
    pricePath: swingPricePath(2, 2.4, 20 * 3600),
  }
}

describe('copy-delay replay math', () => {
  it('applies fees on both entry and exit', () => {
    expect(applyRoundTripFees(0.1, 0)).toBeCloseTo(0.1, 8)
    expect(applyRoundTripFees(0.1, 1)).toBeLessThan(0.1)
  })

  it('makes a 2-block-late copier lose on a first-block snipe the leader won', () => {
    const sim = simulateCopyTrade(snipeTrade(), 0.8, 200, 1)
    expect(sim.leaderReturnPct).toBeGreaterThan(0)
    expect(sim.copierReturnPct).toBeLessThan(0)
  })

  it('keeps a swing trade copyable after a 15 second delay', () => {
    const sim = simulateCopyTrade(swingTrade(), 15, 200, 1)
    expect(sim.copierReturnPct).toBeGreaterThan(0)
    expect(Math.abs(sim.leaderReturnPct - sim.copierReturnPct)).toBeLessThan(0.03)
  })

  it('builds cumulative curves and a median copied return', () => {
    const result = simulateCopyReplay([snipeTrade(), swingTrade()], 0.8, 100, 1)
    expect(result.leaderCurve).toHaveLength(3)
    expect(result.copierCurve).toHaveLength(3)
    expect(result.leaderCurve[0]).toBe(0)
    expect(result.medianCopierReturnPct).toBeTypeOf('number')
    expect(result.trades).toHaveLength(2)
  })
})
