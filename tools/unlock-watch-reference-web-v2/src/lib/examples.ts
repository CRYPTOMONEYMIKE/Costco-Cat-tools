import { JUP_MINT } from "./constants";
import type { AnalysisSuccess, VaultFinding } from "./types";

export { JUP_MINT };

const EXAMPLE_CLIFF = Math.floor(Date.UTC(2027, 2, 15, 16, 0, 0) / 1000);
const EXAMPLE_PERIOD = Math.floor(Date.UTC(2027, 3, 15, 16, 0, 0) / 1000);

function exampleVault(
  partial: Omit<
    VaultFinding,
    "synthetic" | "programId" | "escrowTokens" | "forensicCaveat"
  > & {
    programId?: string;
    escrowTokens?: string | null;
    forensicCaveat?: string | null;
  },
): VaultFinding {
  return {
    escrowTokens: null,
    forensicCaveat: null,
    ...partial,
    programId:
      partial.programId ??
      (partial.program === "jupiter-lock"
        ? "EXAMPLE-JUPITER-LOCK-PROGRAM"
        : "EXAMPLE-STREAMFLOW-PROGRAM"),
    synthetic: true,
  };
}

export function upcomingCliffReplay(): AnalysisSuccess {
  const cliffAmount = 80_000_000n * 1_000_000n;
  const periodAmount = 10_000_000n * 1_000_000n;

  return {
    status: "success",
    mint: "EXAMPLE-MINT-NOT-A-REAL-ADDRESS",
    replay: true,
    replayLabel: "Example / Replay Data",
    checkedAt: Math.floor(Date.now() / 1000),
    coverage: {
      holdersReturned: 100,
      holdersChecked: 100,
      accountsMissing: 0,
      programOwnedHolders: 2,
      supplyRaw: "1000000000000000",
      supplyUi: 1_000_000_000,
      decimals: 6,
      supplySource: "Example / Replay Data",
      holdersSource: "Example / Replay Data",
    },
    vaults: [
      exampleVault({
        address: "EXAMPLE-CLIFF-VAULT-NOT-REAL",
        program: "jupiter-lock",
        holderRank: 3,
        balanceUi: 120_000_000,
        decoded: true,
        scheduleNote:
          "Example replay of a Jupiter Lock cliff. These IDs are labels, not on-chain addresses.",
        recipient: "EXAMPLE-TEAM-RECIPIENT",
        cancelable: false,
        cancelled: false,
        totalLockedRaw: cliffAmount + periodAmount * 4n,
        claimedRaw: 0n,
        stillTimeLockedRaw: cliffAmount + periodAmount * 4n,
        claimableNowRaw: 0n,
        nextUnlock: {
          timestamp: EXAMPLE_CLIFF,
          amountRaw: cliffAmount,
          kind: "cliff",
        },
        upcomingEvents: [
          { timestamp: EXAMPLE_CLIFF, amountRaw: cliffAmount, kind: "cliff" },
          { timestamp: EXAMPLE_PERIOD, amountRaw: periodAmount, kind: "period" },
        ],
        rawSchedule: {
          cliffTime: String(EXAMPLE_CLIFF),
          frequencySeconds: String(30 * 24 * 60 * 60),
          cliffUnlockAmount: cliffAmount.toString(),
          amountPerPeriod: periodAmount.toString(),
          numberOfPeriod: "4",
          totalClaimedAmount: "0",
          cancelable: "no",
        },
      }),
      exampleVault({
        address: "EXAMPLE-STREAM-VAULT-NOT-REAL",
        program: "streamflow",
        holderRank: 8,
        balanceUi: 25_000_000,
        decoded: true,
        scheduleNote:
          "Example replay of a Streamflow vest. These IDs are labels, not on-chain addresses.",
        recipient: "EXAMPLE-INVESTOR-RECIPIENT",
        cancelable: true,
        cancelled: false,
        totalLockedRaw: 25_000_000n * 1_000_000n,
        claimedRaw: 0n,
        stillTimeLockedRaw: 25_000_000n * 1_000_000n,
        claimableNowRaw: 0n,
        nextUnlock: {
          timestamp: EXAMPLE_PERIOD,
          amountRaw: 5_000_000n * 1_000_000n,
          kind: "stream",
        },
        upcomingEvents: [
          {
            timestamp: EXAMPLE_PERIOD,
            amountRaw: 5_000_000n * 1_000_000n,
            kind: "stream",
          },
        ],
        rawSchedule: {
          cliff: String(EXAMPLE_PERIOD),
          cliffAmount: (5_000_000n * 1_000_000n).toString(),
          depositedAmount: (25_000_000n * 1_000_000n).toString(),
          withdrawnAmount: "0",
        },
      }),
    ],
  };
}

export function noLocksReplay(): AnalysisSuccess {
  return {
    status: "success",
    mint: "EXAMPLE-CLEAR-MINT-NOT-REAL",
    replay: true,
    replayLabel: "Example / Replay Data",
    checkedAt: Math.floor(Date.now() / 1000),
    coverage: {
      holdersReturned: 100,
      holdersChecked: 100,
      accountsMissing: 0,
      programOwnedHolders: 4,
      supplyRaw: "500000000000000",
      supplyUi: 500_000_000,
      decimals: 6,
      supplySource: "Example / Replay Data",
      holdersSource: "Example / Replay Data",
    },
    vaults: [],
  };
}

