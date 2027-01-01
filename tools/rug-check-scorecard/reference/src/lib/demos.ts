import { USDC_MINT } from './base58'
import { scoreSnapshot } from './scoring'
import type { Scorecard, TokenSnapshot } from './types'

export const MID_RISK_DEMO_MINT = 'G37fnRVJVovMxwrsZfpzP3q1Nejzxsgwyj4732eUuGvU'
export const HIGH_RISK_DEMO_MINT = '13AZipdBB4hu4kifDT4z9mQKVgU2kHSLKeTNZWN4HMmg'

export type DemoId = 'usdc' | 'mid' | 'high'

export interface DemoPreset {
  id: DemoId
  label: string
  hint: string
  mint: string
  live: boolean
}

export const DEMO_PRESETS: DemoPreset[] = [
  {
    id: 'usdc',
    label: 'USDC (Safe / Grade A)',
    hint: 'Live lookup of the official USD Coin mint',
    mint: USDC_MINT,
    live: true,
  },
  {
    id: 'mid',
    label: 'Mid-Risk Launch (Demo)',
    hint: 'Fictional $PAPER launch with mixed warning signs',
    mint: MID_RISK_DEMO_MINT,
    live: false,
  },
  {
    id: 'high',
    label: 'High-Risk Rug Trap (Demo)',
    hint: 'Fictional $FAKEPUMP trap so you can try the PNG export',
    mint: HIGH_RISK_DEMO_MINT,
    live: false,
  },
]

const DEMO_NOW = Date.parse('2026-12-23T03:00:00.000Z')

export function isDemoMint(mint: string): boolean {
  return mint === MID_RISK_DEMO_MINT || mint === HIGH_RISK_DEMO_MINT
}

export function midRiskSnapshot(fetchedAt = new Date().toISOString()): TokenSnapshot {
  return {
    mint: MID_RISK_DEMO_MINT,
    name: 'Paper Launch',
    symbol: 'PAPER',
    source: 'demo',
    notes: ['Fictional demo data. This is not a live token scan.'],
    mintAuthority: null,
    freezeAuthority: null,
    authoritiesKnown: true,
    topHolders: [
      { pct: 9.4, insider: false, isLp: false },
      { pct: 7.1, insider: false, isLp: false },
      { pct: 5.8, insider: true, isLp: false },
      { pct: 4.2, insider: false, isLp: false },
      { pct: 3.6, insider: false, isLp: false },
      { pct: 2.9, insider: false, isLp: false },
      { pct: 2.4, insider: false, isLp: false },
      { pct: 2.1, insider: false, isLp: false },
      { pct: 1.8, insider: false, isLp: false },
      { pct: 1.5, insider: false, isLp: false },
    ],
    holdersKnown: true,
    graphInsidersDetected: 6,
    liquidityUsd: 42_000,
    lpLockedPct: 55,
    marketCapUsd: 310_000,
    pairCreatedAt: DEMO_NOW - 3 * 24 * 3_600_000,
    volumeH24: 86_000,
    buysH24: 420,
    sellsH24: 390,
    risks: [
      {
        name: 'Mutable metadata',
        level: 'warn',
        description: 'Token metadata can be changed by the owner',
      },
    ],
    risksKnown: true,
    rugged: false,
    jupVerified: false,
    jupStrict: false,
    creator: 'DemoCreator111111111111111111111111111',
    creatorBalancePct: 2.4,
    mutableMetadata: true,
    rugcheckScoreNormalised: 28,
    fetchedAt,
    demoLabel: 'Mid-Risk Launch (Demo)',
  }
}

export function highRiskSnapshot(fetchedAt = new Date().toISOString()): TokenSnapshot {
  return {
    mint: HIGH_RISK_DEMO_MINT,
    name: 'Fake Pump',
    symbol: 'FAKEPUMP',
    source: 'demo',
    notes: ['Fictional demo data. $FAKEPUMP is not a real token and is not a live scan.'],
    mintAuthority: 'DemoMintAuthority1111111111111111111111',
    freezeAuthority: 'DemoFreezeAuthority11111111111111111111',
    authoritiesKnown: true,
    topHolders: [
      { pct: 22, insider: true, isLp: false },
      { pct: 16, insider: true, isLp: false },
      { pct: 12, insider: false, isLp: false },
      { pct: 9, insider: false, isLp: false },
      { pct: 7, insider: false, isLp: false },
      { pct: 5, insider: false, isLp: false },
      { pct: 4, insider: false, isLp: false },
      { pct: 3, insider: false, isLp: false },
      { pct: 2.4, insider: false, isLp: false },
      { pct: 1.8, insider: false, isLp: false },
    ],
    holdersKnown: true,
    graphInsidersDetected: 84,
    liquidityUsd: 3_200,
    lpLockedPct: 0,
    marketCapUsd: 480_000,
    pairCreatedAt: DEMO_NOW - 40 * 60_000,
    volumeH24: 19_000,
    buysH24: 80,
    sellsH24: 210,
    risks: [
      {
        name: 'Mint authority enabled',
        level: 'danger',
        description: 'Creator can mint more tokens',
      },
      {
        name: 'Freeze authority enabled',
        level: 'danger',
        description: 'Creator can freeze token accounts',
      },
      {
        name: 'Low liquidity',
        level: 'danger',
        description: 'Low amount of liquidity in the token pool',
        value: '$3200',
      },
      {
        name: 'High holder concentration',
        level: 'warn',
        description: 'Top holders own a large share of supply',
      },
    ],
    risksKnown: true,
    rugged: false,
    jupVerified: false,
    jupStrict: false,
    creator: 'DemoRugCreator111111111111111111111111',
    creatorBalancePct: 18,
    mutableMetadata: true,
    rugcheckScoreNormalised: 91,
    fetchedAt,
    demoLabel: 'High-Risk Rug Trap (Fictional Demo — $FAKEPUMP)',
  }
}

export function demoScorecard(id: Exclude<DemoId, 'usdc'>, now = Date.now()): Scorecard {
  const snapshot = id === 'mid' ? midRiskSnapshot() : highRiskSnapshot()
  return scoreSnapshot(snapshot, now)
}

export function demoScorecardForMint(mint: string, now = Date.now()): Scorecard | null {
  if (mint === MID_RISK_DEMO_MINT) return demoScorecard('mid', now)
  if (mint === HIGH_RISK_DEMO_MINT) return demoScorecard('high', now)
  return null
}
