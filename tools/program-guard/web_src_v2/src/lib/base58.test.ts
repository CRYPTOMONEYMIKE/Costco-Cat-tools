import { describe, expect, it, vi } from 'vitest'
import { analyzeProgram } from './analyze.ts'
import { decodeBase58, encodeBase58, isSolanaPubkey } from './base58.ts'
import { SolanaRpcClient } from './rpc.ts'

describe('base58 validation', () => {
  it('accepts known 32-byte Solana program ids', () => {
    expect(isSolanaPubkey('SQDS4ep65T869zMMBKyuUq6aD6EgTu8psMjkvj52pCf')).toBe(true)
    expect(isSolanaPubkey('11111111111111111111111111111111')).toBe(true)
    expect(isSolanaPubkey('MarBmsSgKXdrN1egZf5sqe1TMai9K1rChYNDJgjq7aD')).toBe(true)
  })

  it('rejects wrong length, bad charset, and empty input', () => {
    expect(isSolanaPubkey('')).toBe(false)
    expect(isSolanaPubkey('not-a-key')).toBe(false)
    expect(isSolanaPubkey('0OIl111111111111111111111111111111')).toBe(false)
    expect(isSolanaPubkey('abc')).toBe(false)
  })

  it('round-trips a 32-byte payload', () => {
    const bytes = Uint8Array.from({ length: 32 }, (_, i) => i + 1)
    const encoded = encodeBase58(bytes)
    expect(decodeBase58(encoded)).toEqual(bytes)
    expect(isSolanaPubkey(encoded)).toBe(true)
  })

  it('round-trips the all-zero system program id', () => {
    const zeros = new Uint8Array(32)
    expect(encodeBase58(zeros)).toBe('11111111111111111111111111111111')
    expect(decodeBase58('11111111111111111111111111111111')).toEqual(zeros)
  })

  it('does not fetch when the program id is invalid', async () => {
    const fetchImpl = vi.fn()
    const rpc = new SolanaRpcClient({ fetchImpl })
    const result = await analyzeProgram('definitely-not-base58', {
      rpc,
      signal: new AbortController().signal,
    })
    expect(result.verdict).toBe('invalid-input')
    expect(fetchImpl).not.toHaveBeenCalled()
  })
})

