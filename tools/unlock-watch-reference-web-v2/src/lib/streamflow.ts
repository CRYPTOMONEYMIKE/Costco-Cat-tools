import { encodeBase58 } from "./base58";
import {
  bytesEqual,
  normalizeUnixSeconds,
  readPubkey,
  readU64LE,
} from "./bytes";
import type { StreamflowSchedule, UnlockEvent } from "./types";

/** Anchor discriminator for a Streamflow linear stream account. */
export const STREAM_DISCRIMINATOR = Uint8Array.from([
  172, 138, 115, 242, 121, 67, 183, 26,
]);

export const STREAM_MIN_DECODE_LEN = 672;

export const STREAMFLOW_SYSTEM_PDA_CAVEAT =
  "Streamflow escrow_tokens authority is a System-owned PDA rather than the Contract account directly. A top-100 holder scan can miss this vault when only that PDA appears as the holder.";

const OFFSET = {
  withdrawnAmount: 17,
  canceledAt: 25,
  end: 33,
  recipient: 113,
  mint: 177,
  escrowTokens: 209,
  start: 409,
  depositedAmount: 417,
  period: 425,
  amountPerPeriod: 433,
  cliff: 441,
  cliffAmount: 449,
  cancelableBySender: 457,
  cancelableByRecipient: 458,
  closed: 671,
} as const;

export function decodeStreamflow(data: Uint8Array): StreamflowSchedule | null {
  if (data.length < STREAM_MIN_DECODE_LEN) return null;
  if (!bytesEqual(data.slice(0, 8), STREAM_DISCRIMINATOR)) return null;

  return {
    mint: encodeBase58(readPubkey(data, OFFSET.mint)),
    recipient: encodeBase58(readPubkey(data, OFFSET.recipient)),
    escrowTokens: encodeBase58(readPubkey(data, OFFSET.escrowTokens)),
    withdrawnAmount: readU64LE(data, OFFSET.withdrawnAmount),
    canceledAt: normalizeUnixSeconds(readU64LE(data, OFFSET.canceledAt)),
    end: normalizeUnixSeconds(readU64LE(data, OFFSET.end)),
    start: normalizeUnixSeconds(readU64LE(data, OFFSET.start)),
    depositedAmount: readU64LE(data, OFFSET.depositedAmount),
    period: Number(readU64LE(data, OFFSET.period)),
    amountPerPeriod: readU64LE(data, OFFSET.amountPerPeriod),
    cliff: normalizeUnixSeconds(readU64LE(data, OFFSET.cliff)),
    cliffAmount: readU64LE(data, OFFSET.cliffAmount),
    cancelableBySender: (data[OFFSET.cancelableBySender] ?? 0) !== 0,
    cancelableByRecipient: (data[OFFSET.cancelableByRecipient] ?? 0) !== 0,
    closed: (data[OFFSET.closed] ?? 0) !== 0,
  };
}

/** Periods accrue from the later of start and cliff when the cliff is after start. */
export function streamflowPeriodOrigin(schedule: StreamflowSchedule): number {
  return schedule.cliff > schedule.start ? schedule.cliff : schedule.start;
}

/**
 * Nothing unlocks before the cliff. A cliff of 0 still waits for the stream
 * start. After the cliff, whole periods are counted from the period origin.
 * The result is capped at the deposit.
 */
export function streamflowUnlockedAt(
  schedule: StreamflowSchedule,
  nowSec: number,
): bigint {
  if (schedule.canceledAt > 0 || schedule.closed) {
    return schedule.withdrawnAmount;
  }
  if (schedule.cliff === 0 && nowSec < schedule.start) return 0n;
  if (nowSec < schedule.cliff) return 0n;

  let unlocked = schedule.cliffAmount;
  const origin = streamflowPeriodOrigin(schedule);
  if (schedule.period > 0 && nowSec >= origin) {
    const periods = BigInt(Math.floor((nowSec - origin) / schedule.period));
    unlocked += periods * schedule.amountPerPeriod;
  }
  return unlocked > schedule.depositedAmount
    ? schedule.depositedAmount
    : unlocked;
}

export function streamflowNextUnlock(
  schedule: StreamflowSchedule,
  nowSec: number,
): UnlockEvent | null {
  if (schedule.canceledAt > 0 || schedule.closed) return null;
  const unlocked = streamflowUnlockedAt(schedule, nowSec);
  if (unlocked >= schedule.depositedAmount) return null;

  if (schedule.cliff === 0 && nowSec < schedule.start) {
    return {
      timestamp: schedule.start,
      amountRaw:
        schedule.cliffAmount > 0n ? schedule.cliffAmount : schedule.amountPerPeriod,
      kind: "stream",
    };
  }

  if (nowSec < schedule.cliff) {
    return {
      timestamp: schedule.cliff,
      amountRaw:
        schedule.cliffAmount > 0n ? schedule.cliffAmount : schedule.amountPerPeriod,
      kind: "cliff",
    };
  }

  if (schedule.period <= 0 || schedule.amountPerPeriod === 0n) {
    if (schedule.end > nowSec) {
      return {
        timestamp: schedule.end,
        amountRaw: schedule.depositedAmount - unlocked,
        kind: "stream",
      };
    }
    return null;
  }

  const origin = streamflowPeriodOrigin(schedule);
  const periodsDone =
    nowSec >= origin ? Math.floor((nowSec - origin) / schedule.period) : 0;
  const nextTs = origin + (periodsDone + 1) * schedule.period;
  if (schedule.end > 0 && nextTs > schedule.end && schedule.end > nowSec) {
    return {
      timestamp: schedule.end,
      amountRaw: schedule.depositedAmount - unlocked,
      kind: "stream",
    };
  }
  if (nextTs <= nowSec) return null;

  const remaining = schedule.depositedAmount - unlocked;
  const amount =
    schedule.amountPerPeriod < remaining ? schedule.amountPerPeriod : remaining;
  return { timestamp: nextTs, amountRaw: amount, kind: "stream" };
}

export function streamflowScheduleRecord(
  schedule: StreamflowSchedule,
): Record<string, string> {
  return {
    mint: schedule.mint,
    recipient: schedule.recipient,
    escrowTokens: schedule.escrowTokens,
    start: String(schedule.start),
    end: String(schedule.end),
    cliff: String(schedule.cliff),
    cliffAmount: schedule.cliffAmount.toString(),
    periodSeconds: String(schedule.period),
    amountPerPeriod: schedule.amountPerPeriod.toString(),
    depositedAmount: schedule.depositedAmount.toString(),
    withdrawnAmount: schedule.withdrawnAmount.toString(),
    canceledAt: String(schedule.canceledAt),
    closed: schedule.closed ? "yes" : "no",
    cancelableBySender: schedule.cancelableBySender ? "yes" : "no",
    cancelableByRecipient: schedule.cancelableByRecipient ? "yes" : "no",
  };
}

