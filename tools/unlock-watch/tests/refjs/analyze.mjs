// src/lib/base58.ts
var ALPHABET = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz";
var INDEX = new Map(
  [...ALPHABET].map((char, index) => [char, index])
);
function decodeBase58(value) {
  if (value.length === 0) return null;
  let zeros = 0;
  while (zeros < value.length && value[zeros] === "1") zeros += 1;
  const bytes = [];
  for (let i = zeros; i < value.length; i += 1) {
    const char = value[i];
    if (char === void 0) return null;
    const digit = INDEX.get(char);
    if (digit === void 0) return null;
    let carry = digit;
    for (let j = 0; j < bytes.length; j += 1) {
      const current = bytes[j];
      if (current === void 0) return null;
      carry += current * 58;
      bytes[j] = carry & 255;
      carry >>= 8;
    }
    while (carry > 0) {
      bytes.push(carry & 255);
      carry >>= 8;
    }
  }
  const decoded = new Uint8Array(zeros + bytes.length);
  for (let i = 0; i < bytes.length; i += 1) {
    const current = bytes[i];
    if (current === void 0) return null;
    decoded[decoded.length - 1 - i] = current;
  }
  return decoded;
}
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
function isSolanaPubkey(value) {
  const trimmed = value.trim();
  if (trimmed.length < 32 || trimmed.length > 44) return false;
  const decoded = decodeBase58(trimmed);
  return decoded !== null && decoded.length === 32;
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
function decodeBase64(value) {
  const binary = atob(value);
  const bytes = new Uint8Array(binary.length);
  for (let i = 0; i < binary.length; i += 1) {
    bytes[i] = binary.charCodeAt(i);
  }
  return bytes;
}
function normalizeUnixSeconds(raw) {
  const value = raw > 1000000000000n ? raw / 1000n : raw;
  if (value > BigInt(Number.MAX_SAFE_INTEGER)) return Number.MAX_SAFE_INTEGER;
  return Number(value);
}

// src/lib/constants.ts
var JUPITER_HOLDERS_URL = "https://datapi.jup.ag/v1/holders";
var PRIMARY_RPC_URL = "https://solana-rpc.publicnode.com";
var FALLBACK_RPC_URL = "https://solana.api.pocket.network";
var JUPITER_LOCK_PROGRAM_ID = "LocpQgucEQHbqNABEYvBvwoxCPsSbG91A1QaQhQQqjn";
var STREAMFLOW_PROGRAM_ID = "strmRqUCoQUgGUan5YhzUZa6KqdzwX5L6FpUxfmKg5m";
var TOKEN_PROGRAM_ID = "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA";
var TOKEN_2022_PROGRAM_ID = "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb";
var SYSTEM_PROGRAM_ID = "11111111111111111111111111111111";
var GET_MULTIPLE_ACCOUNTS_LIMIT = 10;
var TOP_HOLDER_LIMIT = 100;
var UNAVAILABLE_HEADLINE = "Couldn't check (RPC / API unavailable)";
var SECRET_WARNING = "That looks like a secret, so Unlock Watch cleared the box and made no network request. Never paste a seed phrase or private key into any website.";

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

// src/lib/chunk.ts
function chunkAccounts(items, size = GET_MULTIPLE_ACCOUNTS_LIMIT) {
  if (!Number.isInteger(size) || size < 1) {
    throw new Error("Chunk size must be a positive integer.");
  }
  if (size > GET_MULTIPLE_ACCOUNTS_LIMIT) {
    throw new Error(
      `getMultipleAccounts chunks cannot exceed ${GET_MULTIPLE_ACCOUNTS_LIMIT} accounts.`
    );
  }
  const chunks = [];
  for (let i = 0; i < items.length; i += size) {
    chunks.push(items.slice(i, i + size));
  }
  return chunks;
}

// src/lib/rpc.ts
var RpcUnavailableError = class extends Error {
  constructor(message) {
    super(message);
    this.name = "RpcUnavailableError";
  }
};
function isAbort(error) {
  return error instanceof DOMException && error.name === "AbortError" || error instanceof Error && error.name === "AbortError";
}
async function postRpc(url, method, params, signal, fetchImpl) {
  const response = await fetchImpl(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ jsonrpc: "2.0", id: 1, method, params }),
    signal
  });
  if (!response.ok) {
    throw new RpcUnavailableError(`RPC HTTP ${response.status}`);
  }
  const body = await response.json();
  if (!body || typeof body !== "object") {
    throw new RpcUnavailableError("RPC returned an unreadable response.");
  }
  if ("error" in body && body.error) {
    const message = typeof body.error === "object" && body.error !== null && "message" in body.error && typeof body.error.message === "string" ? body.error.message : "RPC error";
    throw new RpcUnavailableError(message);
  }
  if (!("result" in body)) {
    throw new RpcUnavailableError("RPC response had no result.");
  }
  return body.result;
}
async function rpcCall(method, params, signal, fetchImpl = fetch) {
  const endpoints = [PRIMARY_RPC_URL, FALLBACK_RPC_URL];
  let lastError = null;
  for (const url of endpoints) {
    try {
      const result = await postRpc(url, method, params, signal, fetchImpl);
      return { result, source: url };
    } catch (error) {
      if (isAbort(error) || signal.aborted) throw error;
      lastError = error;
    }
  }
  const detail = lastError instanceof Error ? lastError.message : "both public RPCs failed";
  throw new RpcUnavailableError(detail);
}
function parseAccount(value) {
  if (value === null) return null;
  if (!value || typeof value !== "object") {
    throw new RpcUnavailableError("RPC account entry was unreadable.");
  }
  const record = value;
  if (typeof record.owner !== "string") {
    throw new RpcUnavailableError("RPC account was missing an owner.");
  }
  let data = new Uint8Array();
  if (Array.isArray(record.data) && typeof record.data[0] === "string") {
    data = decodeBase64(record.data[0]);
  }
  return {
    owner: record.owner,
    data,
    lamports: typeof record.lamports === "number" ? record.lamports : 0,
    executable: record.executable === true
  };
}
async function getMultipleAccountsChunked(addresses, signal, onProgress, fetchImpl = fetch) {
  const chunks = chunkAccounts(addresses, GET_MULTIPLE_ACCOUNTS_LIMIT);
  const accounts = [];
  let checked = 0;
  for (const chunk of chunks) {
    if (signal.aborted) {
      throw new DOMException("The check was cancelled.", "AbortError");
    }
    if (chunk.length > GET_MULTIPLE_ACCOUNTS_LIMIT) {
      throw new Error("Refusing to request more than 10 accounts at once.");
    }
    const { result } = await rpcCall(
      "getMultipleAccounts",
      [chunk, { encoding: "base64", commitment: "confirmed" }],
      signal,
      fetchImpl
    );
    if (!result || !Array.isArray(result.value) || result.value.length !== chunk.length) {
      throw new RpcUnavailableError(
        "RPC returned the wrong number of accounts."
      );
    }
    for (const entry of result.value) {
      accounts.push(parseAccount(entry));
    }
    checked += chunk.length;
    onProgress?.({ checked, total: addresses.length });
  }
  return accounts;
}
function parseMintAccount(data) {
  if (data.length < 45) return null;
  let amount = 0n;
  for (let i = 7; i >= 0; i -= 1) {
    amount = amount << 8n | BigInt(data[36 + i] ?? 0);
  }
  const decimals = data[44] ?? 0;
  return { amountRaw: amount, decimals };
}
function uiFromRaw(amountRaw, decimals) {
  return Number(amountRaw) / 10 ** decimals;
}
async function fetchTokenSupply(mint, signal, fetchImpl = fetch) {
  const endpoints = [PRIMARY_RPC_URL, FALLBACK_RPC_URL];
  let lastError = null;
  for (const url of endpoints) {
    try {
      const result = await postRpc(
        url,
        "getAccountInfo",
        [mint, { encoding: "base64", commitment: "confirmed" }],
        signal,
        fetchImpl
      );
      if (!result.value) {
        throw new RpcUnavailableError("Mint account was not found.");
      }
      const parsed = parseMintAccount(decodeBase64(result.value.data[0]));
      if (!parsed) {
        throw new RpcUnavailableError("Mint account data was too short.");
      }
      return {
        amountRaw: parsed.amountRaw,
        decimals: parsed.decimals,
        uiAmount: uiFromRaw(parsed.amountRaw, parsed.decimals),
        source: `${url} mint account`
      };
    } catch (error) {
      if (isAbort(error) || signal.aborted) throw error;
      lastError = error;
    }
    try {
      const result = await postRpc(url, "getTokenSupply", [mint], signal, fetchImpl);
      const amountRaw = BigInt(result.value.amount);
      const decimals = result.value.decimals;
      const uiAmount = typeof result.value.uiAmount === "number" ? result.value.uiAmount : uiFromRaw(amountRaw, decimals);
      return { amountRaw, decimals, uiAmount, source: `${url} getTokenSupply` };
    } catch (error) {
      if (isAbort(error) || signal.aborted) throw error;
      lastError = error;
    }
  }
  const detail = lastError instanceof Error ? lastError.message : "supply lookup failed";
  throw new RpcUnavailableError(detail);
}

// src/lib/secretGuard.ts
var WORD = /^[A-Za-z]+$/;
var HEX = /^(?:0x)?[0-9a-fA-F]+$/;
function wordsOf(value) {
  const words = [];
  for (const part of value.trim().split(/[\s,]+/)) {
    if (part.length === 0) continue;
    if (/^\d+[.)]?$/.test(part)) continue;
    const stripped = part.replace(/^\d+[.):-]/, "");
    if (WORD.test(stripped)) {
      words.push(stripped);
      continue;
    }
    if (WORD.test(part)) {
      words.push(part);
      continue;
    }
    return [];
  }
  return words;
}
function looksLikeSeedPhrase(value) {
  const words = wordsOf(value);
  if (words.length < 12 || words.length > 24) return false;
  return words.every((word) => WORD.test(word));
}
function isByteArray(value) {
  return Array.isArray(value) && value.length === 64 && value.every(
    (item) => typeof item === "number" && Number.isInteger(item) && item >= 0 && item <= 255
  );
}
function looksLikeJsonKeypair(value) {
  const trimmed = value.trim();
  if (!trimmed.startsWith("[") && !trimmed.startsWith("{")) return false;
  try {
    const parsed = JSON.parse(trimmed);
    if (isByteArray(parsed)) return true;
    if (parsed && typeof parsed === "object" && "secretKey" in parsed) {
      return isByteArray(parsed.secretKey);
    }
    return false;
  } catch {
    return false;
  }
}
function looksLikeBase58PrivateKey(value) {
  const trimmed = value.trim();
  if (/\s/.test(trimmed)) return false;
  if (trimmed.length < 80 || trimmed.length > 90) return false;
  const decoded = decodeBase58(trimmed);
  return decoded !== null && decoded.length === 64;
}
function looksLikeHexPrivateKey(value) {
  const trimmed = value.trim();
  if (!HEX.test(trimmed)) return false;
  const hex = trimmed.startsWith("0x") || trimmed.startsWith("0X") ? trimmed.slice(2) : trimmed;
  return hex.length === 64 || hex.length === 128;
}
function inspectSecretInput(value) {
  if (looksLikeSeedPhrase(value) || looksLikeJsonKeypair(value) || looksLikeBase58PrivateKey(value) || looksLikeHexPrivateKey(value)) {
    return { secret: true, message: SECRET_WARNING };
  }
  return { secret: false, message: null };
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
var OFFSET2 = {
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
    mint: encodeBase58(readPubkey(data, OFFSET2.mint)),
    recipient: encodeBase58(readPubkey(data, OFFSET2.recipient)),
    escrowTokens: encodeBase58(readPubkey(data, OFFSET2.escrowTokens)),
    withdrawnAmount: readU64LE(data, OFFSET2.withdrawnAmount),
    canceledAt: normalizeUnixSeconds(readU64LE(data, OFFSET2.canceledAt)),
    end: normalizeUnixSeconds(readU64LE(data, OFFSET2.end)),
    start: normalizeUnixSeconds(readU64LE(data, OFFSET2.start)),
    depositedAmount: readU64LE(data, OFFSET2.depositedAmount),
    period: Number(readU64LE(data, OFFSET2.period)),
    amountPerPeriod: readU64LE(data, OFFSET2.amountPerPeriod),
    cliff: normalizeUnixSeconds(readU64LE(data, OFFSET2.cliff)),
    cliffAmount: readU64LE(data, OFFSET2.cliffAmount),
    cancelableBySender: (data[OFFSET2.cancelableBySender] ?? 0) !== 0,
    cancelableByRecipient: (data[OFFSET2.cancelableByRecipient] ?? 0) !== 0,
    closed: (data[OFFSET2.closed] ?? 0) !== 0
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

// src/lib/analyze.ts
function isAbort2(error) {
  return error instanceof DOMException && error.name === "AbortError" || error instanceof Error && error.name === "AbortError";
}
function unavailable(mint, reason) {
  return {
    status: "unavailable",
    mint,
    replay: false,
    reason: reason || UNAVAILABLE_HEADLINE
  };
}
async function fetchHolders(mint, signal, fetchImpl) {
  const response = await fetchImpl(`${JUPITER_HOLDERS_URL}/${mint}`, {
    method: "GET",
    signal
  });
  if (!response.ok) {
    throw new Error(`Holder list HTTP ${response.status}`);
  }
  const body = await response.json();
  if (!body || typeof body !== "object" || !("holders" in body)) {
    throw new Error("Holder list was unreadable.");
  }
  const holders = body.holders;
  if (!Array.isArray(holders)) {
    throw new Error("Holder list was unreadable.");
  }
  const rows = [];
  for (const item of holders.slice(0, TOP_HOLDER_LIMIT)) {
    if (!item || typeof item !== "object") continue;
    const address = item.address;
    const amount = item.amount;
    if (typeof address !== "string" || !isSolanaPubkey(address)) continue;
    if (typeof amount !== "number" || !Number.isFinite(amount)) continue;
    rows.push({ address, amount });
  }
  if (rows.length === 0) {
    throw new Error("Holder list was empty.");
  }
  return rows;
}
function tokenAccountAuthority(account, mint) {
  if (account.owner !== TOKEN_PROGRAM_ID && account.owner !== TOKEN_2022_PROGRAM_ID) {
    return null;
  }
  if (account.data.length < 72) return null;
  const mintBytes = decodeBase58(mint);
  if (!mintBytes) return null;
  const accountMint = readPubkey(account.data, 0);
  if (encodeBase58(accountMint) !== mint) return null;
  const amount = readU64LE(account.data, 64);
  if (amount === 0n) return null;
  return encodeBase58(readPubkey(account.data, 32));
}
function buildJupiterVault(address, rank, balanceUi, account, mint, decimals, nowSec) {
  const schedule = decodeJupiterLock(account.data);
  if (!schedule || schedule.tokenMint !== mint) {
    return {
      address,
      program: "jupiter-lock",
      programId: JUPITER_LOCK_PROGRAM_ID,
      holderRank: rank,
      balanceUi,
      decoded: false,
      scheduleNote: "This holder is owned by Jupiter Lock, but the vesting schedule bytes did not match the known layout.",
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
      synthetic: false
    };
  }
  const unlocked = jupiterUnlockedAt(schedule, nowSec);
  const stillLocked = schedule.totalLocked > unlocked ? schedule.totalLocked - unlocked : 0n;
  const claimable = unlocked > schedule.totalClaimedAmount ? unlocked - schedule.totalClaimedAmount : 0n;
  return {
    address,
    program: "jupiter-lock",
    programId: JUPITER_LOCK_PROGRAM_ID,
    holderRank: rank,
    balanceUi,
    decoded: true,
    scheduleNote: schedule.cancelledAt ? "This Jupiter Lock vault is marked cancelled." : "Jupiter Lock vesting schedule decoded from the escrow account.",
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
      claimableNowUi: (Number(claimable) / 10 ** decimals).toString()
    },
    escrowTokens: null,
    forensicCaveat: null,
    synthetic: false
  };
}
function buildStreamflowVault(address, rank, balanceUi, account, mint, nowSec) {
  const schedule = decodeStreamflow(account.data);
  if (!schedule || schedule.mint !== mint) {
    return {
      address,
      program: "streamflow",
      programId: STREAMFLOW_PROGRAM_ID,
      holderRank: rank,
      balanceUi,
      decoded: false,
      scheduleNote: "Detected Streamflow vesting vault. The account is owned by Streamflow, but the binary layout did not match the schedule fields this app knows how to read.",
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
      forensicCaveat: "This Streamflow account did not decode, so the escrow_tokens authority could not be checked.",
      synthetic: false
    };
  }
  const unlocked = streamflowUnlockedAt(schedule, nowSec);
  const stillLocked = schedule.depositedAmount > unlocked ? schedule.depositedAmount - unlocked : 0n;
  const claimable = unlocked > schedule.withdrawnAmount ? unlocked - schedule.withdrawnAmount : 0n;
  const next = streamflowNextUnlock(schedule, nowSec);
  return {
    address,
    program: "streamflow",
    programId: STREAMFLOW_PROGRAM_ID,
    holderRank: rank,
    balanceUi,
    decoded: true,
    scheduleNote: schedule.closed ? "Streamflow stream decoded and marked closed." : "Streamflow vesting schedule decoded from the stream account.",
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
    synthetic: false
  };
}
function tokenAccountOwner(account) {
  if (account.owner !== TOKEN_PROGRAM_ID && account.owner !== TOKEN_2022_PROGRAM_ID) {
    return null;
  }
  if (account.data.length < 64) return null;
  return encodeBase58(readPubkey(account.data, 32));
}
async function annotateStreamflowEscrows(vaults, signal, fetchImpl) {
  const targets = vaults.filter(
    (vault) => vault.program === "streamflow" && vault.escrowTokens
  );
  if (targets.length === 0) return;
  let escrowAccounts;
  try {
    escrowAccounts = await getMultipleAccountsChunked(
      targets.map((vault) => vault.escrowTokens ?? ""),
      signal,
      void 0,
      fetchImpl
    );
  } catch (error) {
    if (isAbort2(error) || signal.aborted) throw error;
    for (const vault of targets) {
      vault.forensicCaveat = "Could not confirm whether the Streamflow escrow_tokens authority is the Contract account or a System-owned PDA.";
    }
    return;
  }
  const authorityLookups = [];
  targets.forEach((vault, index) => {
    const escrow = escrowAccounts[index] ?? null;
    if (!escrow) {
      vault.forensicCaveat = "The Streamflow escrow_tokens account had no on-chain account data, so its authority could not be confirmed.";
      return;
    }
    const authority = tokenAccountOwner(escrow);
    if (!authority) {
      vault.forensicCaveat = "The Streamflow escrow_tokens account was not a token account, so its authority could not be confirmed.";
      return;
    }
    if (authority === vault.address) return;
    authorityLookups.push({ vault, authority });
  });
  if (authorityLookups.length === 0) return;
  let authorityAccounts;
  try {
    authorityAccounts = await getMultipleAccountsChunked(
      authorityLookups.map((item) => item.authority),
      signal,
      void 0,
      fetchImpl
    );
  } catch (error) {
    if (isAbort2(error) || signal.aborted) throw error;
    for (const item of authorityLookups) {
      item.vault.forensicCaveat = "Could not confirm whether the Streamflow escrow_tokens authority is the Contract account or a System-owned PDA.";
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
function vaultFromAccount(address, rank, balanceUi, account, mint, decimals, nowSec) {
  if (account.owner === JUPITER_LOCK_PROGRAM_ID) {
    return buildJupiterVault(
      address,
      rank,
      balanceUi,
      account,
      mint,
      decimals,
      nowSec
    );
  }
  if (account.owner === STREAMFLOW_PROGRAM_ID) {
    return buildStreamflowVault(address, rank, balanceUi, account, mint, nowSec);
  }
  return null;
}
async function analyzeMint(rawInput, options) {
  const secret = inspectSecretInput(rawInput);
  if (secret.secret) {
    return {
      status: "blocked",
      message: secret.message ?? "Secret input rejected."
    };
  }
  const mint = rawInput.trim();
  if (!isSolanaPubkey(mint)) {
    return {
      status: "invalid",
      message: "That is not a Solana token mint. Paste the mint address only \u2014 a base58 public key, not a wallet secret."
    };
  }
  const fetchImpl = options.fetchImpl ?? fetch;
  const nowSec = options.nowSec ?? Math.floor(Date.now() / 1e3);
  const { signal, onProgress } = options;
  try {
    onProgress?.({ label: "Reading the top holders and token supply", done: 0, total: 1 });
    const [holders, supply] = await Promise.all([
      fetchHolders(mint, signal, fetchImpl),
      fetchTokenSupply(mint, signal, fetchImpl)
    ]);
    onProgress?.({
      label: "Checking who owns each top holder account",
      done: 0,
      total: holders.length
    });
    const holderAccounts = await getMultipleAccountsChunked(
      holders.map((holder) => holder.address),
      signal,
      (progress) => {
        onProgress?.({
          label: "Checking who owns each top holder account",
          done: progress.checked,
          total: progress.total
        });
      },
      fetchImpl
    );
    const vaults = [];
    const followUps = [];
    let accountsMissing = 0;
    let programOwnedHolders = 0;
    holders.forEach((holder, index) => {
      const account = holderAccounts[index] ?? null;
      if (!account) {
        accountsMissing += 1;
        return;
      }
      if (account.owner !== SYSTEM_PROGRAM_ID && account.owner !== TOKEN_PROGRAM_ID && account.owner !== TOKEN_2022_PROGRAM_ID) {
        programOwnedHolders += 1;
      }
      const direct = vaultFromAccount(
        holder.address,
        index + 1,
        holder.amount,
        account,
        mint,
        supply.decimals,
        nowSec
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
          authority
        });
      }
    });
    if (followUps.length > 0) {
      onProgress?.({
        label: "Checking token-account owners for lock vaults",
        done: 0,
        total: followUps.length
      });
      const authorityAccounts = await getMultipleAccountsChunked(
        followUps.map((item) => item.authority),
        signal,
        (progress) => {
          onProgress?.({
            label: "Checking token-account owners for lock vaults",
            done: progress.checked,
            total: progress.total
          });
        },
        fetchImpl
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
          nowSec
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
    const coverage = {
      holdersReturned: holders.length,
      holdersChecked: holders.length - accountsMissing,
      accountsMissing,
      programOwnedHolders,
      supplyRaw: supply.amountRaw.toString(),
      supplyUi: supply.uiAmount,
      decimals: supply.decimals,
      supplySource: supply.source,
      holdersSource: `${JUPITER_HOLDERS_URL}/${mint}`
    };
    onProgress?.({
      label: "Finished checking the top holders",
      done: holders.length,
      total: holders.length
    });
    return {
      status: "success",
      mint,
      replay: false,
      replayLabel: null,
      vaults,
      coverage,
      checkedAt: nowSec
    };
  } catch (error) {
    if (isAbort2(error) || signal.aborted) throw error;
    const reason = error instanceof Error ? error.message : "The public lookup failed.";
    return unavailable(mint, reason);
  }
}
export {
  analyzeMint
};
