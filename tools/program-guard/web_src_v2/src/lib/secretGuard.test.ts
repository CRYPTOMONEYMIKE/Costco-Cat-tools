import { describe, expect, it, vi } from 'vitest'
import { analyzeProgram } from './analyze.ts'
import { SolanaRpcClient } from './rpc.ts'
import { inspectSecretInput } from './secretGuard.ts'

const SEED_12 =
  'abandon ability able about above absent absorb abstract absurd abuse access accident'
const SEED_24 =
  'abandon ability able about above absent absorb abstract absurd abuse access accident abandon ability able about above absent absorb abstract absurd abuse access accident'

const JSON_KEYPAIR = `[${Array.from({ length: 64 }, (_, i) => i).join(',')}]`
const BASE58_SECRET =
  '1GMkH3brNXiNNs1tiFZHu4yZSRrzJwxi5wB9bHFtMinfCXNnR1adh8Vo8NTheK4evneedH4qmvjeqcBBNAefgS'
const HEX_SECRET = '11'.repeat(64)

describe('secret-input guard', () => {
  it('blocks 12-word and 24-word seed phrases', () => {
    expect(inspectSecretInput(SEED_12)).toMatchObject({ blocked: true, kind: 'seed-phrase' })
    expect(inspectSecretInput(SEED_24)).toMatchObject({ blocked: true, kind: 'seed-phrase' })
  })

  it('blocks a 64-byte JSON keypair array', () => {
    expect(inspectSecretInput(JSON_KEYPAIR)).toMatchObject({ blocked: true, kind: 'json-keypair' })
  })

  it('blocks a base58 private key and a hex private key', () => {
    expect(inspectSecretInput(BASE58_SECRET)).toMatchObject({
      blocked: true,
      kind: 'base58-private-key',
    })
    expect(inspectSecretInput(HEX_SECRET)).toMatchObject({
      blocked: true,
      kind: 'hex-private-key',
    })
    expect(inspectSecretInput('11'.repeat(32))).toMatchObject({
      blocked: true,
      kind: 'hex-private-key',
    })
  })

  it('allows a normal public program id', () => {
    expect(inspectSecretInput('SQDS4ep65T869zMMBKyuUq6aD6EgTu8psMjkvj52pCf')).toEqual({
      blocked: false,
    })
  })

  it('makes zero network calls when a secret is submitted', async () => {
    const fetchImpl = vi.fn()
    const rpc = new SolanaRpcClient({ fetchImpl })
    const result = await analyzeProgram(SEED_12, {
      rpc,
      signal: new AbortController().signal,
    })
    expect(result.verdict).toBe('secret-blocked')
    expect(fetchImpl).not.toHaveBeenCalled()
  })
})

