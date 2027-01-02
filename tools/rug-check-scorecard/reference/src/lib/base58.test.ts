import { describe, expect, it } from 'vitest'
import {
  extractMintCandidate,
  isValidSolanaMint,
  SECRET_STOP_MESSAGE,
  shortenMint,
  USDC_MINT,
  validateMintInput,
} from './base58'
import { HIGH_RISK_DEMO_MINT, MID_RISK_DEMO_MINT } from './demos'

describe('base58 mint validation', () => {
  it('accepts the live USDC mint and both demo mints', () => {
    expect(isValidSolanaMint(USDC_MINT)).toBe(true)
    expect(isValidSolanaMint(MID_RISK_DEMO_MINT)).toBe(true)
    expect(isValidSolanaMint(HIGH_RISK_DEMO_MINT)).toBe(true)
  })

  it('rejects empty, short, and non-base58 values', () => {
    expect(isValidSolanaMint('')).toBe(false)
    expect(isValidSolanaMint('not-a-mint')).toBe(false)
    expect(isValidSolanaMint('0OIl111111111111111111111111111111')).toBe(false)
    expect(validateMintInput('hello').ok).toBe(false)
  })

  it('extracts a mint from RugCheck and DexScreener links', () => {
    expect(extractMintCandidate(`https://rugcheck.xyz/tokens/${USDC_MINT}`)).toBe(USDC_MINT)
    expect(extractMintCandidate(`https://dexscreener.com/solana/${USDC_MINT}`)).toBe(USDC_MINT)
    expect(validateMintInput(`  ${USDC_MINT}  `)).toEqual({ ok: true, mint: USDC_MINT })
  })

  it('shortens a mint for receipts', () => {
    expect(shortenMint(USDC_MINT, 4)).toBe('EPjF…Dt1v')
  })

  it('stops seed phrases and private keys before any lookup', () => {
    const seed =
      'abandon ability able about above absent absorb abstract absurd abuse access accident'
    const sampleKeypair = '1GMkH3brNXiNNs1tiFZHu4yZSRrzJwxi5wB9bHFtMinfCXNnR1adh8Vo8NTheK4evneedH4qmvjeqcBBNAefgS'
    expect(validateMintInput(seed)).toEqual({ ok: false, error: SECRET_STOP_MESSAGE })
    expect(validateMintInput(sampleKeypair)).toEqual({ ok: false, error: SECRET_STOP_MESSAGE })
    expect(validateMintInput('[' + Array.from({ length: 64 }, (_, i) => i).join(',') + ']').ok).toBe(false)
  })

  it('parses known explorer links locally and rejects unknown URLs', () => {
    expect(extractMintCandidate(`https://rugcheck.xyz/tokens/${USDC_MINT}`)).toBe(USDC_MINT)
    expect(validateMintInput(`https://evil.example/steal?next=${USDC_MINT}`).ok).toBe(false)
    expect(extractMintCandidate('https://evil.example/phish')).toBe('')
  })
})
