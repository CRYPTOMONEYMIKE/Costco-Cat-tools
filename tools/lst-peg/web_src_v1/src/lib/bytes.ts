export function readU64LE(data: Uint8Array, offset: number): bigint {
  if (offset < 0 || offset + 8 > data.length) {
    throw new Error(`Account data is too short to read a u64 at byte ${offset}.`);
  }
  let value = 0n;
  for (let i = 0; i < 8; i += 1) {
    value |= BigInt(data[offset + i]!) << (8n * BigInt(i));
  }
  return value;
}

export function decodeBase64(value: string): Uint8Array {
  const binary = atob(value);
  const out = new Uint8Array(binary.length);
  for (let i = 0; i < binary.length; i += 1) out[i] = binary.charCodeAt(i);
  return out;
}

export function ratioFromLamports(totalLamports: bigint, poolTokenSupply: bigint): number {
  if (poolTokenSupply <= 0n) {
    throw new Error("Pool token supply is zero, so fair value cannot be computed.");
  }
  const scale = 1_000_000_000_000n;
  return Number((totalLamports * scale) / poolTokenSupply) / 1e12;
}


