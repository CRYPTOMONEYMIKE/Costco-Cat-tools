const ALPHABET = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz";
const ALPHABET_MAP: Record<string, number> = {};
for (let i = 0; i < ALPHABET.length; i += 1) {
  ALPHABET_MAP[ALPHABET[i]] = i;
}

export function isBase58(value: string): boolean {
  if (!value) return false;
  for (const char of value) {
    if (ALPHABET_MAP[char] === undefined) return false;
  }
  return true;
}

export function encodeBase58(bytes: Uint8Array): string {
  if (bytes.length === 0) return "";

  let zeros = 0;
  while (zeros < bytes.length && bytes[zeros] === 0) zeros += 1;

  const digits = [0];
  for (let i = zeros; i < bytes.length; i += 1) {
    let carry = bytes[i];
    for (let j = 0; j < digits.length; j += 1) {
      carry += digits[j] << 8;
      digits[j] = carry % 58;
      carry = (carry / 58) | 0;
    }
    while (carry > 0) {
      digits.push(carry % 58);
      carry = (carry / 58) | 0;
    }
  }

  let output = "1".repeat(zeros);
  for (let i = digits.length - 1; i >= 0; i -= 1) {
    output += ALPHABET[digits[i]];
  }
  return output;
}

export function decodeBase58(value: string): Uint8Array | null {
  if (!value || !isBase58(value)) return null;

  let zeros = 0;
  while (zeros < value.length && value[zeros] === "1") zeros += 1;

  const bytes = [0];
  for (let i = zeros; i < value.length; i += 1) {
    const digit = ALPHABET_MAP[value[i]];
    if (digit === undefined) return null;
    let carry = digit;
    for (let j = 0; j < bytes.length; j += 1) {
      carry += bytes[j] * 58;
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
    decoded[decoded.length - 1 - i] = bytes[i];
  }
  return decoded;
}
