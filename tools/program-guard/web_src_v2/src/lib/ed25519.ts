import { decodeBase58 } from './base58.ts'

const P = (1n << 255n) - 19n
const D = mod(-121665n * modInv(121666n, P), P)

function mod(value: bigint, modulus: bigint): bigint {
  const remainder = value % modulus
  return remainder >= 0n ? remainder : remainder + modulus
}

function modPow(base: bigint, exponent: bigint, modulus: bigint): bigint {
  let result = 1n
  let b = mod(base, modulus)
  let e = exponent
  while (e > 0n) {
    if (e & 1n) result = (result * b) % modulus
    b = (b * b) % modulus
    e >>= 1n
  }
  return result
}

function modInv(value: bigint, modulus: bigint): bigint {
  return modPow(value, modulus - 2n, modulus)
}

function bytesToBigIntLE(bytes: Uint8Array): bigint {
  let value = 0n
  for (let i = bytes.length - 1; i >= 0; i -= 1) {
    const byte = bytes[i]
    if (byte === undefined) return 0n
    value = (value << 8n) + BigInt(byte)
  }
  return value
}

function isQuadraticResidue(value: bigint): boolean {
  const reduced = mod(value, P)
  if (reduced === 0n) return true
  return modPow(reduced, (P - 1n) / 2n, P) === 1n
}

export function isOnCurve(bytes: Uint8Array): boolean {
  if (bytes.length !== 32) return false

  const copy = Uint8Array.from(bytes)
  const last = copy[31]
  if (last === undefined) return false
  copy[31] = last & 0x7f

  const y = bytesToBigIntLE(copy)
  if (y >= P) return false

  const y2 = mod(y * y, P)
  const u = mod(y2 - 1n, P)
  const v = mod(D * y2 + 1n, P)
  if (v === 0n) return false

  const x2 = mod(u * modInv(v, P), P)
  return isQuadraticResidue(x2)
}

export function isOnCurveAddress(address: string): boolean {
  const decoded = decodeBase58(address.trim())
  if (!decoded) return false
  if (decoded.length > 32) return false
  const bytes = new Uint8Array(32)
  bytes.set(decoded, 32 - decoded.length)
  return isOnCurve(bytes)
}

