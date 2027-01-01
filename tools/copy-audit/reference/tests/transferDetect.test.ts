import { describe, expect, it } from 'vitest'
import { collectTrapFlags, detectSoldWithoutBuy } from '../src/lib/detectors'
import { reconstructClosedTrades } from '../src/lib/pnl'
import type { LedgerEvent } from '../src/lib/types'

describe('transferred-token detection', () => {
  it('flags a sell that has no prior buy because inventory was transferred in', () => {
    const events: LedgerEvent[] = [
      {
        id: 'gift',
        slot: 5,
        blockTime: 100,
        mint: 'GiftMint',
        symbol: 'GIFT',
        side: 'transfer_in',
        tokenAmount: 1000,
        quoteUsd: 0,
        priceUsd: 0,
      },
      {
        id: 'dump',
        slot: 50,
        blockTime: 400,
        mint: 'GiftMint',
        symbol: 'GIFT',
        side: 'sell',
        tokenAmount: 1000,
        quoteUsd: 12_000,
        priceUsd: 12,
      },
    ]
    const closed = reconstructClosedTrades(events)
    expect(closed).toHaveLength(1)
    expect(closed[0]?.transferredIn).toBe(true)
    expect(closed[0]?.basisKnown).toBe(true)
    expect(closed[0]?.bought).toBe(false)
    expect(closed[0]?.costUsd).toBe(0)
    expect(closed[0]?.pnlUsd).toBe(12_000)
    expect(detectSoldWithoutBuy(closed)).toHaveLength(1)
    expect(collectTrapFlags(closed).some((flag) => flag.id === 'sold_without_buy')).toBe(true)
  })

  it('does not flag a normal bought-and-sold round trip', () => {
    const events: LedgerEvent[] = [
      {
        id: 'buy',
        slot: 5,
        blockTime: 100,
        mint: 'RealMint',
        symbol: 'REAL',
        side: 'buy',
        tokenAmount: 10,
        quoteUsd: 100,
        priceUsd: 10,
      },
      {
        id: 'sell',
        slot: 80,
        blockTime: 900,
        mint: 'RealMint',
        symbol: 'REAL',
        side: 'sell',
        tokenAmount: 10,
        quoteUsd: 130,
        priceUsd: 13,
      },
    ]
    const closed = reconstructClosedTrades(events)
    expect(detectSoldWithoutBuy(closed)).toHaveLength(0)
  })

  it('does not treat a sell with no buy in the scanned window as realized profit', () => {
    const events: LedgerEvent[] = [
      {
        id: 'sell-only',
        slot: 90,
        blockTime: 900,
        mint: 'OldMint',
        symbol: 'OLD',
        side: 'sell',
        tokenAmount: 5,
        quoteUsd: 80,
        priceUsd: 16,
      },
    ]
    const closed = reconstructClosedTrades(events)
    expect(closed).toHaveLength(1)
    expect(closed[0]?.basisKnown).toBe(false)
    expect(closed[0]?.pnlUsd).toBe(0)
    expect(detectSoldWithoutBuy(closed)).toHaveLength(0)
  })
})
