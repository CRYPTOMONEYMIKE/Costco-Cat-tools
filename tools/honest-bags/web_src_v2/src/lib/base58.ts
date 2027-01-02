const ALPHABET = '123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz';
const INDEX = new Map<string, number>([...ALPHABET].map((ch, i) => [ch, i]));

export function isBase58(value: string): boolean {
  if (!value) return false;
  for (const ch of value) {
    if (!INDEX.has(ch)) return false;
  }
  return true;
}

export function decodeBase58(value: string): Uint8Array | null {
  if (!isBase58(value)) return null;

  const bytes: number[] = [0];
  for (const ch of value) {
    let carry = INDEX.get(ch) ?? 0;
    for (let i = 0; i < bytes.length; i += 1) {
      carry += bytes[i] * 58;
      bytes[i] = carry & 0xff;
      carry >>= 8;
    }
    while (carry > 0) {
      bytes.push(carry & 0xff);
      carry >>= 8;
    }
  }

  for (const ch of value) {
    if (ch === '1') bytes.push(0);
    else break;
  }

  // The digit loop starts with a placeholder 0. Drop it when the value is zero
  // so 32 leading "1" characters decode to exactly 32 zero bytes.
  if (bytes.length > 0 && bytes[0] === 0 && value.split('').every((ch) => ch === '1')) {
    bytes.shift();
  }

  return Uint8Array.from(bytes.reverse());
}

export function encodeBase58(bytes: Uint8Array): string {
  if (bytes.length === 0) return '';

  const digits: number[] = [0];
  for (const byte of bytes) {
    let carry = byte;
    for (let i = 0; i < digits.length; i += 1) {
      carry += digits[i] << 8;
      digits[i] = carry % 58;
      carry = (carry / 58) | 0;
    }
    while (carry > 0) {
      digits.push(carry % 58);
      carry = (carry / 58) | 0;
    }
  }

  let encoded = '';
  for (const byte of bytes) {
    if (byte === 0) encoded += '1';
    else break;
  }
  const allZero = bytes.every((byte) => byte === 0);
  if (!allZero) {
    for (let i = digits.length - 1; i >= 0; i -= 1) {
      encoded += ALPHABET[digits[i]];
    }
  }
  return encoded;
}

export function decodedByteLength(value: string): number | null {
  const decoded = decodeBase58(value);
  return decoded ? decoded.length : null;
}

export function isPublicKeyBytes(value: string): boolean {
  const decoded = decodeBase58(value);
  return decoded !== null && decoded.length === 32;
}
