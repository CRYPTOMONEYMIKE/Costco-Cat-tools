import { describe, expect, it } from 'vitest'
import { detectSecretMaterial, sanitizePublicInput } from '../src/lib/stopGuard'

const SEED_12 =
  'abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about'
const SEED_24 =
  'abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon art'
const HEX_64 = 'a'.repeat(64)
const HEX_128 = 'b'.repeat(128)
const BASE58_88 = `5${'K'.repeat(87)}`
const JSON_KEYPAIR = JSON.stringify(Array.from({ length: 64 }, (_, i) => i))
const PUBLIC_WALLET = '11111111111111111111111111111111'

describe('STOP guard', () => {
  it('blocks 12- and 24-word seed phrases before they can be kept', () => {
    expect(detectSecretMaterial(SEED_12)?.kind).toBe('seed')
    expect(detectSecretMaterial(SEED_24)?.kind).toBe('seed')
    expect(sanitizePublicInput(SEED_12).value).toBe('')
  })

  it('blocks xprv material', () => {
    expect(detectSecretMaterial('xprv9s21ZrQH143K3QTDL4LXw2F7HEK3wJUD2nW2nRk4stbPy6cq3jPPqjiChkVvvNKmPGJxWUtg6LnF5kejMRNNU3TGtRBeJgk33yuGBxrMPHi')?.kind).toBe(
      'xprv',
    )
  })

  it('blocks 64- and 128-character hex private keys', () => {
    expect(detectSecretMaterial(HEX_64)?.kind).toBe('hex_key')
    expect(detectSecretMaterial(`0x${HEX_128}`)?.kind).toBe('hex_key')
  })

  it('blocks 87-88 character base58 Solana private keys', () => {
    expect(BASE58_88).toHaveLength(88)
    expect(detectSecretMaterial(BASE58_88)?.kind).toBe('base58_secret')
    expect(detectSecretMaterial(`4${'M'.repeat(86)}`)?.kind).toBe('base58_secret')
  })

  it('blocks Solana JSON keypair arrays', () => {
    expect(detectSecretMaterial(JSON_KEYPAIR)?.kind).toBe('json_keypair')
  })

  it('allows a public wallet address', () => {
    expect(detectSecretMaterial(PUBLIC_WALLET)).toBeNull()
    expect(sanitizePublicInput(PUBLIC_WALLET).value).toBe(PUBLIC_WALLET)
  })
})
