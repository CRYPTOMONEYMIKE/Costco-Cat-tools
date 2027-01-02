import { describe, expect, it } from 'vitest'
import { isValidSolanaAddress } from '../lib/address.ts'
import { decodeBase58, encodeBase58 } from '../lib/base58.ts'
import { preflightLookupInput } from '../lib/preflight.ts'

describe('base58 address validation', () => {
  it('accepts a 32-byte stake account address', () => {
    expect(isValidSolanaAddress('1vqy1P5Dc867hPrH4vHkwgpxFy6qabwfTb38E3hWT7')).toBe(true)
    expect(decodeBase58('1vqy1P5Dc867hPrH4vHkwgpxFy6qabwfTb38E3hWT7')?.length).toBe(32)
  })

  it('accepts the system program id', () => {
    expect(isValidSolanaAddress('11111111111111111111111111111111')).toBe(true)
  })

  it('rejects invalid base58 characters', () => {
    expect(isValidSolanaAddress('0OIl111111111111111111111111111111')).toBe(false)
  })

  it('rejects addresses that do not decode to 32 bytes', () => {
    const short = encodeBase58(Uint8Array.from({ length: 16 }, () => 7))
    expect(isValidSolanaAddress(short)).toBe(false)
  })

  it('rejects empty or whitespace-only input in preflight', () => {
    expect(preflightLookupInput('   ').ok).toBe(false)
  })

  it('round-trips encode and decode', () => {
    const bytes = Uint8Array.from({ length: 32 }, (_, index) => (index * 7) % 256)
    const encoded = encodeBase58(bytes)
    expect(Array.from(decodeBase58(encoded) ?? [])).toEqual(Array.from(bytes))
  })
})

