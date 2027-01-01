import { encodeBase58 } from "./base58";
import { ratioFromLamports, readU64LE } from "./bytes";

/** Verified live against JitoSOL, bSOL, and jupSOL stake pool accounts. */
export const STAKE_POOL_OFFSETS = {
  accountType: 0,
  poolMint: 162,
  tokenProgramId: 226,
  totalLamports: 258,
  poolTokenSupply: 266,
  lastUpdateEpoch: 274,
} as const;

export const STAKE_POOL_ACCOUNT_TYPE = 1;
export const MIN_STAKE_POOL_LEN = 282;

export const STAKE_POOL_PROGRAMS = [
  "SPoo1Ku8WFXoNDMHPsrGSTSG1Y47rzgn41SLUNakuHy",
  "SPMBzsVUuoHA4Jm6KunbsotaahvVikZs1JyTW6iJvbn",
  "SP12tWFxD9oJsVWNavTTBZvMbA6gkAmxtVgxdqvyvhY",
] as const;

export type FeeRate = {
  numerator: bigint;
  denominator: bigint;
};

export type StakePoolDecoded = {
  accountType: number;
  poolMint: string;
  tokenProgramId: string;
  totalLamports: bigint;
  poolTokenSupply: bigint;
  lastUpdateEpoch: bigint;
  fairSolPerLst: number;
  stakeWithdrawalFee: FeeRate | null;
  solWithdrawalFee: FeeRate | null;
  epochFee: FeeRate | null;
};

function readPubkey(data: Uint8Array, offset: number): string {
  if (offset + 32 > data.length) {
    throw new Error(`Account data is too short to read a pubkey at byte ${offset}.`);
  }
  return encodeBase58(data.subarray(offset, offset + 32));
}

function readFee(data: Uint8Array, offset: number): { fee: FeeRate; next: number } {
  return {
    fee: {
      denominator: readU64LE(data, offset),
      numerator: readU64LE(data, offset + 8),
    },
    next: offset + 16,
  };
}

function skipFutureFee(data: Uint8Array, offset: number): number {
  if (offset >= data.length) throw new Error("Account data ended while reading a future fee.");
  const tag = data[offset]!;
  if (tag === 0) return offset + 1;
  if (tag === 1 || tag === 2) return offset + 1 + 16;
  throw new Error(`Unexpected FutureEpoch tag ${tag}.`);
}

function skipOptionPubkey(data: Uint8Array, offset: number): number {
  if (offset >= data.length) throw new Error("Account data ended while reading an optional pubkey.");
  const tag = data[offset]!;
  if (tag === 0) return offset + 1;
  if (tag === 1) return offset + 1 + 32;
  throw new Error(`Unexpected Option tag ${tag}.`);
}

function decodeOptionalFees(data: Uint8Array): Pick<
  StakePoolDecoded,
  "stakeWithdrawalFee" | "solWithdrawalFee" | "epochFee"
> {
  try {
    let offset = 282; // after last_update_epoch
    offset += 48; // Lockup
    const epochFee = readFee(data, offset);
    offset = skipFutureFee(data, epochFee.next);
    offset = skipOptionPubkey(data, offset);
    offset = skipOptionPubkey(data, offset);
    offset = readFee(data, offset).next; // stake deposit fee
    const stakeWithdrawalFee = readFee(data, offset);
    offset = skipFutureFee(data, stakeWithdrawalFee.next);
    offset += 1; // stake referral fee
    offset = skipOptionPubkey(data, offset);
    offset = readFee(data, offset).next; // SOL deposit fee
    offset += 1; // SOL referral fee
    offset = skipOptionPubkey(data, offset);
    const solWithdrawalFee = readFee(data, offset);
    return {
      epochFee: epochFee.fee,
      stakeWithdrawalFee: stakeWithdrawalFee.fee,
      solWithdrawalFee: solWithdrawalFee.fee,
    };
  } catch {
    return {
      epochFee: null,
      stakeWithdrawalFee: null,
      solWithdrawalFee: null,
    };
  }
}

export function decodeStakePool(data: Uint8Array): StakePoolDecoded {
  if (data.length < MIN_STAKE_POOL_LEN) {
    throw new Error("This account is too small to be an SPL Stake Pool.");
  }
  const accountType = data[STAKE_POOL_OFFSETS.accountType]!;
  if (accountType !== STAKE_POOL_ACCOUNT_TYPE) {
    throw new Error("This account is not an initialized SPL Stake Pool.");
  }

  const totalLamports = readU64LE(data, STAKE_POOL_OFFSETS.totalLamports);
  const poolTokenSupply = readU64LE(data, STAKE_POOL_OFFSETS.poolTokenSupply);
  const lastUpdateEpoch = readU64LE(data, STAKE_POOL_OFFSETS.lastUpdateEpoch);
  const fees = decodeOptionalFees(data);

  return {
    accountType,
    poolMint: readPubkey(data, STAKE_POOL_OFFSETS.poolMint),
    tokenProgramId: readPubkey(data, STAKE_POOL_OFFSETS.tokenProgramId),
    totalLamports,
    poolTokenSupply,
    lastUpdateEpoch,
    fairSolPerLst: ratioFromLamports(totalLamports, poolTokenSupply),
    ...fees,
  };
}

export function feeFraction(fee: FeeRate | null): number | null {
  if (!fee) return null;
  if (fee.denominator === 0n) return 0;
  const scale = 1_000_000_000_000n;
  return Number((fee.numerator * scale) / fee.denominator) / 1e12;
}

export function isStakePoolProgram(owner: string): boolean {
  return (STAKE_POOL_PROGRAMS as readonly string[]).includes(owner);
}


