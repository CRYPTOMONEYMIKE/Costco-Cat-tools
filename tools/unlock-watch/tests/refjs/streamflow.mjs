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

// src/lib/streamflow.ts
var STREAM_DISCRIMINATOR = Uint8Array.from([
  172,
  138,
  115,
  242,
  121,
  67,
  183,
  26
]);
var STREAM_MIN_DECODE_LEN = 672;
var STREAMFLOW_SYSTEM_PDA_CAVEAT = "Streamflow escrow_tokens authority is a System-owned PDA rather than the Contract account directly. A top-100 holder scan can miss this vault when only that PDA appears as the holder.";
var OFFSET = {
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
  closed: 671
};
function decodeStreamflow(data) {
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
    closed: (data[OFFSET.closed] ?? 0) !== 0
  };
}
function streamflowPeriodOrigin(schedule) {
  return schedule.cliff > schedule.start ? schedule.cliff : schedule.start;
}
function streamflowUnlockedAt(schedule, nowSec) {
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
  return unlocked > schedule.depositedAmount ? schedule.depositedAmount : unlocked;
}
function streamflowNextUnlock(schedule, nowSec) {
  if (schedule.canceledAt > 0 || schedule.closed) return null;
  const unlocked = streamflowUnlockedAt(schedule, nowSec);
  if (unlocked >= schedule.depositedAmount) return null;
  if (schedule.cliff === 0 && nowSec < schedule.start) {
    return {
      timestamp: schedule.start,
      amountRaw: schedule.cliffAmount > 0n ? schedule.cliffAmount : schedule.amountPerPeriod,
      kind: "stream"
    };
  }
  if (nowSec < schedule.cliff) {
    return {
      timestamp: schedule.cliff,
      amountRaw: schedule.cliffAmount > 0n ? schedule.cliffAmount : schedule.amountPerPeriod,
      kind: "cliff"
    };
  }
  if (schedule.period <= 0 || schedule.amountPerPeriod === 0n) {
    if (schedule.end > nowSec) {
      return {
        timestamp: schedule.end,
        amountRaw: schedule.depositedAmount - unlocked,
        kind: "stream"
      };
    }
    return null;
  }
  const origin = streamflowPeriodOrigin(schedule);
  const periodsDone = nowSec >= origin ? Math.floor((nowSec - origin) / schedule.period) : 0;
  const nextTs = origin + (periodsDone + 1) * schedule.period;
  if (schedule.end > 0 && nextTs > schedule.end && schedule.end > nowSec) {
    return {
      timestamp: schedule.end,
      amountRaw: schedule.depositedAmount - unlocked,
      kind: "stream"
    };
  }
  if (nextTs <= nowSec) return null;
  const remaining = schedule.depositedAmount - unlocked;
  const amount = schedule.amountPerPeriod < remaining ? schedule.amountPerPeriod : remaining;
  return { timestamp: nextTs, amountRaw: amount, kind: "stream" };
}
function streamflowScheduleRecord(schedule) {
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
    cancelableByRecipient: schedule.cancelableByRecipient ? "yes" : "no"
  };
}
export {
  STREAMFLOW_SYSTEM_PDA_CAVEAT,
  STREAM_DISCRIMINATOR,
  STREAM_MIN_DECODE_LEN,
  decodeStreamflow,
  streamflowNextUnlock,
  streamflowPeriodOrigin,
  streamflowScheduleRecord,
  streamflowUnlockedAt
};
