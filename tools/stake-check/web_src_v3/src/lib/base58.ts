const ALPHABET = '123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz'
const ALPHABET_MAP = new Map<string, number>(
  [...ALPHABET].map((char, index) => [char, index]),
)

export function decodeBase58(input: string): Uint8Array | null {
  if (input.length === 0) return null

  let zeros = 0
  while (zeros < input.length && input[zeros] === '1') {
    zeros += 1
  }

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

  const decoded = new Uint8Array(zeros + bytes.length)
  for (let i = 0; i < bytes.length; i += 1) {
    const value = bytes[i]
    if (value === undefined) return null
    decoded[decoded.length - 1 - i] = value
  }
  return decoded
}

export function encodeBase58(bytes: Uint8Array): string {
  let zeros = 0
  while (zeros < bytes.length && bytes[zeros] === 0) {
    zeros += 1
  }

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

  let encoded = '1'.repeat(zeros)
  for (let i = digits.length - 1; i >= 0; i -= 1) {
    const digit = digits[i]
    if (digit === undefined) continue
    encoded += ALPHABET[digit]
  }
  return encoded
}

