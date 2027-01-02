// src/lib/base58.ts
var ALPHABET = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz";
var INDEX = new Map(
  [...ALPHABET].map((char, index) => [char, index])
);
function encodeBase58(bytes) {
  if (bytes.length === 0) return "";
  let zeros = 0;
  while (zeros < bytes.length && bytes[zeros] === 0) zeros += 1;
  const digits = [];
  for (let i = zeros; i < bytes.length; i += 1) {
    let carry = bytes[i] ?? 0;
    for (let j = 0; j < digits.length; j += 1) {
      const current = digits[j] ?? 0;
      carry += current * 256;
      digits[j] = carry % 58;
      carry = Math.floor(carry / 58);
    }
    while (carry > 0) {
      digits.push(carry % 58);
      carry = Math.floor(carry / 58);
    }
  }
  let encoded = "1".repeat(zeros);
  for (let i = digits.length - 1; i >= 0; i -= 1) {
    const digit = digits[i];
    encoded += digit === void 0 ? "" : ALPHABET[digit];
  }
  return encoded;
}

// src/lib/bytes.ts
function readU64LE(data, offset) {
  if (offset < 0 || offset + 8 > data.length) {
    throw new Error("Account data is shorter than the field being read.");
  }
  let value = 0n;
  for (let i = 7; i >= 0; i -= 1) {
    value = value << 8n | BigInt(data[offset + i] ?? 0);
  }
  return value;
}
function readPubkey(data, offset) {
  if (offset < 0 || offset + 32 > data.length) {
    throw new Error("Account data is shorter than the public key being read.");
  }
  return data.slice(offset, offset + 32);
}
function bytesEqual(left, right) {
  if (left.length !== right.length) return false;
  for (let i = 0; i < left.length; i += 1) {
    if (left[i] !== right[i]) return false;
  }
  return true;
}
function normalizeUnixSeconds(raw) {
  const value = raw > 1000000000000n ? raw / 1000n : raw;
  if (value > BigInt(Number.MAX_SAFE_INTEGER)) return Number.MAX_SAFE_INTEGER;
  return Number(value);
}

// src/lib/jupiterLock.ts
var VESTING_ESCROW_DISCRIMINATOR = Uint8Array.from([
  244,
  119,
  183,
  4,
  73,
  116,
  135,
  195
]);
var VESTING_ESCROW_LEN = 296;
var OFFSET = {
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
  cancelledAt: 200
};
function decodeJupiterLock(data) {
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
      readU64LE(data, OFFSET.vestingStartTime)
    ),
    cancelledAt: normalizeUnixSeconds(readU64LE(data, OFFSET.cancelledAt)),
    totalLocked: cliffUnlockAmount + amountPerPeriod * numberOfPeriod
  };
}
function jupiterPeriodsElapsed(schedule, nowSec) {
  if (nowSec < schedule.cliffTime) return 0n;
  if (schedule.numberOfPeriod === 0n) return 0n;
  if (schedule.frequency <= 0) return schedule.numberOfPeriod;
  const elapsed = BigInt(
    Math.floor((nowSec - schedule.cliffTime) / schedule.frequency)
  );
  return elapsed > schedule.numberOfPeriod ? schedule.numberOfPeriod : elapsed;
}
function jupiterUnlockedAt(schedule, nowSec) {
  if (schedule.cancelledAt > 0) return schedule.totalClaimedAmount;
  if (nowSec < schedule.cliffTime) return 0n;
  const periods = jupiterPeriodsElapsed(schedule, nowSec);
  const unlocked = schedule.cliffUnlockAmount + periods * schedule.amountPerPeriod;
  return unlocked > schedule.totalLocked ? schedule.totalLocked : unlocked;
}
function jupiterNextUnlock(schedule, nowSec) {
  if (schedule.cancelledAt > 0) return null;
  if (nowSec < schedule.cliffTime) {
    if (schedule.cliffUnlockAmount > 0n) {
      return {
        timestamp: schedule.cliffTime,
        amountRaw: schedule.cliffUnlockAmount,
        kind: "cliff"
      };
    }
    if (schedule.numberOfPeriod > 0n && schedule.amountPerPeriod > 0n) {
      if (schedule.frequency <= 0) {
        const periodTotal = schedule.amountPerPeriod * schedule.numberOfPeriod;
        const amountRaw = schedule.cliffUnlockAmount + periodTotal > schedule.totalLocked ? schedule.totalLocked : periodTotal;
        return {
          timestamp: schedule.cliffTime,
          amountRaw,
          kind: "period"
        };
      }
      return {
        timestamp: schedule.cliffTime + schedule.frequency,
        amountRaw: schedule.amountPerPeriod,
        kind: "period"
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
    kind: "period"
  };
}
function jupiterUpcomingEvents(schedule, nowSec, limit = 8) {
  const events = [];
  if (schedule.cancelledAt > 0) return events;
  if (nowSec < schedule.cliffTime && schedule.cliffUnlockAmount > 0n) {
    events.push({
      timestamp: schedule.cliffTime,
      amountRaw: schedule.cliffUnlockAmount,
      kind: "cliff"
    });
  }
  const periodsDone = nowSec < schedule.cliffTime ? 0n : jupiterPeriodsElapsed(schedule, nowSec);
  const remaining = schedule.numberOfPeriod - periodsDone;
  const maxPeriods = remaining > BigInt(limit) ? BigInt(limit) : remaining;
  if (schedule.amountPerPeriod > 0n && schedule.frequency > 0) {
    for (let i = 1n; i <= maxPeriods; i += 1n) {
      const periodIndex = periodsDone + i;
      const timestamp = schedule.cliffTime + Number(periodIndex) * schedule.frequency;
      if (timestamp > nowSec) {
        events.push({
          timestamp,
          amountRaw: schedule.amountPerPeriod,
          kind: "period"
        });
      }
    }
  }
  return events.slice(0, limit);
}
function jupiterScheduleRecord(schedule) {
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
    totalLocked: schedule.totalLocked.toString()
  };
}
export {
  VESTING_ESCROW_DISCRIMINATOR,
  VESTING_ESCROW_LEN,
  decodeJupiterLock,
  jupiterNextUnlock,
  jupiterPeriodsElapsed,
  jupiterScheduleRecord,
  jupiterUnlockedAt,
  jupiterUpcomingEvents
};
