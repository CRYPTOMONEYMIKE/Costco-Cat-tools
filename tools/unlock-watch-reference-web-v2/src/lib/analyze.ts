import { decodeBase58, encodeBase58, isSolanaPubkey } from "./base58";
import { readPubkey, readU64LE } from "./bytes";
import {
  JUPITER_HOLDERS_URL,
  JUPITER_LOCK_PROGRAM_ID,
  STREAMFLOW_PROGRAM_ID,
  SYSTEM_PROGRAM_ID,
  TOKEN_2022_PROGRAM_ID,
  TOKEN_PROGRAM_ID,
  TOP_HOLDER_LIMIT,
  UNAVAILABLE_HEADLINE,
} from "./constants";
import {
  decodeJupiterLock,
  jupiterNextUnlock,
  jupiterScheduleRecord,
  jupiterUnlockedAt,
  jupiterUpcomingEvents,
} from "./jupiterLock";
import {
  fetchTokenSupply,
  getMultipleAccountsChunked,
  type FetchLike,
  type RpcAccount,
} from "./rpc";
import { inspectSecretInput } from "./secretGuard";
import {
  decodeStreamflow,
  STREAMFLOW_SYSTEM_PDA_CAVEAT,
  streamflowNextUnlock,
  streamflowScheduleRecord,
  streamflowUnlockedAt,
} from "./streamflow";
import type {
  AnalysisResult,
  HolderCoverage,
  VaultFinding,
} from "./types";

export interface AnalyzeProgress {
  label: string;
  done: number;
  total: number;
}

export interface AnalyzeOptions {
  signal: AbortSignal;
  fetchImpl?: FetchLike;
  onProgress?: (progress: AnalyzeProgress) => void;
  nowSec?: number;
}

interface HolderRow {
  address: string;
  amount: number;
}

function isAbort(error: unknown): boolean {
  return (
    (error instanceof DOMException && error.name === "AbortError") ||
    (error instanceof Error && error.name === "AbortError")
  );
}

function unavailable(mint: string, reason: string): AnalysisResult {
  return {
    status: "unavailable",
    mint,
    replay: false,
    reason: reason || UNAVAILABLE_HEADLINE,
  };
}

async function fetchHolders(
  mint: string,
  signal: AbortSignal,
  fetchImpl: FetchLike,
): Promise<HolderRow[]> {
  const response = await fetchImpl(`${JUPITER_HOLDERS_URL}/${mint}`, {
    method: "GET",
    signal,
  });
  if (!response.ok) {
    throw new Error(`Holder list HTTP ${response.status}`);
  }
  const body: unknown = await response.json();
  if (!body || typeof body !== "object" || !("holders" in body)) {
    throw new Error("Holder list was unreadable.");
  }
  const holders = (body as { holders: unknown }).holders;
  if (!Array.isArray(holders)) {
    throw new Error("Holder list was unreadable.");
  }

  const rows: HolderRow[] = [];
  for (const item of holders.slice(0, TOP_HOLDER_LIMIT)) {
    if (!item || typeof item !== "object") continue;
    const address = (item as { address?: unknown }).address;
    const amount = (item as { amount?: unknown }).amount;
    if (typeof address !== "string" || !isSolanaPubkey(address)) continue;
    if (typeof amount !== "number" || !Number.isFinite(amount)) continue;
    rows.push({ address, amount });
  }
  if (rows.length === 0) {
    throw new Error("Holder list was empty.");
  }
  return rows;
}

function tokenAccountAuthority(
  account: RpcAccount,
  mint: string,
): string | null {
  if (
    account.owner !== TOKEN_PROGRAM_ID &&
    account.owner !== TOKEN_2022_PROGRAM_ID
  ) {
    return null;
  }
  if (account.data.length < 72) return null;
  const mintBytes = decodeBase58(mint);
  if (!mintBytes) return null;
  const accountMint = readPubkey(account.data, 0);
  if (encodeBase58(accountMint) !== mint) return null;
  // Amount lives at offset 64; a zero balance is not a vault worth showing.
  const amount = readU64LE(account.data, 64);
  if (amount === 0n) return null;
  return encodeBase58(readPubkey(account.data, 32));
}

function buildJupiterVault(
  address: string,
  rank: number,
  balanceUi: number,
  account: RpcAccount,
  mint: string,
  decimals: number,
  nowSec: number,
): VaultFinding | null {
  const schedule = decodeJupiterLock(account.data);
  if (!schedule || schedule.tokenMint !== mint) {
    return {
      address,
      program: "jupiter-lock",
      programId: JUPITER_LOCK_PROGRAM_ID,
      holderRank: rank,
      balanceUi,
      decoded: false,
      scheduleNote:
        "This holder is owned by Jupiter Lock, but the vesting schedule bytes did not match the known layout.",
      recipient: null,
      cancelable: null,
      cancelled: false,
      totalLockedRaw: null,
      claimedRaw: null,
      stillTimeLockedRaw: null,
      claimableNowRaw: null,
      nextUnlock: null,
      upcomingEvents: [],
      rawSchedule: null,
      escrowTokens: null,
      forensicCaveat: null,
      synthetic: false,
    };
  }

  const unlocked = jupiterUnlockedAt(schedule, nowSec);
  const stillLocked =
    schedule.totalLocked > unlocked ? schedule.totalLocked - unlocked : 0n;
  const claimable =
    unlocked > schedule.totalClaimedAmount
      ? unlocked - schedule.totalClaimedAmount
      : 0n;

  return {
    address,
    program: "jupiter-lock",
    programId: JUPITER_LOCK_PROGRAM_ID,
    holderRank: rank,
    balanceUi,
    decoded: true,
    scheduleNote: schedule.cancelledAt
      ? "This Jupiter Lock vault is marked cancelled."
      : "Jupiter Lock vesting schedule decoded from the escrow account.",
    recipient: schedule.recipient,
    cancelable: schedule.cancelable,
    cancelled: schedule.cancelledAt > 0,
    totalLockedRaw: schedule.totalLocked,
    claimedRaw: schedule.totalClaimedAmount,
    stillTimeLockedRaw: stillLocked,
    claimableNowRaw: claimable,
    nextUnlock: jupiterNextUnlock(schedule, nowSec),
    upcomingEvents: jupiterUpcomingEvents(schedule, nowSec),
    rawSchedule: {
      ...jupiterScheduleRecord(schedule),
      stillTimeLockedUi: (Number(stillLocked) / 10 ** decimals).toString(),
      claimableNowUi: (Number(claimable) / 10 ** decimals).toString(),
    },
    escrowTokens: null,
    forensicCaveat: null,
    synthetic: false,
  };
}

function buildStreamflowVault(
  address: string,
  rank: number,
  balanceUi: number,
  account: RpcAccount,
  mint: string,
  nowSec: number,
): VaultFinding {
  const schedule = decodeStreamflow(account.data);
  if (!schedule || schedule.mint !== mint) {
    return {
      address,
      program: "streamflow",
      programId: STREAMFLOW_PROGRAM_ID,
      holderRank: rank,
      balanceUi,
      decoded: false,
      scheduleNote:
        "Detected Streamflow vesting vault. The account is owned by Streamflow, but the binary layout did not match the schedule fields this app knows how to read.",
      recipient: null,
      cancelable: null,
      cancelled: false,
      totalLockedRaw: null,
      claimedRaw: null,
      stillTimeLockedRaw: null,
      claimableNowRaw: null,
      nextUnlock: null,
      upcomingEvents: [],
      rawSchedule: null,
      escrowTokens: null,
      forensicCaveat:
        "This Streamflow account did not decode, so the escrow_tokens authority could not be checked.",
      synthetic: false,
    };
  }

  const unlocked = streamflowUnlockedAt(schedule, nowSec);
  const stillLocked =
    schedule.depositedAmount > unlocked
      ? schedule.depositedAmount - unlocked
      : 0n;
  const claimable =
    unlocked > schedule.withdrawnAmount
      ? unlocked - schedule.withdrawnAmount
      : 0n;
  const next = streamflowNextUnlock(schedule, nowSec);

  return {
    address,
    program: "streamflow",
    programId: STREAMFLOW_PROGRAM_ID,
    holderRank: rank,
    balanceUi,
    decoded: true,
    scheduleNote: schedule.closed
      ? "Streamflow stream decoded and marked closed."
      : "Streamflow vesting schedule decoded from the stream account.",
    recipient: schedule.recipient,
    cancelable: schedule.cancelableBySender || schedule.cancelableByRecipient,
    cancelled: schedule.canceledAt > 0,
    totalLockedRaw: schedule.depositedAmount,
    claimedRaw: schedule.withdrawnAmount,
    stillTimeLockedRaw: stillLocked,
    claimableNowRaw: claimable,
    nextUnlock: next,
    upcomingEvents: next ? [next] : [],
    rawSchedule: streamflowScheduleRecord(schedule),
    escrowTokens: schedule.escrowTokens,
    forensicCaveat: null,
    synthetic: false,
  };
}

function tokenAccountOwner(account: RpcAccount): string | null {
  if (
    account.owner !== TOKEN_PROGRAM_ID &&
    account.owner !== TOKEN_2022_PROGRAM_ID
  ) {
    return null;
  }
  if (account.data.length < 64) return null;
  return encodeBase58(readPubkey(account.data, 32));
}

async function annotateStreamflowEscrows(
  vaults: VaultFinding[],
  signal: AbortSignal,
  fetchImpl: FetchLike,
): Promise<void> {
  const targets = vaults.filter(
    (vault) => vault.program === "streamflow" && vault.escrowTokens,
  );
  if (targets.length === 0) return;

  let escrowAccounts: Array<RpcAccount | null>;
  try {
    escrowAccounts = await getMultipleAccountsChunked(
      targets.map((vault) => vault.escrowTokens ?? ""),
      signal,
      undefined,
      fetchImpl,
    );
  } catch (error) {
    if (isAbort(error) || signal.aborted) throw error;
    for (const vault of targets) {
      vault.forensicCaveat =
        "Could not confirm whether the Streamflow escrow_tokens authority is the Contract account or a System-owned PDA.";
    }
    return;
  }

  const authorityLookups: Array<{ vault: VaultFinding; authority: string }> = [];
  targets.forEach((vault, index) => {
    const escrow = escrowAccounts[index] ?? null;
    if (!escrow) {
      vault.forensicCaveat =
        "The Streamflow escrow_tokens account had no on-chain account data, so its authority could not be confirmed.";
      return;
    }
    const authority = tokenAccountOwner(escrow);
    if (!authority) {
      vault.forensicCaveat =
        "The Streamflow escrow_tokens account was not a token account, so its authority could not be confirmed.";
      return;
    }
    if (authority === vault.address) return;
    authorityLookups.push({ vault, authority });
  });

  if (authorityLookups.length === 0) return;

  let authorityAccounts: Array<RpcAccount | null>;
  try {
    authorityAccounts = await getMultipleAccountsChunked(
      authorityLookups.map((item) => item.authority),
      signal,
      undefined,
      fetchImpl,
    );
  } catch (error) {
    if (isAbort(error) || signal.aborted) throw error;
    for (const item of authorityLookups) {
      item.vault.forensicCaveat =
        "Could not confirm whether the Streamflow escrow_tokens authority is the Contract account or a System-owned PDA.";
    }
    return;
  }

  authorityLookups.forEach((item, index) => {
    const authorityAccount = authorityAccounts[index] ?? null;
    if (!authorityAccount || authorityAccount.owner === SYSTEM_PROGRAM_ID) {
      item.vault.forensicCaveat = STREAMFLOW_SYSTEM_PDA_CAVEAT;
      return;
    }
    item.vault.forensicCaveat = `Streamflow escrow_tokens authority ${item.authority} is not the Contract account ${item.vault.address}.`;
  });
}

function vaultFromAccount(
  address: string,
  rank: number,
  balanceUi: number,
  account: RpcAccount,
  mint: string,
  decimals: number,
  nowSec: number,
): VaultFinding | null {
  if (account.owner === JUPITER_LOCK_PROGRAM_ID) {
    return buildJupiterVault(
      address,
      rank,
      balanceUi,
      account,
      mint,
      decimals,
      nowSec,
    );
  }
  if (account.owner === STREAMFLOW_PROGRAM_ID) {
    return buildStreamflowVault(address, rank, balanceUi, account, mint, nowSec);
  }
  return null;
}

/**
 * Read-only mint lookup. Secret-looking input returns before any fetch.
 * Invalid mints also return before any fetch.
 */
export async function analyzeMint(
  rawInput: string,
  options: AnalyzeOptions,
): Promise<AnalysisResult> {
  const secret = inspectSecretInput(rawInput);
  if (secret.secret) {
    return {
      status: "blocked",
      message: secret.message ?? "Secret input rejected.",
    };
  }

  const mint = rawInput.trim();
  if (!isSolanaPubkey(mint)) {
    return {
      status: "invalid",
      message:
        "That is not a Solana token mint. Paste the mint address only — a base58 public key, not a wallet secret.",
    };
  }

  const fetchImpl = options.fetchImpl ?? fetch;
  const nowSec = options.nowSec ?? Math.floor(Date.now() / 1000);
  const { signal, onProgress } = options;

  try {
    onProgress?.({ label: "Reading the top holders and token supply", done: 0, total: 1 });

    const [holders, supply] = await Promise.all([
      fetchHolders(mint, signal, fetchImpl),
      fetchTokenSupply(mint, signal, fetchImpl),
    ]);

    onProgress?.({
      label: "Checking who owns each top holder account",
      done: 0,
      total: holders.length,
    });

    const holderAccounts = await getMultipleAccountsChunked(
      holders.map((holder) => holder.address),
      signal,
      (progress) => {
        onProgress?.({
          label: "Checking who owns each top holder account",
          done: progress.checked,
          total: progress.total,
        });
      },
      fetchImpl,
    );

    const vaults: VaultFinding[] = [];
    const followUps: Array<{ rank: number; balanceUi: number; authority: string }> =
      [];
    let accountsMissing = 0;
    let programOwnedHolders = 0;

    holders.forEach((holder, index) => {
      const account = holderAccounts[index] ?? null;
      if (!account) {
        accountsMissing += 1;
        return;
      }
      if (
        account.owner !== SYSTEM_PROGRAM_ID &&
        account.owner !== TOKEN_PROGRAM_ID &&
        account.owner !== TOKEN_2022_PROGRAM_ID
      ) {
        programOwnedHolders += 1;
      }

      const direct = vaultFromAccount(
        holder.address,
        index + 1,
        holder.amount,
        account,
        mint,
        supply.decimals,
        nowSec,
      );
      if (direct) {
        vaults.push(direct);
        return;
      }

      const authority = tokenAccountAuthority(account, mint);
      if (authority) {
        followUps.push({
          rank: index + 1,
          balanceUi: holder.amount,
          authority,
        });
      }
    });

    if (followUps.length > 0) {
      onProgress?.({
        label: "Checking token-account owners for lock vaults",
        done: 0,
        total: followUps.length,
      });
      const authorityAccounts = await getMultipleAccountsChunked(
        followUps.map((item) => item.authority),
        signal,
        (progress) => {
          onProgress?.({
            label: "Checking token-account owners for lock vaults",
            done: progress.checked,
            total: progress.total,
          });
        },
        fetchImpl,
      );

      followUps.forEach((item, index) => {
        const account = authorityAccounts[index] ?? null;
        if (!account) return;
        const vault = vaultFromAccount(
          item.authority,
          item.rank,
          item.balanceUi,
          account,
          mint,
          supply.decimals,
          nowSec,
        );
        if (vault && !vaults.some((existing) => existing.address === vault.address)) {
          vaults.push(vault);
        }
      });
    }

    await annotateStreamflowEscrows(vaults, signal, fetchImpl);

    vaults.sort((a, b) => {
      const aTime = a.nextUnlock?.timestamp ?? Number.MAX_SAFE_INTEGER;
      const bTime = b.nextUnlock?.timestamp ?? Number.MAX_SAFE_INTEGER;
      if (aTime !== bTime) return aTime - bTime;
      return b.balanceUi - a.balanceUi;
    });

    const coverage: HolderCoverage = {
      holdersReturned: holders.length,
      holdersChecked: holders.length - accountsMissing,
      accountsMissing,
      programOwnedHolders,
      supplyRaw: supply.amountRaw.toString(),
      supplyUi: supply.uiAmount,
      decimals: supply.decimals,
      supplySource: supply.source,
      holdersSource: `${JUPITER_HOLDERS_URL}/${mint}`,
    };

    onProgress?.({
      label: "Finished checking the top holders",
      done: holders.length,
      total: holders.length,
    });

    return {
      status: "success",
      mint,
      replay: false,
      replayLabel: null,
      vaults,
      coverage,
      checkedAt: nowSec,
    };
  } catch (error) {
    if (isAbort(error) || signal.aborted) throw error;
    const reason =
      error instanceof Error ? error.message : "The public lookup failed.";
    return unavailable(mint, reason);
  }
}

