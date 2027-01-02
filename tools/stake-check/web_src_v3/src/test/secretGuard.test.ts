import { describe, expect, it, vi } from 'vitest'
import { encodeBase58 } from '../lib/base58.ts'
import { checkStakeAccount } from '../lib/lookup.ts'
import { preflightLookupInput } from '../lib/preflight.ts'
import { detectSecretInput } from '../lib/secretGuard.ts'

const FAKE_SEED =
  'apple banana cherry dragon eagle forest grape honey island jungle kite lemon'

const FAKE_JSON_KEYPAIR = JSON.stringify(Array.from({ length: 64 }, (_, index) => index))

const FAKE_BASE58_PRIVATE_KEY = encodeBase58(Uint8Array.from({ length: 64 }, (_, index) => index + 1))

describe('secret-input guard', () => {
  it('detects 12-24 word seed phrases', () => {
    expect(detectSecretInput(FAKE_SEED)?.kind).toBe('seed-phrase')
    expect(detectSecretInput(`${FAKE_SEED} mango nectar`)?.kind).toBe('seed-phrase')
  })

  it('detects 64-byte JSON keypairs', () => {
    expect(detectSecretInput(FAKE_JSON_KEYPAIR)?.kind).toBe('json-keypair')
  })

  it('detects base58 private keys that decode to 64 bytes', () => {
    expect(FAKE_BASE58_PRIVATE_KEY.length).toBeGreaterThanOrEqual(80)
    expect(detectSecretInput(FAKE_BASE58_PRIVATE_KEY)?.kind).toBe('base58-private-key')
  })

  it('does not treat a normal public address as a secret', () => {
    expect(detectSecretInput('1vqy1P5Dc867hPrH4vHkwgpxFy6qabwfTb38E3hWT7')).toBeNull()
  })

  it('rejects secrets in preflight before lookup', () => {
    const result = preflightLookupInput(FAKE_SEED)
    expect(result.ok).toBe(false)
    if (!result.ok) expect(result.reason).toBe('secret')
  })

  it('makes zero network calls when a secret is submitted to lookup', async () => {
    const fetchImpl = vi.fn()
    await expect(
      checkStakeAccount(FAKE_JSON_KEYPAIR, { fetchImpl: fetchImpl as unknown as typeof fetch }),
    ).rejects.toThrow(/Secret input/)
    expect(fetchImpl).not.toHaveBeenCalled()
  })
})

