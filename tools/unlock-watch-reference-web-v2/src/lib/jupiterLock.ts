import { encodeBase58 } from "./base58";
import {
  bytesEqual,
  normalizeUnixSeconds,
  readPubkey,
  readU64LE,
} from "./bytes";
import type { JupiterLockSchedule, UnlockEvent } from "./types";

export const VESTING_ESCROW_DISCRIMINATOR = Uint8Array.from([
  244, 119, 183, 4, 73, 116, 135, 195,
]);
export const VESTING_ESCROW_LEN = 296;

const OFFSET = {
  recipient: 8,
  tokenMint: 40,
  creator: 72,
  cancelMode: 138,
  cliffTime: 144,
  frequency: 152,
  cliffUnlockAmount: 160,
  amountPerPeriod: 168,
  numberOfPeriod: 176,
  totalClaimedAmount: 184,
  vestingStartTime: 192,
  cancelledAt: 200,
} as const;

export function decodeJupiterLock(
  data: Uint8Array,
): JupiterLockSchedule | null {
  if (data.length < VESTING_ESCROW_LEN) return null;
  if (!bytesEqual(data.slice(0, 8), VESTING_ESCROW_DISCRIMINATOR)) return null;

  const cliffUnlockAmount = readU64LE(data, OFFSET.cliffUnlockAmount);
  const amountPerPeriod = readU64LE(data, OFFSET.amountPerPeriod);
  const numberOfPeriod = readU64LE(data, OFFSET.numberOfPeriod);
  const cancelMode = data[OFFSET.cancelMode] ?? 0;

  return {
    recipient: encodeBase58(readPubkey(data, OFFSET.recipient)),
    tokenMint: encodeBase58(readPubkey(data, OFFSET.tokenMint)),
    creator: encodeBase58(readPubkey(data, OFFSET.creator)),
    cancelMode,
    cancelable: cancelMode !== 0,
    cliffTime: normalizeUnixSeconds(readU64LE(data, OFFSET.cliffTime)),
    frequency: Number(readU64LE(data, OFFSET.frequency)),
    cliffUnlockAmount,
    amountPerPeriod,
    numberOfPeriod,
    totalClaimedAmount: readU64LE(data, OFFSET.totalClaimedAmount),
    vestingStartTime: normalizeUnixSeconds(
      readU64LE(data, OFFSET.vestingStartTime),
    ),
    cancelledAt: normalizeUnixSeconds(readU64LE(data, OFFSET.cancelledAt)),
    totalLocked: cliffUnlockAmount + amountPerPeriod * numberOfPeriod,
  };
}

export function jupiterPeriodsElapsed(
  schedule: JupiterLockSchedule,
  nowSec: number,
): bigint {
  if (nowSec < schedule.cliffTime) return 0n;
  if (schedule.numberOfPeriod === 0n) return 0n;
  if (schedule.frequency <= 0) return schedule.numberOfPeriod;
  const elapsed = BigInt(
    Math.floor((nowSec - schedule.cliffTime) / schedule.frequency),
  );
  return elapsed > schedule.numberOfPeriod ? schedule.numberOfPeriod : elapsed;
}

/** Tokens the schedule has released so far. Claimed tokens are a separate counter. */
export function jupiterUnlockedAt(
  schedule: JupiterLockSchedule,
  nowSec: number,
): bigint {
  if (schedule.cancelledAt > 0) return schedule.totalClaimedAmount;
  if (nowSec < schedule.cliffTime) return 0n;
  const periods = jupiterPeriodsElapsed(schedule, nowSec);
  const unlocked =
    schedule.cliffUnlockAmount + periods * schedule.amountPerPeriod;
  return unlocked > schedule.totalLocked ? schedule.totalLocked : unlocked;
}

export function jupiterNextUnlock(
  schedule: JupiterLockSchedule,
  nowSec: number,
): UnlockEvent | null {
  if (schedule.cancelledAt > 0) return null;

  if (nowSec < schedule.cliffTime) {
    if (schedule.cliffUnlockAmount > 0n) {
      return {
        timestamp: schedule.cliffTime,
        amountRaw: schedule.cliffUnlockAmount,
        kind: "cliff",
      };
    }
    if (schedule.numberOfPeriod > 0n && schedule.amountPerPeriod > 0n) {
      // A zero or negative frequency cannot space later periods. The remaining
      // period amount is treated as unlocking at the cliff instead of adding
      // frequency seconds to the timestamp.
      if (schedule.frequency <= 0) {
        const periodTotal = schedule.amountPerPeriod * schedule.numberOfPeriod;
        const amountRaw =
          schedule.cliffUnlockAmount + periodTotal > schedule.totalLocked
            ? schedule.totalLocked
            : periodTotal;
        return {
          timestamp: schedule.cliffTime,
          amountRaw,
          kind: "period",
        };
      }
      return {
        timestamp: schedule.cliffTime + schedule.frequency,
        amountRaw: schedule.amountPerPeriod,
        kind: "period",
      };
    }
    return null;
  }

  const periods = jupiterPeriodsElapsed(schedule, nowSec);
  if (periods >= schedule.numberOfPeriod || schedule.amountPerPeriod === 0n) {
    return null;
  }
  if (schedule.frequency <= 0) return null;

  return {
    timestamp: schedule.cliffTime + Number(periods + 1n) * schedule.frequency,
    amountRaw: schedule.amountPerPeriod,
    kind: "period",
  };
}

export function jupiterUpcomingEvents(
  schedule: JupiterLockSchedule,
  nowSec: number,
  limit = 8,
): UnlockEvent[] {
  const events: UnlockEvent[] = [];
  if (schedule.cancelledAt > 0) return events;

  if (nowSec < schedule.cliffTime && schedule.cliffUnlockAmount > 0n) {
    events.push({
      timestamp: schedule.cliffTime,
      amountRaw: schedule.cliffUnlockAmount,
      kind: "cliff",
    });
  }

  const periodsDone =
    nowSec < schedule.cliffTime ? 0n : jupiterPeriodsElapsed(schedule, nowSec);
  const remaining = schedule.numberOfPeriod - periodsDone;
  const maxPeriods = remaining > BigInt(limit) ? BigInt(limit) : remaining;

  if (schedule.amountPerPeriod > 0n && schedule.frequency > 0) {
    for (let i = 1n; i <= maxPeriods; i += 1n) {
      const periodIndex = periodsDone + i;
      const timestamp =
        schedule.cliffTime + Number(periodIndex) * schedule.frequency;
      if (timestamp > nowSec) {
        events.push({
          timestamp,
          amountRaw: schedule.amountPerPeriod,
          kind: "period",
        });
      }
    }
  }

  return events.slice(0, limit);
}

export function jupiterScheduleRecord(
  schedule: JupiterLockSchedule,
): Record<string, string> {
  return {
    recipient: schedule.recipient,
    tokenMint: schedule.tokenMint,
    creator: schedule.creator,
    cancelMode: String(schedule.cancelMode),
    cancelable: schedule.cancelable ? "yes" : "no",
    cliffTime: String(schedule.cliffTime),
    frequencySeconds: String(schedule.frequency),
    cliffUnlockAmount: schedule.cliffUnlockAmount.toString(),
    amountPerPeriod: schedule.amountPerPeriod.toString(),
    numberOfPeriod: schedule.numberOfPeriod.toString(),
    totalClaimedAmount: schedule.totalClaimedAmount.toString(),
    vestingStartTime: String(schedule.vestingStartTime),
    cancelledAt: String(schedule.cancelledAt),
    totalLocked: schedule.totalLocked.toString(),
  };
}

