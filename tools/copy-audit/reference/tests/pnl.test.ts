import { describe, expect, it } from 'vitest'
import { realizedPnl, reconstructClosedTrades, stripBestTrade, winRate } from '../src/lib/pnl'
import type { ClosedTrade, LedgerEvent } from '../src/lib/types'

function trade(partial: Partial<ClosedTrade> & Pick<ClosedTrade, 'id' | 'pnlUsd'>): ClosedTrade {
  return {
    mint: partial.mint ?? partial.id,
    symbol: partial.symbol ?? partial.id,
    buyTime: 1,
    sellTime: 2,
    buySlot: 1,
    sellSlot: 2,
    holdSeconds: 1,
    holdBlocks: 1,
    tokenAmount: 1,
    costUsd: 100,
    proceedsUsd: 100 + partial.pnlUsd,
    returnPct: partial.pnlUsd / 100,
    bought: true,
    transferredIn: false,
    basisKnown: true,
    pricePath: [
      { t: 0, price: 1 },
      { t: 1, price: 1 + partial.pnlUsd / 100 },
    ],
    ...partial,
  }
}

describe('PnL and win-rate math', () => {
  it('sums realized PnL and counts wins only when PnL is positive', () => {
    const trades = [
      trade({ id: 'a', pnlUsd: 40 }),
      trade({ id: 'b', pnlUsd: -10 }),
      trade({ id: 'c', pnlUsd: 0 }),
      trade({ id: 'd', pnlUsd: 15 }),
    ]
    expect(realizedPnl(trades)).toBe(45)
    const stats = winRate(trades)
    expect(stats.closedCount).toBe(4)
    expect(stats.wins).toBe(2)
    expect(stats.losses).toBe(1)
    expect(stats.winRate).toBe(0.5)
    expect(stats.realizedPnlUsd).toBe(45)
  })

  it('reconstructs a buy/sell round trip from ledger events', () => {
    const events: LedgerEvent[] = [
      {
        id: 'buy',
        slot: 10,
        blockTime: 1000,
        mint: 'MintA',
        symbol: 'AAA',
        side: 'buy',
        tokenAmount: 50,
        quoteUsd: 200,
        priceUsd: 4,
      },
      {
        id: 'sell',
        slot: 20,
        blockTime: 1600,
        mint: 'MintA',
        symbol: 'AAA',
        side: 'sell',
        tokenAmount: 50,
        quoteUsd: 260,
        priceUsd: 5.2,
      },
    ]
    const closed = reconstructClosedTrades(events)
    expect(closed).toHaveLength(1)
    expect(closed[0]?.pnlUsd).toBe(60)
    expect(closed[0]?.bought).toBe(true)
    expect(closed[0]?.holdSeconds).toBe(600)
    expect(winRate(closed).winRate).toBe(1)
  })
})

describe('best-trade strip-out', () => {
  it('removes the single best trade and reports its share of profit', () => {
    const trades = [
      trade({ id: 'small-win', pnlUsd: 20, symbol: 'AAA' }),
      trade({ id: 'jackpot', pnlUsd: 194_000, symbol: 'JACKPOT' }),
      trade({ id: 'loss', pnlUsd: -14_020, symbol: 'BBB' }),
    ]
    const strip = stripBestTrade(trades)
    expect(strip.totalPnlUsd).toBe(180_000)
    expect(strip.bestTradePnlUsd).toBe(194_000)
    expect(strip.bestTradeSymbol).toBe('JACKPOT')
    expect(strip.pnlWithoutBestUsd).toBe(-14_000)
    expect(strip.pctOfProfitFromBest).toBeCloseTo(194_000 / 180_000, 8)
  })
})
