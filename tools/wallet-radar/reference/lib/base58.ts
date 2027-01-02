const ALPHABET = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz";
const INDEX = new Map(ALPHABET.split("").map((char, i) => [char, i]));

export function decodeBase58(value: string): Uint8Array | null {
  if (!value) return null;
  let zeros = 0;
  while (zeros < value.length && value[zeros] === "1") zeros += 1;

  const bytes: number[] = [];
  for (let i = zeros; i < value.length; i += 1) {
    const digit = INDEX.get(value[i] ?? "");
    if (digit === undefined) return null;
    let carry = digit;
    for (let j = 0; j < bytes.length; j += 1) {
      const next = (bytes[j] ?? 0) * 58 + carry;
      bytes[j] = next & 0xff;
      carry = next >> 8;
    }
    while (carry > 0) {
      bytes.push(carry & 0xff);
      carry >>= 8;
    }
  }

  const decoded = new Uint8Array(zeros + bytes.length);
  for (let i = 0; i < bytes.length; i += 1) {
    decoded[decoded.length - 1 - i] = bytes[i] ?? 0;
  }
  return decoded;
}

export function isSolanaPublicKey(value: string): boolean {
  if (value.length < 32 || value.length > 44) return false;
  const decoded = decodeBase58(value);
  return decoded !== null && decoded.length === 32;
}
