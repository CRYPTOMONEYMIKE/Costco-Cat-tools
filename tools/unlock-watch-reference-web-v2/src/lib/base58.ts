const ALPHABET = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz";
const INDEX = new Map<string, number>(
  [...ALPHABET].map((char, index) => [char, index]),
);

export function decodeBase58(value: string): Uint8Array | null {
  if (value.length === 0) return null;

  let zeros = 0;
  while (zeros < value.length && value[zeros] === "1") zeros += 1;

  const bytes: number[] = [];
  for (let i = zeros; i < value.length; i += 1) {
    const char = value[i];
    if (char === undefined) return null;
    const digit = INDEX.get(char);
    if (digit === undefined) return null;

    let carry = digit;
    for (let j = 0; j < bytes.length; j += 1) {
      const current = bytes[j];
      if (current === undefined) return null;
      carry += current * 58;
      bytes[j] = carry & 0xff;
      carry >>= 8;
    }
    while (carry > 0) {
      bytes.push(carry & 0xff);
      carry >>= 8;
    }
  }

  const decoded = new Uint8Array(zeros + bytes.length);
  for (let i = 0; i < bytes.length; i += 1) {
    const current = bytes[i];
    if (current === undefined) return null;
    decoded[decoded.length - 1 - i] = current;
  }
  return decoded;
}

export function encodeBase58(bytes: Uint8Array): string {
  if (bytes.length === 0) return "";

  let zeros = 0;
  while (zeros < bytes.length && bytes[zeros] === 0) zeros += 1;

  const digits: number[] = [];
  for (let i = zeros; i < bytes.length; i += 1) {
    let carry = bytes[i] ?? 0;
    for (let j = 0; j < digits.length; j += 1) {
      const current = digits[j] ?? 0;
      carry += current * 256;
      digits[j] = carry % 58;
      carry = Math.floor(carry / 58);
    }
    while (carry > 0) {
      digits.push(carry % 58);
      carry = Math.floor(carry / 58);
    }
  }

  let encoded = "1".repeat(zeros);
  for (let i = digits.length - 1; i >= 0; i -= 1) {
    const digit = digits[i];
    encoded += digit === undefined ? "" : ALPHABET[digit];
  }
  return encoded;
}

/** A Solana public key is base58 text that decodes to exactly 32 bytes. */
export function isSolanaPubkey(value: string): boolean {
  const trimmed = value.trim();
  if (trimmed.length < 32 || trimmed.length > 44) return false;
  const decoded = decodeBase58(trimmed);
  return decoded !== null && decoded.length === 32;
}

