// Costco Cat Safety Check v1.1.0 - "Paste to Check" engine.
// 100% local and offline: pure string / byte decoding. No network, no DOM, no storage, no wallet access.
// Order of checks:
//   1) SECRET guard FIRST: seed phrases, private keys, keypair arrays -> STOP, and the pasted text is
//      never echoed, stored or returned.
//   2) EVM calldata (0x... hex) offline decoder.
//   3) Raw unsigned Solana transaction (base64 / base58) offline decoder.
//   4) Solana / EVM wallet addresses, burn addresses, "addr1 vs addr2" address-poisoning diffs.
//   5) Links / meeting invites: checker.js (phishing list + lookalikes) + meeting brands + installer / ClickFix flags.
import * as C from "./checker.js";
import { BIP39_WORDS } from "./bip39_words.js";

export const PASTE_LEVEL = Object.freeze({ STOP: "STOP", SCAM: "SCAM", WARN: "WARN", INFO: "INFO", OK: "OK", SAFE: "SAFE" });
export const STOP_MESSAGE = "STOP — never paste a seed phrase or private key anywhere!";
const MAX_PASTE = 20000;

// ---------------------------------------------------------------- helpers
const B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz";
const B58_MAP = new Map([...B58].map((c, i) => [c, i]));

export function base58Decode(s) {
  if (!s || ![...s].every((c) => B58_MAP.has(c))) return null;
  let bytes = [0];
  for (const c of s) {
    let carry = B58_MAP.get(c);
    for (let i = 0; i < bytes.length; i++) {
      carry += bytes[i] * 58;
      bytes[i] = carry & 0xff;
      carry >>= 8;
    }
    while (carry > 0) { bytes.push(carry & 0xff); carry >>= 8; }
  }
  let zeros = 0;
  while (zeros < s.length && s[zeros] === "1") zeros++;
  const out = new Uint8Array(zeros + (bytes.length === 1 && bytes[0] === 0 && s.length === zeros ? 0 : bytes.length));
  for (let i = 0; i < out.length - zeros; i++) out[zeros + i] = bytes[bytes.length - 1 - i];
  return out;
}

export function base64Decode(s) {
  let t = String(s || "").replace(/\s+/g, "").replace(/-/g, "+").replace(/_/g, "/");
  if (!/^[A-Za-z0-9+/]*={0,2}$/.test(t) || t.length < 4) return null;
  t = t.replace(/=+$/, "");
  if (t.length % 4 === 1) return null;
  const alpha = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
  const out = [];
  let buf = 0, bits = 0;
  for (const c of t) {
    buf = (buf << 6) | alpha.indexOf(c);
    bits += 6;
    if (bits >= 8) { bits -= 8; out.push((buf >> bits) & 0xff); }
  }
  return new Uint8Array(out);
}

export function base58Encode(bytes) {
  let digits = [0];
  for (const b of bytes) {
    let carry = b;
    for (let i = 0; i < digits.length; i++) {
      carry += digits[i] << 8;
      digits[i] = carry % 58;
      carry = (carry / 58) | 0;
    }
    while (carry > 0) { digits.push(carry % 58); carry = (carry / 58) | 0; }
  }
  let out = "";
  for (const b of bytes) { if (b === 0) out += "1"; else break; }
  if (!(digits.length === 1 && digits[0] === 0)) for (let i = digits.length - 1; i >= 0; i--) out += B58[digits[i]];
  return out;
}

const hex = (bytes) => [...bytes].map((b) => b.toString(16).padStart(2, "0")).join("");

/** Defang a link so it cannot be clicked by accident: https://a.b -> hxxps://a[.]b */
export function defang(s) {
  return String(s ?? "")
    .replace(/https:\/\//gi, "hxxps://").replace(/http:\/\//gi, "hxxp://")
    .replace(/\./g, "[.]");
}

/** Shorten long technical strings for display. */
function short(s, n = 10) {
  s = String(s ?? "");
  return s.length > n * 2 + 1 ? s.slice(0, n) + "…" + s.slice(-n) : s;
}

// ---------------------------------------------------------------- 1) secret guard
const HEX_KEY_RE = /(?<![0-9A-Za-z])(?:0x)?(?:[0-9a-fA-F]{64}|[0-9a-fA-F]{128})(?![0-9A-Za-z])/g;
const JSON_KEY_ARRAY_RE = /\[(?:\s*\d{1,3}\s*,){15,}\s*\d{1,3}\s*\]/;
const SECRET_WORDS_RE = /\b(seed\s*phrase|private\s*key|secret\s*key|recovery\s*phrase|mnemonic|keypair|seed\s*words|backup\s*phrase)\b/i;
const SEED_LENGTHS = new Set([12, 15, 18, 21, 24]);

function longestBip39Run(text) {
  const toks = String(text || "").toLowerCase().match(/[a-z]+/g) || [];
  let best = 0, run = 0;
  for (const t of toks) {
    if (BIP39_WORDS.has(t)) { run++; best = Math.max(best, run); } else run = 0;
  }
  return best;
}

function is64ByteKeyToken(tok) {
  if (tok.length >= 80 && tok.length <= 95) {
    const b = base58Decode(tok);
    if (b && b.length === 64) return true;
  }
  if (tok.length >= 86 && tok.length <= 90 && /^[A-Za-z0-9+/=_-]+$/.test(tok)) {
    const b = base64Decode(tok);
    if (b && b.length === 64) return true;
  }
  return false;
}

/**
 * Returns a short kind string when the pasted text looks like a secret, otherwise null.
 * Never returns or logs any part of the input.
 */
export function detectSecret(text) {
  const s = String(text ?? "");
  if (!s.trim()) return null;
  if (JSON_KEY_ARRAY_RE.test(s)) {
    const m = JSON_KEY_ARRAY_RE.exec(s)[0];
    const nums = m.match(/\d{1,3}/g) || [];
    if ((nums.length === 64 || nums.length === 32) && nums.every((n) => Number(n) <= 255)) return "json-keypair";
  }
  const words = s.trim().split(/[\s,;]+/).filter(Boolean);
  // Solana CLI keypair file pasted as JSON text: {"...":[ ... 64 numbers ... ]} is covered above.
  for (const hm of s.matchAll(HEX_KEY_RE)) {
    const tok = hm[0];
    const before = s.slice(Math.max(0, hm.index - 12), hm.index).toLowerCase();
    const bare = tok.replace(/^0x/i, "");
    // A 32-byte Solana address is also 64 hex chars in rare hex form; EVM calldata is longer than 64 hex.
    if (bare.length === 128) return "hex-private-key";
    if (/calldata|data\s*[:=]\s*$/.test(before) && /^0x/i.test(tok) === false && false) continue;
    return "hex-private-key";
  }
  const run = longestBip39Run(s);
  if (run >= 12) return "seed-phrase";
  if (words.length >= 12 && SEED_LENGTHS.has(words.length) && words.every((w) => /^[a-z]+$/i.test(w))) {
    const bip = words.filter((w) => BIP39_WORDS.has(w.toLowerCase())).length;
    if (bip >= Math.ceil(words.length * 0.75)) return "seed-phrase";
  }
  if (SECRET_WORDS_RE.test(s)) {
    const rest = s.replace(new RegExp(SECRET_WORDS_RE.source, "gi"), " ");
    const bip = (rest.toLowerCase().match(/[a-z]+/g) || []).filter((w) => BIP39_WORDS.has(w)).length;
    if (bip >= 6) return "seed-phrase";
    if (/(?<![0-9A-Za-z])(?:0x)?[0-9a-fA-F]{40,}(?![0-9A-Za-z])/.test(rest)) return "private-key";
    const keyTok = rest.split(/[\s,;:=]+/).some((t) => is64ByteKeyToken(t) || (t.length >= 80 && t.length <= 95 && base58Decode(t)));
    if (keyTok) return "private-key";
  }
  const toks = s.split(/[\s,;]+/).filter(Boolean);
  if (toks.some((t) => is64ByteKeyToken(t.replace(/^["'\[]+|["'\]]+$/g, "")))) return "base58-private-key";
  return null;
}

function stopResult(kind) {
  return {
    kind: "secret", secretKind: kind, level: PASTE_LEVEL.STOP, title: STOP_MESSAGE,
    plain: "That looks like a wallet secret. Anyone who has it can take everything in the wallet. I did not check it, show it, save it or send it anywhere. Clear your clipboard too (copy some normal text).",
    details: ["Detected: " + ({ "seed-phrase": "recovery / seed phrase (12-24 words)", "hex-private-key": "private key in hex (32 or 64 bytes)",
      "json-keypair": "Solana keypair file (list of 64 numbers)", "base58-private-key": "private key in base58 (64 bytes)", "private-key": "private key" }[kind] || "wallet secret"),
      "The pasted text is not repeated here on purpose.",
      "If this was a real secret, move your funds to a new wallet with a new seed phrase."],
    items: [],
  };
}

// ---------------------------------------------------------------- 2) EVM calldata
export const EVM_SELECTORS = Object.freeze({
  "095ea7b3": { name: "approve", danger: true },
  "a22cb465": { name: "setApprovalForAll", danger: true },
  "d505accf": { name: "permit", danger: true },
  "23b872dd": { name: "transferFrom", danger: true },
  "ac9650d8": { name: "multicall", danger: false },
  "5ae401dc": { name: "multicall (with deadline)", danger: false },
  "1f0464d1": { name: "multicall (with previous blockhash)", danger: false },
  "39509351": { name: "increaseAllowance", danger: true },
  "a9059cbb": { name: "transfer", danger: false },
  "42842e0e": { name: "safeTransferFrom (NFT)", danger: true },
  "b88d4fde": { name: "safeTransferFrom (NFT, with data)", danger: true },
  "f242432a": { name: "safeTransferFrom (multi-token NFT)", danger: true },
  "x2b67b570": { name: "permit (NFT)", danger: true },
  "30adf81f": { name: "permit (Permit2, single)", danger: true },
  "2a2d80d1": { name: "permit (Permit2, batch)", danger: true },
  "36c78516": { name: "transferFrom (Permit2)", danger: true },
  "0a211a70": { name: "transferFrom (Permit2, batch)", danger: true },
  "87517c45": { name: "approve (Permit2)", danger: true },
  "d0e30db0": { name: "deposit (wrap ETH)", danger: false },
  "3593564c": { name: "execute (Uniswap Universal Router)", danger: false },
});

const MAX_UINT_RE = /^f{64}$/i;
const word = (data, i) => data.slice(8 + i * 64, 8 + (i + 1) * 64);
const wordAddr = (w) => "0x" + w.slice(24);
const wordBig = (w) => { try { return BigInt("0x" + (w || "0")); } catch { return 0n; } };
const isUnlimited = (w) => { const v = wordBig(w); return v >= (1n << 255n); };
const amountText = (w) => (isUnlimited(w) ? "UNLIMITED (" + short(w, 6) + ")" : wordBig(w).toString());

function looksLikeCalldata(s) {
  const t = s.trim().replace(/\s+/g, "");
  return /^0x[0-9a-fA-F]*$/.test(t) && t.length >= 10 && (t.length - 2) % 2 === 0 && t.length !== 42;
}

function decodeCall(data, depth, out) {
  const sel = data.slice(0, 8).toLowerCase();
  const info = EVM_SELECTORS[sel];
  const name = info ? info.name : "unknown function";
  const pad = "";
  if (sel === "095ea7b3" || sel === "39509351") {
    const spender = wordAddr(word(data, 0)), amt = word(data, 1);
    const unlimited = isUnlimited(amt);
    out.flags.push({ level: unlimited ? "SCAM" : "WARN", text: (sel === "095ea7b3" ? "approve" : "increaseAllowance") + ": "
      + (unlimited ? "gives " + spender + " UNLIMITED permission to spend this token. If that address is a scammer, they can take all of it, even later."
        : "lets " + spender + " spend up to " + amountText(amt) + " (raw units) of this token.") });
    out.details.push(pad + "0x" + sel + " " + name + "(spender=" + spender + ", amount=" + amountText(amt) + ")");
  } else if (sel === "a22cb465") {
    const op = wordAddr(word(data, 0)), approved = wordBig(word(data, 1)) !== 0n;
    out.flags.push({ level: approved ? "SCAM" : "INFO", text: approved
      ? "setApprovalForAll: gives " + op + " permission to move ALL of your NFTs in this collection. This is the #1 NFT drainer trick."
      : "setApprovalForAll: turns OFF permission for " + op + " (this is how you revoke)." });
    out.details.push("0x" + sel + " setApprovalForAll(operator=" + op + ", approved=" + approved + ")");
  } else if (sel === "d505accf") {
    const owner = wordAddr(word(data, 0)), spender = wordAddr(word(data, 1)), val = word(data, 2);
    out.flags.push({ level: "SCAM", text: "permit: an off-chain signature that lets " + spender + " spend " + (isUnlimited(val) ? "an UNLIMITED amount of" : "up to " + amountText(val) + " (raw units) of")
      + " " + owner + "'s tokens. Scam sites use permit signatures to drain wallets without a normal approve." });
    out.details.push("0x" + sel + " permit(owner=" + owner + ", spender=" + spender + ", value=" + amountText(val) + ", deadline=" + wordBig(word(data, 3)) + ")");
  } else if (sel === "23b872dd" || sel === "42842e0e" || sel === "b88d4fde") {
    const from = wordAddr(word(data, 0)), to = wordAddr(word(data, 1));
    out.flags.push({ level: "WARN", text: name + ": moves tokens/NFTs FROM " + from + " TO " + to + ". Only a contract you already approved can do this. Make sure you trust it." });
    out.details.push("0x" + sel + " " + name + "(from=" + from + ", to=" + to + ", id/amount=" + wordBig(word(data, 2)) + ")");
  } else if (sel === "f242432a") {
    const from = wordAddr(word(data, 0)), to = wordAddr(word(data, 1));
    out.flags.push({ level: "WARN", text: name + ": moves NFTs FROM " + from + " TO " + to + "." });
    out.details.push("0x" + sel + " " + name + "(from=" + from + ", to=" + to + ")");
  } else if (["ac9650d8", "5ae401dc", "1f0464d1"].includes(sel)) {
    out.details.push("0x" + sel + " " + name + ": a bundle of several actions in one transaction");
    let inner = [];
    try {
      const base = 8;
      const off = Number(wordBig(sel === "ac9650d8" ? word(data, 0) : word(data, 1))) * 2;
      const arrStart = base + off;
      const n = Number(wordBig(data.slice(arrStart, arrStart + 64)));
      const heads = arrStart + 64;
      for (let i = 0; i < Math.min(n, 25); i++) {
        const o = Number(wordBig(data.slice(heads + i * 64, heads + i * 64 + 64))) * 2;
        const lenPos = heads + o;
        const len = Number(wordBig(data.slice(lenPos, lenPos + 64))) * 2;
        inner.push(data.slice(lenPos + 64, lenPos + 64 + len));
      }
      if (n > 25) out.details.push("  (only the first 25 inner calls are shown)");
    } catch { inner = []; }
    out.flags.push({ level: "WARN", text: "multicall: bundles " + inner.length + " action(s) into one transaction. Scammers hide a bad approve inside a bundle, so check every line below." });
    if (depth < 3) for (const c of inner) if (c.length >= 8) decodeCall(c, depth + 1, out);
  } else if (["30adf81f", "2a2d80d1", "87517c45", "36c78516", "0a211a70", "2b67b570"].includes(sel)) {
    out.flags.push({ level: "SCAM", text: name + ": a signature/permission that lets someone else move your tokens or NFTs. Only continue if you fully trust the site." });
    out.details.push("0x" + sel + " " + name);
  } else if (info) {
    out.flags.push({ level: "INFO", text: name + ": a normal-looking action. Still check the site and the amounts in your wallet before you sign." });
    out.details.push("0x" + sel + " " + name);
  } else {
    out.flags.push({ level: "WARN", text: "Unknown function 0x" + sel + ". This tool cannot tell what it does, so do not sign unless you trust the site and understand it." });
    out.details.push("0x" + sel + " unknown selector, " + ((data.length - 8) / 2) + " bytes of arguments");
  }
}

export function decodeEvmCalldata(input) {
  const data = input.trim().replace(/\s+/g, "").slice(2).toLowerCase();
  const out = { flags: [], details: [] };
  if (data.length < 8) {
    out.flags.push({ level: "INFO", text: "This hex is too short to be a contract call." });
  } else {
    decodeCall(data, 0, out);
  }
  const level = out.flags.some((f) => f.level === "SCAM") ? "SCAM" : out.flags.some((f) => f.level === "WARN") ? "WARN" : "INFO";
  const simple = {
    SCAM: "Danger! This transaction gives someone else permission to take your tokens or NFTs. Only sign it if you started it yourself on a site you fully trust.",
    WARN: "Be careful. This transaction can move tokens or give permissions. Read every line before you sign.",
    INFO: "Nothing obviously dangerous was decoded, but always read your wallet's preview before signing.",
  }[level];
  return { kind: "evm-calldata", level, title: "EVM transaction data (calldata)", plain: simple,
    details: ["Selector: 0x" + data.slice(0, 8) + " · " + ((data.length) / 2) + " bytes", ...out.details, ...out.flags.map((f) => f.level + ": " + f.text)], items: [] };
}

// ---------------------------------------------------------------- 3) Solana transaction
const SOL_PROGRAMS = {
  "11111111111111111111111111111111": "System Program",
  "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA": "Token Program",
  "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb": "Token-2022 Program",
  "ATokenGPvbdGVxr1b2hvZbsiqW5xWH25efTNsLJA8knL": "Associated Token Program",
  "BPFLoaderUpgradeab1e11111111111111111111111": "BPF Upgradeable Loader",
  "BPFLoader2111111111111111111111111111111111": "BPF Loader 2",
  "BPFLoader1111111111111111111111111111111111": "BPF Loader",
  "ComputeBudget111111111111111111111111111111": "Compute Budget",
  "MemoSq4gqABAXKb96qnH8TysNcWxMyWCqXgDLGmfcHr": "Memo Program",
  "Memo1UhkJRfHyvLMcVucJwxXeuD728EqVDDwQDxFMNo": "Memo Program v1",
};

function readShortVec(b, off) {
  let len = 0, shift = 0, size = 0;
  for (;;) {
    if (off + size >= b.length || size >= 3) return null;
    const v = b[off + size];
    len |= (v & 0x7f) << shift;
    size++;
    if ((v & 0x80) === 0) break;
    shift += 7;
  }
  return { len, size };
}

export function parseSolanaTransaction(bytes) {
  try {
    let off = 0;
    const sv = readShortVec(bytes, off);
    if (!sv || sv.len < 1 || sv.len > 16) return null;
    const sigCount = sv.len;
    off += sv.size + 64 * sigCount;
    if (off >= bytes.length) return null;
    let version = "legacy";
    if (bytes[off] & 0x80) { version = "v" + (bytes[off] & 0x7f); off += 1; }
    if (off + 3 > bytes.length) return null;
    const numSigners = bytes[off];
    off += 3;
    const ka = readShortVec(bytes, off);
    if (!ka || ka.len < 1 || ka.len > 256) return null;
    off += ka.size;
    const keys = [];
    for (let i = 0; i < ka.len; i++) { if (off + 32 > bytes.length) return null; keys.push(base58Encode(bytes.slice(off, off + 32))); off += 32; }
    if (off + 32 > bytes.length) return null;
    off += 32; // blockhash
    const ic = readShortVec(bytes, off);
    if (!ic || ic.len < 1 || ic.len > 64) return null;
    off += ic.size;
    const ixs = [];
    for (let i = 0; i < ic.len; i++) {
      if (off >= bytes.length) return null;
      const pid = bytes[off++];
      const ac = readShortVec(bytes, off); if (!ac) return null; off += ac.size;
      if (off + ac.len > bytes.length) return null;
      const accs = [...bytes.slice(off, off + ac.len)]; off += ac.len;
      const dl = readShortVec(bytes, off); if (!dl) return null; off += dl.size;
      if (off + dl.len > bytes.length) return null;
      const data = bytes.slice(off, off + dl.len); off += dl.len;
      if (pid >= keys.length && version === "legacy") return null;
      ixs.push({ program: keys[pid] || "(lookup table #" + pid + ")", accounts: accs.map((a) => keys[a] || "(lookup #" + a + ")"), data });
    }
    if (numSigners < 1) return null;
    return { version, sigCount, keys, ixs, trailing: bytes.length - off };
  } catch { return null; }
}

const le32 = (d, o) => (d[o] | (d[o + 1] << 8) | (d[o + 2] << 16) | (d[o + 3] << 24)) >>> 0;
const le64 = (d, o) => { let v = 0n; for (let i = 7; i >= 0; i--) v = (v << 8n) | BigInt(d[o + i] || 0); return v; };
const AUTH_TYPES = ["minting new tokens (MintTokens)", "who can freeze it (FreezeAccount)", "the owner of the token account (AccountOwner)", "closing the account (CloseAccount)"];

function analyzeSolIx(ix, out, n) {
  const p = ix.program, d = ix.data, tag = "Instruction " + n + ": ";
  const progName = SOL_PROGRAMS[p] || null;
  if (p === "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA" || p === "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb") {
    const op = d[0];
    if (op === 6 || op === 13) {
      const t = d[1];
      const none = op === 6 ? d[2] === 0 : d[2] === 0;
      const newAuth = op === 6 ? (none ? null : base58Encode(d.slice(3, 35))) : (none ? null : base58Encode(d.slice(3, 35)));
      out.flags.push({ level: "SCAM", text: tag + "SetAuthority changes who controls " + (AUTH_TYPES[t] || "authority type " + t) + (newAuth ? " to " + newAuth : " (removes it)")
        + ". Giving away your account's owner lets a scammer move or freeze your tokens later. Real apps almost never ask for this." });
    } else if (op === 4 || op === 13 - 0 && false) {
      const amt = le64(d, 1);
      out.flags.push({ level: "SCAM", text: tag + "Approve lets " + (ix.accounts[1] || "another wallet") + " spend " + (amt >= (1n << 63n) ? "a HUGE amount of" : amt + " (raw units) of") + " your tokens without asking you again." });
    } else if (op === 13) {
      const amt = le64(d, 1);
      out.flags.push({ level: "SCAM", text: tag + "ApproveChecked lets " + (ix.accounts[2] || "another wallet") + " spend " + amt + " (raw units) of your tokens without asking you again." });
    } else if (op === 3 || op === 12) {
      out.flags.push({ level: "WARN", text: tag + "Token transfer of " + (op === 3 ? le64(d, 1) : le64(d, 1)) + " (raw units). Check the token, the amount and where it goes." });
    } else if (op === 9) {
      out.flags.push({ level: "WARN", text: tag + "CloseAccount closes a token account and sends its leftover SOL to another address." });
    } else {
      out.flags.push({ level: "INFO", text: tag + (progName || "Token") + " instruction #" + op + "." });
    }
    out.details.push(tag + (progName || p) + " opcode " + op + " data=" + hex(d.slice(0, 40)));
  } else if (p === "11111111111111111111111111111111") {
    const op = d.length >= 4 ? le32(d, 0) : -1;
    if (op === 1 || op === 13 || op === 10) {
      const owner = op === 1 ? base58Encode(d.slice(4, 36)) : (ix.accounts[2] || "?");
      out.flags.push({ level: "SCAM", text: tag + "System Assign hands your account over to another program (" + owner + "). After that, the new owner program controls the account. This is a known wallet-drainer trick." });
    } else if (op === 2) {
      const lamports = le64(d, 4);
      out.flags.push({ level: "WARN", text: tag + "SOL transfer of " + (Number(lamports) / 1e9) + " SOL to " + (ix.accounts[1] || "?") + ". Check the address and amount." });
    } else if (op === 11) {
      out.flags.push({ level: "WARN", text: tag + "Transfer SOL with seed." });
    } else if (op === 8) {
      const owner = base58Encode(d.slice(12, 44));
      out.flags.push({ level: "SCAM", text: tag + "Allocate + Assign style instruction (owner " + owner + ")." });
    } else if (op === 0 || op === 3) {
      const owner = base58Encode(d.slice(op === 0 ? 12 : 52, op === 0 ? 44 : 84));
      if (owner !== "11111111111111111111111111111111" && !owner.startsWith("Token")) {
        out.flags.push({ level: "WARN", text: tag + "Creates an account owned by program " + owner + "." });
      } else out.flags.push({ level: "INFO", text: tag + "Create account." });
    } else {
      out.flags.push({ level: "INFO", text: tag + "System Program instruction #" + op + "." });
    }
    out.details.push(tag + "System Program opcode " + op + " data=" + hex(d.slice(0, 44)));
  } else if (/^BPFLoader/.test(p)) {
    out.flags.push({ level: "SCAM", text: tag + "talks to the " + progName + " (" + p + "). Normal users never need this; it can deploy or upgrade programs. Do not sign." });
    out.details.push(tag + p + " data=" + hex(d.slice(0, 20)));
  } else if (p === "ComputeBudget111111111111111111111111111111" || p.startsWith("Memo")) {
    out.details.push(tag + progName);
  } else {
    out.flags.push({ level: "WARN", text: tag + "uses program " + p + (progName ? " (" + progName + ")" : "") + ", which this tool cannot fully read. Check it on a transaction preview before signing." });
    out.details.push(tag + "program " + p + " data=" + hex(d.slice(0, 30)));
  }
}

export function decodeSolanaTransaction(bytes, encoding) {
  const tx = parseSolanaTransaction(bytes);
  if (!tx) return null;
  const out = { flags: [], details: [] };
  tx.ixs.forEach((ix, i) => analyzeSolIx(ix, out, i + 1));
  const level = out.flags.some((f) => f.level === "SCAM") ? "SCAM" : out.flags.some((f) => f.level === "WARN") ? "WARN" : "INFO";
  const plain = {
    SCAM: "Danger! This Solana transaction changes who controls your account or lets someone else spend your tokens. Do NOT sign it unless you are 100% sure.",
    WARN: "Be careful. This Solana transaction moves funds or uses a program this tool cannot fully read. Check every detail in your wallet before signing.",
    INFO: "Nothing obviously dangerous was decoded, but always read your wallet's preview before signing.",
  }[level];
  return { kind: "solana-tx", level, title: "Raw Solana transaction (" + encoding + ", " + tx.version + ")", plain,
    details: [tx.ixs.length + " instruction(s), " + tx.keys.length + " account(s), " + tx.sigCount + " signature slot(s)", ...out.details, ...out.flags.map((f) => f.level + ": " + f.text)], items: [] };
}

function trySolanaTx(s) {
  const t = s.trim().replace(/\s+/g, "");
  if (t.length < 80 || t.length > 6000) return null;
  const cands = [];
  if (/^[A-Za-z0-9+/=_-]+$/.test(t) && /[+/=]|^[A-Za-z0-9]+$/.test(t)) { const b = base64Decode(t); if (b) cands.push([b, "base64"]); }
  if (/^[1-9A-HJ-NP-Za-km-z]+$/.test(t)) { const b = base58Decode(t); if (b) cands.push([b, "base58"]); }
  for (const [b, enc] of cands) {
    const r = decodeSolanaTransaction(b, enc);
    if (r) return r;
  }
  return null;
}

// ---------------------------------------------------------------- 4) addresses
const BURN_ADDRESSES = new Set([
  "1nc1nerator11111111111111111111111111111111",
  "11111111111111111111111111111111",
  "0x0000000000000000000000000000000000000000",
  "0x000000000000000000000000000000000000dead",
]);

export function classifyAddress(tok) {
  const t = tok.trim();
  if (/^0x[0-9a-fA-F]{40}$/.test(t)) return { chain: "EVM", address: t, checksumMixed: /[a-f]/.test(t.slice(2)) && /[A-F]/.test(t.slice(2)) };
  if (/^[1-9A-HJ-NP-Za-km-z]{32,44}$/.test(t)) {
    const b = base58Decode(t);
    if (b && b.length === 32) return { chain: "Solana", address: t };
  }
  return null;
}

function poisonDiff(a, b) {
  const x = a.address, y = b.address;
  if (a.chain !== b.chain) return null;
  const xl = a.chain === "EVM" ? x.toLowerCase() : x, yl = b.chain === "EVM" ? y.toLowerCase() : y;
  if (xl === yl) return { same: true };
  let p = 0;
  while (p < xl.length && p < yl.length && xl[p] === yl[p]) p++;
  let s = 0;
  while (s < xl.length - p && s < yl.length - p && xl[xl.length - 1 - s] === yl[yl.length - 1 - s]) s++;
  const strip = a.chain === "EVM" ? 2 : 0;
  const pre = Math.max(0, p - strip), suf = s;
  return { same: false, prefix: pre, suffix: suf, poisoning: pre >= 3 && suf >= 3, a: x, b: y };
}

function checkAddresses(text) {
  const toks = text.split(/[\s,;"'()<>]+/).map((t) => t.replace(/[.!?]+$/, "")).filter(Boolean);
  const found = [];
  for (const t of toks) {
    const c = classifyAddress(t);
    if (c && !found.some((f) => f.address === c.address)) found.push(c);
    else if (/^0x[0-9a-fA-F]+$/.test(t) && t.length !== 42 && t.length > 2) found.push({ chain: "EVM", address: t, invalid: "An EVM address is 0x + 40 hex characters; this one has " + (t.length - 2) + "." });
  }
  if (!found.length) return null;
  const details = [], flags = [];
  for (const f of found) {
    if (f.invalid) { flags.push("WARN"); details.push(f.address.slice(0, 60) + ": " + f.invalid); continue; }
    const burn = BURN_ADDRESSES.has(f.chain === "EVM" ? f.address.toLowerCase() : f.address);
    details.push(f.chain + " address " + f.address + (burn ? " — BURN / system address" : " — format looks valid"));
    if (burn) { flags.push("WARN"); details.push("This is a burn address (or the Solana System Program). Tokens sent here are gone forever, and it is not a person's wallet."); }
  }
  let level = flags.includes("WARN") ? "WARN" : "INFO";
  let plain = found.length === 1
    ? "This looks like a " + found[0].chain + " wallet address with a valid format. A valid format does NOT mean it is safe or that it belongs to who you think."
    : "Found " + found.length + " addresses.";
  const valid = found.filter((f) => !f.invalid);
  if (valid.length >= 2) {
    for (let i = 0; i < valid.length; i++) for (let j = i + 1; j < valid.length; j++) {
      const d = poisonDiff(valid[i], valid[j]);
      if (!d) continue;
      if (d.same) { details.push("The two addresses are the same."); continue; }
      if (d.poisoning) {
        level = "SCAM";
        plain = "Address poisoning! These two addresses start and end the same, but the middle is different. Scammers send tiny transactions from a lookalike address so you copy the wrong one from your history. Always compare the WHOLE address.";
        details.push("Compare: " + d.a + "  vs  " + d.b + " — first " + d.prefix + " and last " + d.suffix + " characters match, middle differs.");
      } else {
        details.push("The addresses are different (matching start: " + d.prefix + ", matching end: " + d.suffix + ").");
        if (level === "INFO") plain = "These addresses are different. Always compare the whole address, not just the start and end.";
      }
    }
  }
  if (found.some((f) => f.invalid) && valid.length === 0) plain = "This does not have the right length for a wallet address. Check for missing or extra characters.";
  return { kind: "address", level, title: "Wallet address check", plain, details, items: [] };
}

// ---------------------------------------------------------------- 5) links / invites
const CLICKFIX = [
  [/\bwin(?:dows)?\s*(?:key)?\s*\+\s*r\b|press\s+(?:the\s+)?(?:win(?:dows)?|\u229e)\s*(?:key)?\s*(?:\+|and)\s*r/i, "asks you to press Windows + R (the Run box)"],
  [/paste\s+(?:it\s+|this\s+|the\s+command\s+)?(?:in|into)\s+(?:the\s+)?(?:run|terminal|powershell|command\s*prompt|cmd)|(?:ctrl|cmd|command)\s*\+\s*v\s*(?:,|and|then)?\s*(?:press\s+)?enter|copy\s+(?:the\s+|this\s+)?(?:command|code|fix)\b.{0,40}\bpaste/i, "asks you to paste and run a command"],
  [/powershell(?:\.exe)?\s+-(?:e|en|enc|encodedcommand|w|nop|ep|c|command)\b|\bmshta\b|\bcmd(?:\.exe)?\s+\/c\b|curl\s+[^\n]{0,120}\|\s*(?:ba)?sh\b|\biex\s*\(|invoke-expression|\bosascript\b/i, "contains a command that downloads or runs code"],
  [/verify\s+(?:that\s+)?you(?:'re| are)\s+(?:a\s+)?human|i(?:'m| am)\s+not\s+a\s+robot|click\s+(?:the\s+)?(?:fix|repair)\b/i, "uses a fake 'verify you are human' step"],
  [/(?:audio|camera|microphone|mic|video|sdk|plugin|software|driver|codec)\s+(?:sdk\s+)?(?:is\s+)?(?:update|upgrade|fix|install(?:er)?|out\s+of\s+date|outdated)|(?:update|install|download)\s+(?:the\s+|your\s+)?(?:required\s+|latest\s+)?(?:audio|camera|sdk|plugin|driver|codec|zoom|teams|webex)\b|(?:update|install)\s+required/i, "talks about an audio/camera/SDK 'update' or installer"],
];

function refang(text) {
  return String(text || "").replace(/hxxps:\/\//gi, "https://").replace(/hxxp:\/\//gi, "http://")
    .replace(/\[\.\]|\(\.\)|\{\.\}/g, ".").replace(/\u3002|\uff0e|\uff61/g, ".");
}

export function extractLinks(text) {
  const s = refang(text);
  const re = /(?:(?:https?|ftp):\/\/[^\s<>"'|]+)|(?:\b(?:[a-z0-9\u0080-\uffff](?:[a-z0-9\u0080-\uffff-]{0,62})\.)+(?:xn--[a-z0-9-]{2,59}|[a-z\u0080-\uffff]{2,24})\b(?::\d{1,5})?(?:\/[^\s<>"'|]*)?)|(?:\b(?:0x[0-9a-f]+|\d{1,10})(?:\.(?:0x[0-9a-f]+|\d{1,10})){0,3}\b(?::\d{1,5})?(?:\/[^\s<>"']*)?)|\[(?:[0-9a-f:.]{2,45})\]/gi;
  const out = [], seen = new Set();
  for (const m of s.matchAll(re)) {
    let u = m[0].replace(/[.,;:!?)]}>'"]+$/, "");
    if (!u) continue;
    const core = u.replace(/^(?:https?|ftp):\/\//i, "");
    const host = core.split(/[/?#]/)[0];
    if (/^0x[0-9a-f]+$/i.test(u) && u.length - 2 >= 32) continue; // EVM wallet address, not a link
    if (/^(?:0x[0-9a-f]+|\d+)(?:\.(?:0x[0-9a-f]+|\d+))*$/i.test(host)) {
      // numbers: only keep clear addresses (disguised IPs), skip versions like 1.0.3 and times like 12.30
      const parts = host.split(".");
      const clear = /^0x/i.test(host) || parts.some((p) => /^0x/i.test(p)) || parts.length === 4 || /^\d{8,10}$/.test(host)
        || (parts.length >= 2 && parts.some((p) => p.length > 1 && p.startsWith("0")));
      if (!clear) continue;
      if (parts.length < 4 && !u.includes("://") && !u.includes("/") && !/^0x/i.test(host) && !parts.some((p) => /^0x/i.test(p) || (p.length > 1 && p.startsWith("0")))) continue;
    } else if (!u.includes("://")) {
      const tld = host.split(".").pop().toLowerCase();
      if (!u.includes("/") && /^(exe|msi|dmg|pkg|zip|rar|pdf|txt|png|jpg|jpeg|gif|mp4|doc|docx|js|json|csv)$/.test(tld)) continue;
    }
    const k = u.toLowerCase();
    if (!seen.has(k)) { seen.add(k); out.push(u); }
    if (out.length >= 25) break;
  }
  return out;
}

/** Parse an IPv4 literal the way browsers/inet_aton do. Returns { ip, canonical } or null. */
export function parseIpv4Loose(host) {
  const h = String(host || "").toLowerCase();
  if (!/^(?:0x[0-9a-f]*|[0-9]+)(?:\.(?:0x[0-9a-f]*|[0-9]+)){0,3}$/.test(h)) return null;
  const parts = h.split(".");
  const nums = [];
  for (const p of parts) {
    let n;
    if (p.startsWith("0x")) n = p.length === 2 ? 0 : parseInt(p.slice(2), 16);
    else if (p.length > 1 && p.startsWith("0")) n = parseInt(p, 8);
    else n = parseInt(p, 10);
    if (!Number.isFinite(n) || n < 0) return null;
    nums.push(n);
  }
  const k = nums.length;
  for (let i = 0; i < k - 1; i++) if (nums[i] > 255) return null;
  if (nums[k - 1] >= Math.pow(256, 5 - k)) return null;
  let v = nums[k - 1];
  for (let i = 0; i < k - 1; i++) v += nums[i] * Math.pow(256, 3 - i);
  const ip = [(v / 16777216) & 255, (v / 65536) & 255, (v / 256) & 255, v & 255].join(".");
  const canonical = k === 4 && parts.every((p, i) => p === String(nums[i]) && String(Number(p)) === p) && ip === h;
  return { ip, canonical };
}

function hostOfLink(u) {
  let s = u.replace(/^(?:https?|ftp):\/\//i, "");
  s = s.split(/[/?#]/)[0];
  let userinfo = null;
  if (s.includes("@")) { userinfo = s.slice(0, s.lastIndexOf("@")); s = s.slice(s.lastIndexOf("@") + 1); }
  if (s.startsWith("[")) return { host: s.slice(0, s.indexOf("]") + 1), userinfo };
  return { host: s.replace(/:\d+$/, ""), userinfo };
}

async function checkLinks(text, db, extraLinks = []) {
  const links = extractLinks(text);
  for (const x of extraLinks) if (!links.includes(x)) links.push(x);
  const lures = CLICKFIX.filter(([re]) => re.test(text)).map(([, d]) => d);
  if (!links.length && !lures.length) return null;
  const items = [];
  let worst = lures.length ? (lures.some((l) => !/update|installer|human/.test(l)) ? "SCAM" : "WARN") : null;
  const rank = { SAFE: 0, OK: 0, INFO: 1, WARN: 2, SCAM: 3 };
  for (const u of links) {
    const { host, userinfo } = hostOfLink(u);
    const notes = [];
    let level;
    const ip4 = host.startsWith("[") ? null : parseIpv4Loose(host);
    if (ip4) {
      level = "WARN";
      notes.push(ip4.canonical ? "Points straight to a number address (" + ip4.ip + ") instead of a website name."
        : "Disguised number address: " + host + " really means " + ip4.ip + ". Real websites and meeting services never write addresses like this.");
      if (/^(127\.|10\.|192\.168\.|0\.|169\.254\.|172\.(1[6-9]|2\d|3[01])\.)/.test(ip4.ip)) notes.push("That is a private/internal address, not a public website.");
    } else if (host.startsWith("[")) {
      level = "WARN";
      notes.push("Points straight to an IPv6 number address instead of a website name.");
    } else {
      const r = await C.checkTarget(u, db);
      level = r.verdict === "NOT_LISTED" ? "INFO" : r.verdict === "NA" ? "INFO" : r.verdict;
      notes.push(r.reason);
      const pathExt = C.meetingDownloadExtsV110 ? C.meetingDownloadExtsV110(u.replace(/^[^/]*\/\/[^/]*/, "").split(/[?#]/)[0], (u.split("?")[1] || "")) : [];
      if (pathExt.length && !r.meetingLookalike) { notes.push("Links straight to a downloadable program/archive file (." + pathExt.join(", .") + "). Only install apps from the official site or app store."); if (rank[level] < 2) level = "WARN"; }
      try {
        const h = C.normalizeHost(new URL(/^https?:\/\//i.test(u) ? u : "https://" + u).hostname);
        const m = C.meetingLookalikeV110(h, "", "");
        if (m.weak && level === "INFO") notes.push("Note: " + m.reason + ". Make sure it is the real site.");
      } catch { /* ignore */ }
    }
    if (userinfo) { notes.push("The link has text before an '@'. Browsers ignore that part and open the site AFTER the '@' (" + defang(host) + ")."); level = "SCAM"; }
    if (/^http:\/\//i.test(u)) notes.push("Uses plain http:// instead of https://.");
    if (worst === null || rank[level] > rank[worst]) worst = level;
    items.push({ link: defang(u), level, notes });
  }
  const plain = {
    SCAM: "Danger! This looks like a scam or a 'ClickFix' trick. Do not open the link, and never paste or run a command because a website or invite tells you to.",
    WARN: "Be careful. Something here looks fake or risky. Do not download anything or type your password.",
    INFO: "Not on our scam list, but unknown is not the same as safe. Check the spelling of the address before you continue.",
    SAFE: "The link goes to an official or trusted site.",
    OK: "The link goes to an official or trusted site.",
  }[worst];
  const details = lures.map((l) => "Message " + l + ".");
  return { kind: "links", level: worst, title: links.length ? "Link / invite check (" + links.length + " link" + (links.length === 1 ? "" : "s") + ")" : "Message check", plain, details, items };
}

// ---------------------------------------------------------------- main entry
/**
 * Check anything pasted into the popup. db = loaded checker database (only needed for links).
 * Returns { kind, level, title, plain, details[], items[] }. The input is never returned.
 */
export async function pasteCheck(text, db) {
  let s = String(text ?? "");
  if (!s.trim()) return { kind: "empty", level: "INFO", title: "Nothing pasted yet", plain: "Paste a link, invite message, wallet address, or unsigned transaction.", details: [], items: [] };
  // 1) secret guard FIRST
  const secret = detectSecret(s);
  if (secret) { s = ""; return stopResult(secret); }
  if (s.length > MAX_PASTE) s = s.slice(0, MAX_PASTE);
  const t = s.trim();

  // 1b) bare disguised number address such as 0x7f000001 / 2130706433 (before the calldata check,
  //     because 0x7f000001 is also 8 hex characters like an EVM selector)
  if (/^(?:0x[0-9a-f]{1,8}|\d{8,10})$/i.test(t)) {
    const ip = parseIpv4Loose(t);
    if (ip && !ip.canonical) return checkLinks(t, db, [t]);
  }

  // 2) EVM calldata
  if (looksLikeCalldata(t)) return decodeEvmCalldata(t.replace(/\s+/g, ""));

  // 3) Solana raw transaction
  if (!/\s/.test(t)) {
    const tx = trySolanaTx(t);
    if (tx) return tx;
  }

  // 4) addresses (only when no link is present)
  let links = extractLinks(t);
  if (!links.length && !/\s/.test(t)) {
    const bare = t.replace(/^[a-z]+:\/\//i, "").split(/[/?#]/)[0];
    const ip = parseIpv4Loose(bare);
    // a bare 0x + 40 hex string is an EVM wallet address, not a disguised IP
    const evmAddr = /^0x[0-9a-f]{40}$/i.test(bare);
    if (ip && !ip.canonical && !evmAddr) links = [t];
  }
  if (!links.length) {
    const addr = checkAddresses(t);
    if (addr) return addr;
    const lures = await checkLinks(t, db);
    if (lures) return lures;
    return { kind: "unknown", level: "INFO", title: "Not recognized", plain: "I could not tell what this is. Paste a link, a meeting invite, a wallet address, EVM calldata (0x...), or a raw Solana transaction.", details: [], items: [] };
  }

  // 5) links / invites
  return checkLinks(t, db, links);
}
