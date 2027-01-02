export function concatBytes(parts: Uint8Array[]): Uint8Array {
  const total = parts.reduce((sum, part) => sum + part.length, 0);
  const out = new Uint8Array(total);
  let offset = 0;
  for (const part of parts) {
    out.set(part, offset);
    offset += part.length;
  }
  return out;
}

export function equalBytes(a: Uint8Array, b: Uint8Array): boolean {
  if (a.length !== b.length) return false;
  let diff = 0;
  for (let i = 0; i < a.length; i++) diff |= a[i] ^ b[i];
  return diff === 0;
}

export function readU8(data: Uint8Array, offset: number): [number, number] {
  if (offset >= data.length) throw new Error("Unexpected end of transaction bytes");
  return [data[offset], offset + 1];
}

export function readU16LE(data: Uint8Array, offset: number): [number, number] {
  if (offset + 2 > data.length) throw new Error("Unexpected end of transaction bytes");
  return [data[offset] | (data[offset + 1] << 8), offset + 2];
}

export function readU32LE(data: Uint8Array, offset: number): [number, number] {
  if (offset + 4 > data.length) throw new Error("Unexpected end of transaction bytes");
  const value =
    data[offset] |
    (data[offset + 1] << 8) |
    (data[offset + 2] << 16) |
    (data[offset + 3] << 24);
  return [value >>> 0, offset + 4];
}

export function readU64LE(data: Uint8Array, offset: number): [bigint, number] {
  if (offset + 8 > data.length) throw new Error("Unexpected end of instruction data");
  let value = 0n;
  for (let i = 0; i < 8; i++) {
    value |= BigInt(data[offset + i]) << BigInt(8 * i);
  }
  return [value, offset + 8];
}

export function readBytes(data: Uint8Array, offset: number, length: number): [Uint8Array, number] {
  if (offset + length > data.length) throw new Error("Unexpected end of transaction bytes");
  return [data.slice(offset, offset + length), offset + length];
}

export function readCompactU16(data: Uint8Array, offset: number): [number, number] {
  let value = 0;
  for (let i = 0; i < 3; i++) {
    if (offset >= data.length) throw new Error("Unexpected end of compact-u16");
    const byte = data[offset++];
    value |= (byte & 0x7f) << (i * 7);
    if ((byte & 0x80) === 0) return [value, offset];
  }
  throw new Error("Invalid compact-u16");
}

export function encodeCompactU16(value: number): Uint8Array {
  if (value < 0 || value > 0xffff) throw new Error("compact-u16 out of range");
  const bytes: number[] = [];
  let remaining = value;
  while (true) {
    let byte = remaining & 0x7f;
    remaining >>= 7;
    if (remaining === 0) {
      bytes.push(byte);
      break;
    }
    bytes.push(byte | 0x80);
  }
  return Uint8Array.from(bytes);
}

export function u16LE(value: number): Uint8Array {
  return Uint8Array.of(value & 0xff, (value >> 8) & 0xff);
}

export function u32LE(value: number): Uint8Array {
  return Uint8Array.of(
    value & 0xff,
    (value >> 8) & 0xff,
    (value >> 16) & 0xff,
    (value >> 24) & 0xff,
  );
}

export function u64LE(value: bigint): Uint8Array {
  const out = new Uint8Array(8);
  let remaining = value;
  for (let i = 0; i < 8; i++) {
    out[i] = Number(remaining & 0xffn);
    remaining >>= 8n;
  }
  return out;
}

export function bytesToHex(data: Uint8Array): string {
  return Array.from(data, (b) => b.toString(16).padStart(2, "0")).join("");
}

export function shortKey(key: string, size = 4): string {
  if (key.length <= size * 2 + 1) return key;
  return `${key.slice(0, size)}…${key.slice(-size)}`;
}

export const U64_MAX = 2n ** 64n - 1n;
