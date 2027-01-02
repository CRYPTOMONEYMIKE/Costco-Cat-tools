import { sha256 } from "@noble/hashes/sha2.js";
import { ed25519 } from "@noble/curves/ed25519.js";
import { decodePublicKey, encodeBase58 } from "./base58";
import { concatBytes } from "./bytes";
import {
  BONDING_CURVE_SEED,
  CREATOR_VAULT_SEED,
  PUMP_FEES_PROGRAM_ID,
  PUMP_PROGRAM_ID,
  SHARING_CONFIG_SEED,
} from "./constants";

const PDA_MARKER = new TextEncoder().encode("ProgramDerivedAddress");

export type PdaResult = {
  address: string;
  bump: number;
};

function isOnCurve(bytes: Uint8Array): boolean {
  try {
    ed25519.Point.fromBytes(bytes, false);
    return true;
  } catch {
    return false;
  }
}

export function createProgramAddress(
  seeds: Uint8Array[],
  programId: string,
): string | null {
  const programBytes = decodePublicKey(programId);
  if (!programBytes) {
    throw new Error("Program id is not a 32-byte public key.");
  }
  for (const seed of seeds) {
    if (seed.length > 32) {
      throw new Error("PDA seed is longer than 32 bytes.");
    }
  }

  const hash = sha256(concatBytes([...seeds, programBytes, PDA_MARKER]));
  if (isOnCurve(hash)) return null;
  return encodeBase58(hash);
}

export function findProgramAddress(
  seeds: Uint8Array[],
  programId: string,
): PdaResult {
  for (let bump = 255; bump >= 0; bump -= 1) {
    const address = createProgramAddress([...seeds, Uint8Array.of(bump)], programId);
    if (address) return { address, bump };
  }
  throw new Error("Could not derive a program address.");
}

function seedBytes(seed: string): Uint8Array {
  return new TextEncoder().encode(seed);
}

function requireKey(value: string, label: string): Uint8Array {
  const bytes = decodePublicKey(value);
  if (!bytes) {
    throw new Error(`${label} is not a 32-byte public key.`);
  }
  return bytes;
}

export function bondingCurvePda(mint: string): PdaResult {
  return findProgramAddress(
    [seedBytes(BONDING_CURVE_SEED), requireKey(mint, "Mint")],
    PUMP_PROGRAM_ID,
  );
}

export function creatorVaultPda(creator: string): PdaResult {
  return findProgramAddress(
    [seedBytes(CREATOR_VAULT_SEED), requireKey(creator, "Creator")],
    PUMP_PROGRAM_ID,
  );
}

export function sharingConfigPda(mint: string): PdaResult {
  return findProgramAddress(
    [seedBytes(SHARING_CONFIG_SEED), requireKey(mint, "Mint")],
    PUMP_FEES_PROGRAM_ID,
  );
}
