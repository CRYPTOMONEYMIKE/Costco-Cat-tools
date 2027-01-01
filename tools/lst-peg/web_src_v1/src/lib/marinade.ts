import { encodeBase58 } from "./base58";
import { readU64LE } from "./bytes";

/**
 * Live-verified Marinade State layout on 2026-12-23:
 * - 8-byte Anchor discriminator
 * - msol_mint at byte 8
 * - available_reserve_balance at byte 496
 * - msol_supply at byte 504
 * - msol_price at byte 512 (u64, divide by 2^32)
 *
 * Older docs listed msol_price at byte 496. The live account no longer matches
 * that offset, so this app uses the verified 512 layout.
 */
export const MARINADE_PROGRAM = "MarBmsSgKXdrN1egZf5sqe1TMai9K1rChYNDJgjq7aD";
export const MARINADE_STATE = "8szGkuLTAux9XMgZ2vtY39jVSowEcpBfFfD8hXSEqdGC";
export const MSOL_MINT = "mSoLzYCxHdYgdzU16g5QSh3i5K3z3KZK7ytfqcJm7So";
export const MARINADE_PRICE_DENOMINATOR = 1n << 32n;

export const MARINADE_OFFSETS = {
  discriminator: 0,
  msolMint: 8,
  availableReserveBalance: 496,
  msolSupply: 504,
  msolPrice: 512,
} as const;

export type MarinadeDecoded = {
  msolMint: string;
  availableReserveBalance: bigint;
  msolSupply: bigint;
  msolPriceRaw: bigint;
  fairSolPerLst: number;
};

export function decodeMarinadeState(data: Uint8Array): MarinadeDecoded {
  if (data.length < MARINADE_OFFSETS.msolPrice + 8) {
    throw new Error("Marinade state account is too short to decode.");
  }
  const msolMint = encodeBase58(data.subarray(MARINADE_OFFSETS.msolMint, MARINADE_OFFSETS.msolMint + 32));
  if (msolMint !== MSOL_MINT) {
    throw new Error("Marinade state msol_mint does not match the known mSOL mint.");
  }
  const msolPriceRaw = readU64LE(data, MARINADE_OFFSETS.msolPrice);
  const scale = 1_000_000_000_000n;
  const fairSolPerLst = Number((msolPriceRaw * scale) / MARINADE_PRICE_DENOMINATOR) / 1e12;
  if (!(fairSolPerLst > 0.5 && fairSolPerLst < 5)) {
    throw new Error("Decoded Marinade msol_price is outside a believable range.");
  }
  return {
    msolMint,
    availableReserveBalance: readU64LE(data, MARINADE_OFFSETS.availableReserveBalance),
    msolSupply: readU64LE(data, MARINADE_OFFSETS.msolSupply),
    msolPriceRaw,
    fairSolPerLst,
  };
}


