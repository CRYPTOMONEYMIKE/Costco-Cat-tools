import { describe, expect, it } from 'vitest'
import { USDC_MINT } from './base58'
import { demoScorecard, highRiskSnapshot, midRiskSnapshot } from './demos'
import { gradeFromScore, scoreSnapshot } from './scoring'
import type { TokenSnapshot } from './types'

const NOW = Date.parse('2026-12-23T03:00:00.000Z')

function usdcLikeSnapshot(): TokenSnapshot {
  return {
    mint: USDC_MINT,
    name: 'USD Coin',
    symbol: 'USDC',
    source: 'live',
    notes: [],
    mintAuthority: 'BJE5MMbqXjVwjAF7oxwPYXnTXDyspzZyt4vwenNw5ruG',
    freezeAuthority: '7dGbd2QZcCKcTndnHcTL8q7SMVXAkp688NTQYwrRCrar',
    authoritiesKnown: true,
    topHolders: [],
    holdersKnown: false,
    graphInsidersDetected: 0,
    liquidityUsd: 2_068_750,
    lpLockedPct: 0,
    marketCapUsd: 69_000_000_000,
    pairCreatedAt: Date.parse('2024-08-15T00:00:00.000Z'),
    volumeH24: 5_268_781,
    buysH24: 2058,
    sellsH24: 1231,
    risks: [],
    risksKnown: true,
    rugged: false,
    jupVerified: true,
    jupStrict: true,
    creator: '2wmVCSfPxGPjrnMMn7rchp4uaeoTqN39mXFC2zhPdri9',
    creatorBalancePct: 0,
    mutableMetadata: true,
    rugcheckScoreNormalised: 1,
    fetchedAt: '2026-12-23T03:00:00.000Z',
  }
}

describe('scoring', () => {
  it('maps score bands to A-F grades', () => {
    expect(gradeFromScore(94)).toBe('A')
    expect(gradeFromScore(80)).toBe('B')
    expect(gradeFromScore(66)).toBe('C')
    expect(gradeFromScore(50)).toBe('D')
    expect(gradeFromScore(12)).toBe('F')
  })

  it('grades a USDC-like verified snapshot as A', () => {
    const card = scoreSnapshot(usdcLikeSnapshot(), NOW)
    expect(card.grade).toBe('A')
    expect(card.score).toBeGreaterThanOrEqual(90)
    expect(card.checks).toHaveLength(5)
  })

  it('grades the mid-risk demo as a mixed C or D', () => {
    const card = demoScorecard('mid', NOW)
    expect(['C', 'D']).toContain(card.grade)
    expect(card.score).toBeGreaterThanOrEqual(40)
    expect(card.score).toBeLessThan(75)
    expect(card.symbol).toBe('PAPER')
  })

  it('grades the fictional $FAKEPUMP demo as F', () => {
    const card = demoScorecard('high', NOW)
    expect(card.grade).toBe('F')
    expect(card.score).toBeLessThan(40)
    expect(card.symbol).toBe('FAKEPUMP')
    expect(JSON.stringify(card)).not.toMatch(/CCAT|Costco Cat/i)
  })

  it('does not treat missing holder data as a perfect pass', () => {
    const snapshot = midRiskSnapshot()
    snapshot.holdersKnown = false
    snapshot.topHolders = []
    const card = scoreSnapshot(snapshot, NOW)
    const holders = card.checks.find((check) => check.id === 'holders')
    expect(holders?.status).toBe('unknown')
    expect(holders?.score).toBeLessThan(20)
  })

  it('keeps high-risk demo copy free of Costco Cat as a rug example', () => {
    const snapshot = highRiskSnapshot()
    expect(snapshot.name).toBe('Fake Pump')
    expect(snapshot.notes.join(' ')).toMatch(/FAKEPUMP/)
    expect(snapshot.notes.join(' ')).not.toMatch(/CCAT/)
  })
})
