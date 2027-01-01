const ALPHABET = '123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz'
const ALPHABET_MAP = new Map<string, number>(
  [...ALPHABET].map((char, index) => [char, index]),
)

export function decodeBase58(input: string): Uint8Array | null {
  if (input.length === 0) return null

  const bytes: number[] = []
  for (const char of input) {
    const value = ALPHABET_MAP.get(char)
    if (value === undefined) return null

    let carry = value
    for (let i = 0; i < bytes.length; i += 1) {
      const current = bytes[i]
      if (current === undefined) return null
      carry += current * 58
      bytes[i] = carry & 0xff
      carry >>= 8
    }
    while (carry > 0) {
      bytes.push(carry & 0xff)
      carry >>= 8
    }
  }

  for (const char of input) {
    if (char === '1') bytes.push(0)
    else break
  }

  return Uint8Array.from(bytes.reverse())
}

export function encodeBase58(bytes: Uint8Array): string {
  if (bytes.length === 0) return ''

  const digits: number[] = []
  for (const byte of bytes) {
    let carry = byte
    for (let i = 0; i < digits.length; i += 1) {
      const current = digits[i]
      if (current === undefined) continue
      carry += current << 8
      digits[i] = carry % 58
      carry = (carry / 58) | 0
    }
    while (carry > 0) {
      digits.push(carry % 58)
      carry = (carry / 58) | 0
    }
  }

  let encoded = ''
  for (const byte of bytes) {
    if (byte === 0) encoded += '1'
    else break
  }
  for (let i = digits.length - 1; i >= 0; i -= 1) {
    const digit = digits[i]
    if (digit === undefined) continue
    encoded += ALPHABET[digit]
  }
  return encoded
}

export function isSolanaPubkey(value: string): boolean {
  const trimmed = value.trim()
  if (trimmed.length < 32 || trimmed.length > 44) return false
  const decoded = decodeBase58(trimmed)
  return decoded !== null && decoded.length === 32
}

export function isBase58SecretKey(value: string): boolean {
  const trimmed = value.trim()
  if (trimmed.length < 80 || trimmed.length > 90) return false
  const decoded = decodeBase58(trimmed)
  return decoded !== null && decoded.length === 64
}

