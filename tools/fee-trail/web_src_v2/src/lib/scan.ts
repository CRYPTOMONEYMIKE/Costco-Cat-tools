import {
  NOT_PUMP_MESSAGE,
  PUMP_FEES_PROGRAM_ID,
  PUMP_PROGRAM_ID,
  RPC_ERROR_MESSAGE,
} from "./constants";
import { decodeBondingCurve, decodeSharingConfig } from "./decode";
import type { BondingCurveAccount, SharingConfigAccount } from "./decode";
import { fetchTokenMarket } from "./market";
import type { TokenMarket } from "./market";
import { bondingCurvePda, creatorVaultPda, sharingConfigPda } from "./pda";
import { getAccountInfo, getMinimumBalanceForRentExemption } from "./rpc";
import { guardUserInput } from "./secretGuard";

export type Recipient = {
  address: string;
  shareBps: number;
};

export type FeeReport = {
  demo: boolean;
  demoId: string | null;
  mint: string;
  tokenName: string | null;
  tokenSymbol: string | null;
  priceUsd: number | null;
  solPriceUsd: number | null;
  bondingCurvePda: string;
  bondingCurveBump: number;
  accountByteLength: number;
  layout: BondingCurveAccount["layout"];
  complete: boolean;
  creator: string | null;
  creatorVaultPda: string | null;
  creatorVaultBump: number | null;
  sharingConfigPda: string;
  sharingConfigBump: number;
  sharingConfigByteLength: number | null;
  feeMode: "single" | "sharing" | "unknown-creator" | "holder-rewards";
  recipients: Recipient[];
  admin: string | null;
  adminRevoked: boolean | null;
  sharingStatus: SharingConfigAccount["status"] | null;
  vaultLamports: number | null;
  vaultRentLamports: number | null;
  unclaimedLamports: number | null;
  unclaimedSol: number | null;
  unclaimedUsd: number | null;
  curveCreatorFeeLamports: number | null;
  flags: {
    isMayhemMode: boolean | null;
    isCashbackCoin: boolean | null;
    isHolderReward: boolean | null;
    canEditCreatorFee: boolean | null;
    creatorFeeBps: string | null;
    quoteMint: string | null;
  };
  curve: BondingCurveAccount | null;
};

export type ScanOutcome =
  | { status: "secret"; message: string }
  | { status: "invalid"; message: string }
  | { status: "not_pump"; mint: string; message: string }
  | { status: "rpc_error"; message: string }
  | { status: "ok"; report: FeeReport };

function isAbort(error: unknown): boolean {
  return (
    (error instanceof DOMException && error.name === "AbortError") ||
    (error instanceof Error && error.name === "AbortError")
  );
}

function usdValue(lamports: number | null, solPriceUsd: number | null): number | null {
  if (lamports === null || solPriceUsd === null) return null;
  return (lamports / 1_000_000_000) * solPriceUsd;
}

export async function scanMint(
  mint: string,
  signal?: AbortSignal,
): Promise<ScanOutcome> {
  try {
    const curvePda = bondingCurvePda(mint);
    const sharingPda = sharingConfigPda(mint);
    const curveAccount = await getAccountInfo(curvePda.address, signal);

    if (!curveAccount) {
      return { status: "not_pump", mint, message: NOT_PUMP_MESSAGE };
    }

    const curve = decodeBondingCurve(curveAccount.data);
    if (!curve || curveAccount.owner !== PUMP_PROGRAM_ID) {
      return { status: "not_pump", mint, message: NOT_PUMP_MESSAGE };
    }

    let market: TokenMarket = {
      name: null,
      symbol: null,
      priceUsd: null,
      priceNative: null,
      solPriceUsd: null,
    };
    try {
      market = await fetchTokenMarket(mint, signal);
    } catch (error) {
      if (isAbort(error) || signal?.aborted) throw error;
    }

    const base = {
      demo: false,
      demoId: null,
      mint,
      tokenName: market.name,
      tokenSymbol: market.symbol,
      priceUsd: market.priceUsd,
      solPriceUsd: market.solPriceUsd,
      bondingCurvePda: curvePda.address,
      bondingCurveBump: curvePda.bump,
      accountByteLength: curve.byteLength,
      layout: curve.layout,
      complete: curve.complete,
      sharingConfigPda: sharingPda.address,
      sharingConfigBump: sharingPda.bump,
      flags: {
        isMayhemMode: curve.isMayhemMode,
        isCashbackCoin: curve.isCashbackCoin,
        isHolderReward: curve.isHolderReward,
        canEditCreatorFee: curve.canEditCreatorFee,
        creatorFeeBps:
          curve.creatorFeeBps === null ? null : curve.creatorFeeBps.toString(),
        quoteMint: curve.quoteMint,
      },
      curve,
    };

    if (!curve.creator) {
      return {
        status: "ok",
        report: {
          ...base,
          creator: null,
          creatorVaultPda: null,
          creatorVaultBump: null,
          sharingConfigByteLength: null,
          feeMode: "unknown-creator",
          recipients: [],
          admin: null,
          adminRevoked: null,
          sharingStatus: null,
          vaultLamports: null,
          vaultRentLamports: null,
          unclaimedLamports: null,
          unclaimedSol: null,
          unclaimedUsd: null,
          curveCreatorFeeLamports:
            curve.creatorFeeLamports === null
              ? null
              : Number(curve.creatorFeeLamports),
        },
      };
    }

    const creatorIsSharingPda = curve.creator === sharingPda.address;

    if (creatorIsSharingPda) {
      const sharingAccount = await getAccountInfo(sharingPda.address, signal);
      if (
        !sharingAccount ||
        sharingAccount.owner !== PUMP_FEES_PROGRAM_ID
      ) {
        return { status: "rpc_error", message: RPC_ERROR_MESSAGE };
      }
      const sharing = decodeSharingConfig(sharingAccount.data);
      if (!sharing || sharing.mint !== mint) {
        return { status: "rpc_error", message: RPC_ERROR_MESSAGE };
      }

      const vault = await readCreatorVault(curve.creator, signal);
      return {
        status: "ok",
        report: {
          ...base,
          creator: curve.creator,
          creatorVaultPda: vault.pda,
          creatorVaultBump: vault.bump,
          sharingConfigByteLength: sharing.byteLength,
          feeMode: "sharing",
          recipients: sharing.shareholders.map((holder) => ({
            address: holder.address,
            shareBps: holder.shareBps,
          })),
          admin: sharing.admin,
          adminRevoked: sharing.adminRevoked,
          sharingStatus: sharing.status,
          vaultLamports: vault.lamports,
          vaultRentLamports: vault.rent,
          unclaimedLamports: vault.unclaimed,
          unclaimedSol:
            vault.unclaimed === null ? null : vault.unclaimed / 1_000_000_000,
          unclaimedUsd: usdValue(vault.unclaimed, market.solPriceUsd),
          curveCreatorFeeLamports:
            curve.creatorFeeLamports === null
              ? null
              : Number(curve.creatorFeeLamports),
        },
      };
    }

    const vault = await readCreatorVault(curve.creator, signal);
    const holderRewards = curve.isHolderReward === true;
    return {
      status: "ok",
      report: {
        ...base,
        creator: curve.creator,
        creatorVaultPda: vault.pda,
        creatorVaultBump: vault.bump,
        sharingConfigByteLength: null,
        feeMode: holderRewards ? "holder-rewards" : "single",
        recipients: [{ address: curve.creator, shareBps: 10_000 }],
        admin: null,
        adminRevoked: null,
        sharingStatus: null,
        vaultLamports: vault.lamports,
        vaultRentLamports: vault.rent,
        unclaimedLamports: vault.unclaimed,
        unclaimedSol:
          vault.unclaimed === null ? null : vault.unclaimed / 1_000_000_000,
        unclaimedUsd: usdValue(vault.unclaimed, market.solPriceUsd),
        curveCreatorFeeLamports:
          curve.creatorFeeLamports === null
            ? null
            : Number(curve.creatorFeeLamports),
      },
    };
  } catch (error) {
    if (isAbort(error) || signal?.aborted) {
      throw error;
    }
    return { status: "rpc_error", message: RPC_ERROR_MESSAGE };
  }
}

async function readCreatorVault(
  creator: string,
  signal?: AbortSignal,
): Promise<{
  pda: string;
  bump: number;
  lamports: number | null;
  rent: number | null;
  unclaimed: number | null;
}> {
  const vaultPda = creatorVaultPda(creator);
  const account = await getAccountInfo(vaultPda.address, signal);
  if (!account) {
    return {
      pda: vaultPda.address,
      bump: vaultPda.bump,
      lamports: 0,
      rent: 0,
      unclaimed: 0,
    };
  }
  const rent = await getMinimumBalanceForRentExemption(account.space, signal);
  const unclaimed = Math.max(0, account.lamports - rent);
  return {
    pda: vaultPda.address,
    bump: vaultPda.bump,
    lamports: account.lamports,
    rent,
    unclaimed,
  };
}

export async function scanUserInput(
  raw: string,
  signal?: AbortSignal,
): Promise<ScanOutcome> {
  const guarded = guardUserInput(raw);
  if (!guarded.ok) {
    return { status: guarded.kind, message: guarded.message };
  }
  return scanMint(guarded.mint, signal);
}
