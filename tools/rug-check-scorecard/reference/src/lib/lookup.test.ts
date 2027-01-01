import { describe, expect, it, vi } from 'vitest'
import { USDC_MINT } from './base58'
import { HIGH_RISK_DEMO_MINT, MID_RISK_DEMO_MINT } from './demos'
import { buildPublicLookupUrls, isAllowedPublicLookupUrl, lookupToken } from './lookup'

function jsonResponse(data: unknown, status = 200): Response {
  return new Response(JSON.stringify(data), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })
}

describe('lookup and demo handling', () => {
  it('returns fictional demo scorecards without calling the network', async () => {
    const fetchImpl = vi.fn()
    const mid = await lookupToken(MID_RISK_DEMO_MINT, { fetchImpl, now: Date.parse('2026-12-23T03:00:00.000Z') })
    const high = await lookupToken(HIGH_RISK_DEMO_MINT, { fetchImpl, now: Date.parse('2026-12-23T03:00:00.000Z') })
    expect(fetchImpl).not.toHaveBeenCalled()
    expect(mid.ok).toBe(true)
    expect(high.ok).toBe(true)
    if (mid.ok) expect(mid.card.source).toBe('demo')
    if (high.ok) {
      expect(high.card.symbol).toBe('FAKEPUMP')
      expect(high.card.grade).toBe('F')
    }
  })

  it('builds a live USDC card from public API payloads', async () => {
    const fetchImpl = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input)
      if (url.includes('/report/summary')) {
        return jsonResponse({ score_normalised: 1, lpLockedPct: 0, risks: [] })
      }
      if (url.includes('rugcheck')) {
        return jsonResponse({
          mint: USDC_MINT,
          token: {
            mintAuthority: 'BJE5MMbqXjVwjAF7oxwPYXnTXDyspzZyt4vwenNw5ruG',
            freezeAuthority: '7dGbd2QZcCKcTndnHcTL8q7SMVXAkp688NTQYwrRCrar',
            supply: 100,
          },
          tokenMeta: { name: 'USD Coin', symbol: 'USDC', mutable: true },
          topHolders: null,
          risks: [],
          score_normalised: 1,
          markets: null,
          verification: { jup_verified: true, jup_strict: true },
        })
      }
      return jsonResponse({
        pairs: [
          {
            chainId: 'solana',
            baseToken: { address: USDC_MINT, name: 'USD Coin', symbol: 'USDC' },
            quoteToken: { address: 'So11111111111111111111111111111111111111112', symbol: 'SOL' },
            liquidity: { usd: 2_000_000 },
            marketCap: 69_000_000_000,
            pairCreatedAt: Date.parse('2024-01-01T00:00:00.000Z'),
            volume: { h24: 5_000_000 },
            txns: { h24: { buys: 2000, sells: 1900 } },
          },
        ],
      })
    }) as unknown as typeof fetch

    const result = await lookupToken(USDC_MINT, {
      fetchImpl,
      now: Date.parse('2026-12-23T03:00:00.000Z'),
    })
    expect(result.ok).toBe(true)
    if (result.ok) {
      expect(result.card.symbol).toBe('USDC')
      expect(result.card.grade).toBe('A')
      expect(result.card.source).toBe('live')
    }
  })

  it('falls back when one upstream API fails', async () => {
    const fetchImpl = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input)
      if (url.includes('rugcheck')) {
        return jsonResponse({ error: 'nope' }, 503)
      }
      return jsonResponse({
        pairs: [
          {
            chainId: 'solana',
            baseToken: { address: USDC_MINT, name: 'USD Coin', symbol: 'USDC' },
            quoteToken: { address: 'So11111111111111111111111111111111111111112', symbol: 'SOL' },
            liquidity: { usd: 80_000 },
            marketCap: 1_000_000,
            pairCreatedAt: Date.parse('2026-12-01T00:00:00.000Z'),
            volume: { h24: 20_000 },
            txns: { h24: { buys: 40, sells: 38 } },
          },
        ],
      })
    }) as unknown as typeof fetch

    const result = await lookupToken(USDC_MINT, { fetchImpl })
    expect(result.ok).toBe(true)
    if (result.ok) {
      expect(result.card.source).toBe('partial')
      expect(result.card.notes.some((note) => note.includes('RugCheck'))).toBe(true)
    }
  })

  it('only builds allowlisted public API URLs from a validated mint', async () => {
    const urls = buildPublicLookupUrls(USDC_MINT)
    expect(urls).toEqual([
      `https://api.rugcheck.xyz/v1/tokens/${USDC_MINT}/report`,
      `https://api.rugcheck.xyz/v1/tokens/${USDC_MINT}/report/summary`,
      `https://api.dexscreener.com/latest/dex/tokens/${USDC_MINT}`,
    ])
    expect(urls.every(isAllowedPublicLookupUrl)).toBe(true)
    expect(isAllowedPublicLookupUrl('https://evil.example/steal')).toBe(false)
    expect(isAllowedPublicLookupUrl(`https://rugcheck.xyz/tokens/${USDC_MINT}`)).toBe(false)

    const fetchImpl = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input)
      expect(isAllowedPublicLookupUrl(url)).toBe(true)
      if (url.includes('dexscreener')) return jsonResponse({ pairs: [] })
      return jsonResponse({ risks: [], score_normalised: 1, token: { mintAuthority: null, freezeAuthority: null } })
    }) as unknown as typeof fetch

    await lookupToken(USDC_MINT, { fetchImpl })
    expect(fetchImpl).toHaveBeenCalledTimes(3)
  })

  it('returns a clear error when every upstream is unavailable', async () => {
    const fetchImpl = vi.fn(async () => {
      throw new Error('offline')
    }) as unknown as typeof fetch
    const result = await lookupToken(USDC_MINT, { fetchImpl, timeoutMs: 50 })
    expect(result.ok).toBe(false)
    if (!result.ok) {
      expect(result.error).toMatch(/did not return data/i)
    }
  })
})
