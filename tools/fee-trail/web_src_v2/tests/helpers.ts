import { encodeBase58 } from "../src/lib/base58";
import { encodeBase64 } from "../src/lib/bytes";
import {
  BONDING_CURVE_DISCRIMINATOR,
  PUMP_FEES_PROGRAM_ID,
  PUMP_PROGRAM_ID,
  SHARING_CONFIG_DISCRIMINATOR,
} from "../src/lib/constants";
import { decodePublicKey } from "../src/lib/base58";

export function keyFromFill(fill: number): string {
  return encodeBase58(Uint8Array.from({ length: 32 }, () => fill));
}

export function writeU64(target: Uint8Array, offset: number, value: bigint) {
  let rest = value;
  for (let i = 0; i < 8; i += 1) {
    target[offset + i] = Number(rest & 0xffn);
    rest >>= 8n;
  }
}

export function writePubkey(target: Uint8Array, offset: number, address: string) {
  const bytes = decodePublicKey(address);
  if (!bytes) throw new Error(`bad pubkey ${address}`);
  target.set(bytes, offset);
}

export function buildBondingCurve(options: {
  length: number;
  complete?: boolean;
  creator?: string | null;
  mayhem?: boolean;
  cashback?: boolean;
  holderReward?: boolean;
}): Uint8Array {
  const data = new Uint8Array(options.length);
  data.set(BONDING_CURVE_DISCRIMINATOR, 0);
  writeU64(data, 8, 1_000n);
  writeU64(data, 16, 2_000n);
  writeU64(data, 24, 3_000n);
  writeU64(data, 32, 4_000n);
  writeU64(data, 40, 5_000n);
  data[48] = options.complete ? 1 : 0;
  if (options.length >= 81 && options.creator) {
    writePubkey(data, 49, options.creator);
  }
  if (options.length >= 82) data[81] = options.mayhem ? 1 : 0;
  if (options.length >= 83) data[82] = options.cashback ? 1 : 0;
  if (options.length >= 125) data[124] = options.holderReward ? 1 : 0;
  return data;
}

export function buildSharingConfig(options: {
  mint: string;
  admin: string;
  adminRevoked: boolean;
  shareholders: { address: string; shareBps: number }[];
  status?: number;
  length?: number;
}): Uint8Array {
  const length = options.length ?? 1024;
  const data = new Uint8Array(length);
  data.set(SHARING_CONFIG_DISCRIMINATOR, 0);
  data[8] = 255;
  data[9] = 2;
  data[10] = options.status ?? 1;
  writePubkey(data, 11, options.mint);
  writePubkey(data, 43, options.admin);
  data[75] = options.adminRevoked ? 1 : 0;
  const count = options.shareholders.length;
  data[76] = count & 0xff;
  data[77] = (count >> 8) & 0xff;
  data[78] = (count >> 16) & 0xff;
  data[79] = (count >> 24) & 0xff;
  let offset = 80;
  for (const holder of options.shareholders) {
    writePubkey(data, offset, holder.address);
    data[offset + 32] = holder.shareBps & 0xff;
    data[offset + 33] = (holder.shareBps >> 8) & 0xff;
    offset += 34;
  }
  return data;
}

export function accountValue(
  data: Uint8Array,
  owner: string,
  lamports: number,
) {
  return {
    lamports,
    owner,
    data: [encodeBase64(data), "base64"],
    executable: false,
    space: data.length,
    rentEpoch: 0,
  };
}

export { PUMP_FEES_PROGRAM_ID, PUMP_PROGRAM_ID };
