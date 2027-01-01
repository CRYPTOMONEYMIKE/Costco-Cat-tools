import { encodeBase58 } from "./base58";
import {
  bytesEqual,
  readBool,
  readPubkeyBytes,
  readU16LE,
  readU32LE,
  readU64LE,
  readU8,
} from "./bytes";
import {
  BONDING_CURVE_DISCRIMINATOR,
  DEFAULT_PUBKEY,
  SHARING_CONFIG_DISCRIMINATOR,
} from "./constants";

export type BondingCurveLayout =
  | "classic-49"
  | "classic-81"
  | "extended"
  | "v166"
  | "v206"
  | "unknown";

export type BondingCurveAccount = {
  byteLength: number;
  layout: BondingCurveLayout;
  virtualTokenReserves: bigint;
  virtualQuoteReserves: bigint;
  realTokenReserves: bigint;
  realQuoteReserves: bigint;
  tokenTotalSupply: bigint;
  complete: boolean;
  creator: string | null;
  isMayhemMode: boolean | null;
  isCashbackCoin: boolean | null;
  quoteMint: string | null;
  creatorFeeBps: bigint | null;
  canEditCreatorFee: boolean | null;
  isHolderReward: boolean | null;
  creatorFeeLamports: bigint | null;
  protocolFeesLamports: bigint | null;
  createdAtSlot: bigint | null;
  taxExemptCreator: string | null;
};

export type Shareholder = {
  address: string;
  shareBps: number;
};

export type SharingConfigAccount = {
  byteLength: number;
  bump: number;
  version: number;
  status: "paused" | "active" | "unknown";
  mint: string;
  admin: string;
  adminRevoked: boolean;
  shareholders: Shareholder[];
};

function layoutForLength(length: number): BondingCurveLayout {
  if (length === 49) return "classic-49";
  if (length === 81) return "classic-81";
  if (length === 166) return "v166";
  if (length >= 206) return "v206";
  if (length > 81) return "extended";
  return "unknown";
}

function pubkeyAt(data: Uint8Array, offset: number): string | null {
  const bytes = readPubkeyBytes(data, offset);
  if (!bytes) return null;
  return encodeBase58(bytes);
}

export function decodeBondingCurve(data: Uint8Array): BondingCurveAccount | null {
  if (data.length < 49) return null;
  if (!bytesEqual(data.slice(0, 8), BONDING_CURVE_DISCRIMINATOR)) return null;

  const virtualTokenReserves = readU64LE(data, 8);
  const virtualQuoteReserves = readU64LE(data, 16);
  const realTokenReserves = readU64LE(data, 24);
  const realQuoteReserves = readU64LE(data, 32);
  const tokenTotalSupply = readU64LE(data, 40);
  const complete = readBool(data, 48);
  if (
    virtualTokenReserves === null ||
    virtualQuoteReserves === null ||
    realTokenReserves === null ||
    realQuoteReserves === null ||
    tokenTotalSupply === null ||
    complete === null
  ) {
    return null;
  }

  const creator = data.length >= 81 ? pubkeyAt(data, 49) : null;
  const isMayhemMode = data.length >= 82 ? readBool(data, 81) : null;
  const isCashbackCoin = data.length >= 83 ? readBool(data, 82) : null;
  const quoteMint = data.length >= 115 ? pubkeyAt(data, 83) : null;
  const creatorFeeBps = data.length >= 124 ? readU64LE(data, 115) : null;
  const canEditCreatorFee = data.length >= 124 ? readBool(data, 123) : null;
  const isHolderReward = data.length >= 125 ? readBool(data, 124) : null;
  const creatorFeeLamports = data.length >= 141 ? readU64LE(data, 125) : null;
  const protocolFeesLamports = data.length >= 141 ? readU64LE(data, 133) : null;
  const createdAtSlot = data.length >= 206 ? readU64LE(data, 166) : null;
  const taxExemptCreator = data.length >= 206 ? pubkeyAt(data, 174) : null;

  return {
    byteLength: data.length,
    layout: layoutForLength(data.length),
    virtualTokenReserves,
    virtualQuoteReserves,
    realTokenReserves,
    realQuoteReserves,
    tokenTotalSupply,
    complete,
    creator: creator === DEFAULT_PUBKEY ? null : creator,
    isMayhemMode,
    isCashbackCoin,
    quoteMint: quoteMint === DEFAULT_PUBKEY ? null : quoteMint,
    creatorFeeBps,
    canEditCreatorFee,
    isHolderReward,
    creatorFeeLamports,
    protocolFeesLamports,
    createdAtSlot,
    taxExemptCreator:
      taxExemptCreator === DEFAULT_PUBKEY ? null : taxExemptCreator,
  };
}

export function decodeSharingConfig(data: Uint8Array): SharingConfigAccount | null {
  if (data.length < 80) return null;
  if (!bytesEqual(data.slice(0, 8), SHARING_CONFIG_DISCRIMINATOR)) return null;

  const bump = readU8(data, 8);
  const version = readU8(data, 9);
  const statusByte = readU8(data, 10);
  const mint = pubkeyAt(data, 11);
  const admin = pubkeyAt(data, 43);
  const adminRevoked = readBool(data, 75);
  const count = readU32LE(data, 76);
  if (
    bump === null ||
    version === null ||
    statusByte === null ||
    mint === null ||
    admin === null ||
    adminRevoked === null ||
    count === null
  ) {
    return null;
  }
  if (count > 32) return null;

  const shareholders: Shareholder[] = [];
  let offset = 80;
  for (let i = 0; i < count; i += 1) {
    const address = pubkeyAt(data, offset);
    const shareBps = readU16LE(data, offset + 32);
    if (address === null || shareBps === null) return null;
    shareholders.push({ address, shareBps });
    offset += 34;
  }

  let status: SharingConfigAccount["status"] = "unknown";
  if (statusByte === 0) status = "paused";
  if (statusByte === 1) status = "active";

  return {
    byteLength: data.length,
    bump,
    version,
    status,
    mint,
    admin,
    adminRevoked,
    shareholders,
  };
}
