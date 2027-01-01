const ALPHABET = '123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz'
const INDEX = new Map([...ALPHABET].map((ch, i) => [ch, i]))

export function isBase58(value: string): boolean {
  if (!value) return false
  for (const ch of value) {
    if (!INDEX.has(ch)) return false
  }
  return true
}

export function decodeBase58(value: string): Uint8Array | null {
  if (!isBase58(value)) return null
  let zeros = 0
  while (zeros < value.length && value[zeros] === '1') zeros += 1

  const bytes: number[] = []
  for (let i = zeros; i < value.length; i += 1) {
    let carry = INDEX.get(value[i] ?? '') ?? 0
    for (let j = 0; j < bytes.length; j += 1) {
      const next = (bytes[j] ?? 0) * 58 + carry
      bytes[j] = next & 0xff
      carry = next >> 8
    }
    while (carry > 0) {
      bytes.push(carry & 0xff)
      carry >>= 8
    }
  }

  const decoded = new Uint8Array(zeros + bytes.length)
  for (let i = 0; i < bytes.length; i += 1) {
    decoded[decoded.length - 1 - i] = bytes[i] ?? 0
  }
  return decoded
}

export function isSolanaPublicKey(value: string): boolean {
  const trimmed = value.trim()
  if (trimmed.length < 32 || trimmed.length > 44) return false
  const decoded = decodeBase58(trimmed)
  return decoded !== null && decoded.length === 32
}
