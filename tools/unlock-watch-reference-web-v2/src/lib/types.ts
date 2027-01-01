export type VaultProgram = "jupiter-lock" | "streamflow";

export interface UnlockEvent {
  timestamp: number;
  amountRaw: bigint;
  kind: "cliff" | "period" | "stream";
}

export interface JupiterLockSchedule {
  recipient: string;
  tokenMint: string;
  creator: string;
  cancelMode: number;
  cancelable: boolean;
  cliffTime: number;
  frequency: number;
  cliffUnlockAmount: bigint;
  amountPerPeriod: bigint;
  numberOfPeriod: bigint;
  totalClaimedAmount: bigint;
  vestingStartTime: number;
  cancelledAt: number;
  totalLocked: bigint;
}

export interface StreamflowSchedule {
  mint: string;
  recipient: string;
  escrowTokens: string;
  start: number;
  end: number;
  cliff: number;
  cliffAmount: bigint;
  period: number;
  amountPerPeriod: bigint;
  depositedAmount: bigint;
  withdrawnAmount: bigint;
  canceledAt: number;
  closed: boolean;
  cancelableBySender: boolean;
  cancelableByRecipient: boolean;
}

export interface VaultFinding {
  address: string;
  program: VaultProgram;
  programId: string;
  holderRank: number;
  balanceUi: number;
  decoded: boolean;
  scheduleNote: string;
  recipient: string | null;
  cancelable: boolean | null;
  cancelled: boolean;
  totalLockedRaw: bigint | null;
  claimedRaw: bigint | null;
  stillTimeLockedRaw: bigint | null;
  claimableNowRaw: bigint | null;
  nextUnlock: UnlockEvent | null;
  upcomingEvents: UnlockEvent[];
  rawSchedule: Record<string, string> | null;
  escrowTokens: string | null;
  forensicCaveat: string | null;
  synthetic: boolean;
}

export interface HolderCoverage {
  holdersReturned: number;
  holdersChecked: number;
  accountsMissing: number;
  programOwnedHolders: number;
  supplyRaw: string;
  supplyUi: number;
  decimals: number;
  supplySource: string;
  holdersSource: string;
}

export interface AnalysisSuccess {
  status: "success";
  mint: string;
  replay: boolean;
  replayLabel: string | null;
  vaults: VaultFinding[];
  coverage: HolderCoverage;
  checkedAt: number;
}

export interface AnalysisUnavailable {
  status: "unavailable";
  mint: string;
  replay: boolean;
  reason: string;
}

export interface AnalysisBlocked {
  status: "blocked";
  message: string;
}

export interface AnalysisInvalid {
  status: "invalid";
  message: string;
}

export type AnalysisResult =
  | AnalysisSuccess
  | AnalysisUnavailable
  | AnalysisBlocked
  | AnalysisInvalid;

export interface VerdictModel {
  tone: "locks" | "clear" | "unavailable" | "blocked" | "invalid";
  headline: string;
  paragraphs: string[];
  nextUnlockLabel: string | null;
}

