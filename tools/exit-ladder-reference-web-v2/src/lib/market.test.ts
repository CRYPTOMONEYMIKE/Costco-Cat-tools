import { describe, expect, it } from 'vitest'
import {
  clampImpactPct,
  priceUsdForMint,
  quoteBuySlippage,
  selectPairForMint,
  snapshotFromPair,
  SOL_MINT,
  type DexPair,
} from './market'
import {
  applyTokenSnapshot,
  displayTargetMcap,
  nextRungId,
  shouldApplyFetchedSolPrice,
  syncRungTargetMcaps,
} from './planState'
import { defaultInputs } from './scenarios'
import { fitCanvasText, revokeObjectUrlLater } from './exportCard'

const BONK = 'DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263'

function pair(overrides: Partial<DexPair> = {}): DexPair {
  return {
    dexId: 'raydium',
    priceUsd: '2',
    priceNative: '0.01',
    marketCap: 1000,
    fdv: 1200,
    liquidity: { usd: 500 },
    volume: { h24: 50 },
    baseToken: { address: BONK, name: 'Bonk', symbol: 'BONK' },
    quoteToken: { address: SOL_MINT, name: 'Wrapped SOL', symbol: 'SOL' },
    ...overrides,
  }
}

describe('DexScreener pair parsing', () => {
  it('prefers the deepest pair where the mint is the base token', () => {
    const selected = selectPairForMint([
      pair({ liquidity: { usd: 10 }, baseToken: { address: BONK, symbol: 'BONK', name: 'Bonk' } }),
      pair({ liquidity: { usd: 90 } }),
    ], BONK)
    expect(selected?.liquidity?.usd).toBe(90)
  })

  it('falls back to a quote-token pair and converts the quote price into USD', () => {
    const quotePair = pair({
      priceUsd: '2',
      priceNative: '0.01',
      baseToken: { address: BONK, name: 'Bonk', symbol: 'BONK' },
      quoteToken: { address: SOL_MINT, name: 'Wrapped SOL', symbol: 'SOL' },
    })
    expect(selectPairForMint([quotePair], SOL_MINT)?.quoteToken?.symbol).toBe('SOL')
    expect(priceUsdForMint(quotePair, SOL_MINT)).toBeCloseTo(200, 8)
    const snapshot = snapshotFromPair(SOL_MINT, quotePair, 9)
    expect(snapshot.symbol).toBe('SOL')
    expect(snapshot.priceUsd).toBeCloseTo(200, 8)
    expect(snapshot.marketCapUsd).toBeNull()
  })

  it('does not reuse a previous token price or market cap when the new pair is missing those fields', () => {
    const previous = defaultInputs()
    previous.entryPriceUsd = 0.42
    previous.entryMcapUsd = 999
    previous.tokenSymbol = 'OLD'
    const snapshot = snapshotFromPair(BONK, pair({ priceUsd: undefined, marketCap: undefined, fdv: undefined }), 5)
    const next = applyTokenSnapshot(previous, snapshot)
    expect(next.entryPriceUsd).toBeNull()
    expect(next.entryMcapUsd).toBeNull()
    expect(next.tokenSymbol).toBe('BONK')
  })
})

describe('Jupiter quote guards', () => {
  it('clamps negative or invalid price impact to 0', () => {
    expect(clampImpactPct('-0.2')).toBe(0)
    expect(clampImpactPct('nope')).toBe(0)
    expect(clampImpactPct('0.015')).toBeCloseTo(1.5, 8)
  })

  it('refuses to quote SOL against SOL', async () => {
    await expect(quoteBuySlippage(SOL_MINT, 100, 150)).rejects.toThrow(/SOL quoted against SOL/)
  })
})

describe('planner state helpers', () => {
  it('keeps target market caps in sync when entry market cap changes', () => {
    const inputs = defaultInputs()
    const synced = syncRungTargetMcaps(inputs.rungs, 300000)
    expect(displayTargetMcap(synced[0]!, 300000)).toBe(600000)
    expect(synced[0]?.targetMcap).toBe(600000)
    expect(displayTargetMcap({ ...inputs.rungs[0]!, targetMcap: 300000 }, 450000)).toBe(900000)
  })

  it('does not let a mount-time SOL price overwrite a user edit', () => {
    expect(shouldApplyFetchedSolPrice(true, 180)).toBe(false)
    expect(shouldApplyFetchedSolPrice(false, 180)).toBe(true)
    expect(shouldApplyFetchedSolPrice(false, null)).toBe(false)
  })

  it('issues unique rung ids from a monotonic counter', () => {
    expect(nextRungId(1)).toBe('rung-1')
    expect(nextRungId(2)).not.toBe(nextRungId(1))
  })
})

describe('PNG export helpers', () => {
  it('truncates text that would overflow the canvas width', () => {
    const measure = (value: string) => value.length * 10
    expect(fitCanvasText('MICRO', 100, measure)).toBe('MICRO')
    expect(fitCanvasText('VeryLongTokenName', 80, measure)).toBe('VeryLon…')
  })

  it('defers object URL revocation until after the download click', async () => {
    const revoked: string[] = []
    const originalWindow = globalThis.window
    const originalRevoke = URL.revokeObjectURL
    // Node test env has no window; provide the timer surface the helper uses.
    ;(globalThis as { window?: { setTimeout: typeof setTimeout } }).window = { setTimeout }
    URL.revokeObjectURL = (url: string) => {
      revoked.push(url)
    }
    try {
      revokeObjectUrlLater('blob:plan', 20)
      expect(revoked).toEqual([])
      await new Promise((resolve) => setTimeout(resolve, 40))
      expect(revoked).toEqual(['blob:plan'])
    } finally {
      URL.revokeObjectURL = originalRevoke
      if (originalWindow) globalThis.window = originalWindow
      else delete (globalThis as { window?: unknown }).window
    }
  })
})
