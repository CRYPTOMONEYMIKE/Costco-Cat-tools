import { describe, expect, it } from 'vitest'
import { decodeBase58 } from './base58.ts'
import { isOnCurve, isOnCurveAddress } from './ed25519.ts'

describe('Ed25519 on-curve checks', () => {
  it('accepts known on-curve wallets and program ids', () => {
    expect(isOnCurveAddress('9WzDXwBbmkg8ZTbNMqUxvQRAyrZzDsGYdLVL9zYtAWWM')).toBe(true)
    expect(isOnCurveAddress('TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA')).toBe(true)
    expect(isOnCurveAddress('11111111111111111111111111111111')).toBe(true)
  })

  it('rejects known off-curve upgrade authorities used as PDAs', () => {
    expect(isOnCurveAddress('JADaUV8kvDpDbJr55wxXJHVaBS3VCj8thZZHjfeuCVLd')).toBe(false)
    expect(isOnCurveAddress('FytDrVzDybM1TwFQPGb8qaxZR7dBCzNeqT3vtQsceZQK')).toBe(false)
    expect(isOnCurveAddress('5u7o2WGgHckh18opTfPsqKb8E3nhDKcReBrbzUeXg2n7')).toBe(false)
    expect(isOnCurveAddress('551FBXSXdhcRDDkdcb3ThDRg84Mwe5Zs6YjJ1EEoyzBp')).toBe(false)
  })

  it('rejects the wrong byte length', () => {
    expect(isOnCurve(new Uint8Array(31))).toBe(false)
    const decoded = decodeBase58('9WzDXwBbmkg8ZTbNMqUxvQRAyrZzDsGYdLVL9zYtAWWM')
    expect(decoded).not.toBeNull()
    if (decoded) expect(isOnCurve(decoded)).toBe(true)
  })
})

