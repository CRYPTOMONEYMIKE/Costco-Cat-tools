import { randomBytes } from "node:crypto";
import { writeFileSync } from "node:fs";

const ALPHABET = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz";
const ALPHABET_MAP = Object.fromEntries([...ALPHABET].map((c, i) => [c, i]));

function encodeBase58(bytes) {
  let zeros = 0;
  while (zeros < bytes.length && bytes[zeros] === 0) zeros += 1;
  const digits = [0];
  for (let i = zeros; i < bytes.length; i += 1) {
    let carry = bytes[i];
    for (let j = 0; j < digits.length; j += 1) {
      carry += digits[j] << 8;
      digits[j] = carry % 58;
      carry = (carry / 58) | 0;
    }
    while (carry > 0) {
      digits.push(carry % 58);
      carry = (carry / 58) | 0;
    }
  }
  let output = "1".repeat(zeros);
  for (let i = digits.length - 1; i >= 0; i -= 1) output += ALPHABET[digits[i]];
  return output;
}

function decodeBase58(value) {
  let zeros = 0;
  while (zeros < value.length && value[zeros] === "1") zeros += 1;
  const bytes = [0];
  for (let i = zeros; i < value.length; i += 1) {
    const digit = ALPHABET_MAP[value[i]];
    if (digit === undefined) return null;
    let carry = digit;
    for (let j = 0; j < bytes.length; j += 1) {
      carry += bytes[j] * 58;
      bytes[j] = carry & 0xff;
      carry >>= 8;
    }
    while (carry > 0) {
      bytes.push(carry & 0xff);
      carry >>= 8;
    }
  }
  const decoded = new Uint8Array(zeros + bytes.length);
  for (let i = 0; i < bytes.length; i += 1) decoded[decoded.length - 1 - i] = bytes[i];
  return decoded;
}

function randomAddress() {
  for (;;) {
    const addr = encodeBase58(randomBytes(32));
    const decoded = decodeBase58(addr);
    if (decoded && decoded.length === 32 && addr.length >= 32 && addr.length <= 44) {
      return addr;
    }
  }
}

function makeLookalike(real, prefixLen, suffixLen) {
  const prefix = real.slice(0, prefixLen);
  const suffix = real.slice(-suffixLen);
  for (let n = 0; n < 2_000_000; n += 1) {
    const filler = randomAddress();
    if (filler.length !== real.length) continue;
    const candidate =
      prefix + filler.slice(prefixLen, filler.length - suffixLen) + suffix;
    if (candidate === real) continue;
    const decoded = decodeBase58(candidate);
    if (decoded && decoded.length === 32) return candidate;
  }
  throw new Error(`Could not grind lookalike for ${real}`);
}

function addressContaining(substr) {
  for (let n = 0; n < 5_000_000; n += 1) {
    const addr = randomAddress();
    if (addr.includes(substr) && addr.length >= 32) return addr;
  }
  throw new Error(`Could not grind address containing ${substr}`);
}

function fakeSig(seed) {
  const bytes = Buffer.alloc(64, seed);
  bytes[0] = seed + 1;
  bytes[63] = 255 - seed;
  return encodeBase58(bytes);
}

const walletPoisoned = randomAddress();
const friendDeposit = randomAddress();
const binanceDeposit = randomAddress();
const spoofFriendA = makeLookalike(friendDeposit, 5, 5);
const spoofFriendB = makeLookalike(friendDeposit, 4, 4);
const spoofBinance = makeLookalike(binanceDeposit, 6, 6);

const walletDust = randomAddress();
const dustSenders = Array.from({ length: 8 }, () => randomAddress());
const dustFriend = randomAddress();

const walletClean = randomAddress();
const cleanFriend = randomAddress();
const cleanExchange = randomAddress();
const cleanMerchant = randomAddress();

const xprvPubkey = addressContaining("xprv");
const yprvPubkey = addressContaining("yprv");

const pasteRealSol = friendDeposit;
const pasteSpoofSol = spoofFriendA;
const pasteOtherSol = randomAddress();

function evm(hexBody) {
  return `0x${hexBody}`;
}

const demos = {
  generatedAt: new Date().toISOString(),
  xprvPubkey,
  yprvPubkey,
  paste: {
    solanaReal: pasteRealSol,
    solanaSpoof: pasteSpoofSol,
    solanaOther: pasteOtherSol,
    evmReal: evm("742d35Cc6634C0532925a3b844Bc9e7595f0bEb0"),
    evmSpoof: evm("742d35aaaaaaaaaaaaaaaaaaaaaaaaaaaaf0bEb0"),
    evmOther: evm("1111111111111111111111111111111111111111"),
  },
  wallets: {
    poisoned: {
      wallet: walletPoisoned,
      friendDeposit,
      binanceDeposit,
      spoofs: [spoofFriendA, spoofFriendB, spoofBinance],
    },
    dust: {
      wallet: walletDust,
      friend: dustFriend,
      senders: dustSenders,
    },
    clean: {
      wallet: walletClean,
      friend: cleanFriend,
      exchange: cleanExchange,
      merchant: cleanMerchant,
    },
  },
  signatures: {
    poisoned: Array.from({ length: 10 }, (_, i) => fakeSig(i + 3)),
    dust: Array.from({ length: 12 }, (_, i) => fakeSig(i + 20)),
    clean: Array.from({ length: 8 }, (_, i) => fakeSig(i + 40)),
  },
};

writeFileSync(
  new URL("../lib/demoFixtures.json", import.meta.url),
  JSON.stringify(demos, null, 2),
);
console.log(JSON.stringify({
  poisoned: demos.wallets.poisoned,
  xprvPubkey,
  yprvPubkey,
  spoofCheck: {
    a: [friendDeposit.slice(0, 5), spoofFriendA.slice(0, 5), friendDeposit.slice(-5), spoofFriendA.slice(-5)],
    b: [friendDeposit.slice(0, 4), spoofFriendB.slice(0, 4), friendDeposit.slice(-4), spoofFriendB.slice(-4)],
    c: [binanceDeposit.slice(0, 6), spoofBinance.slice(0, 6), binanceDeposit.slice(-6), spoofBinance.slice(-6)],
  },
}, null, 2));
