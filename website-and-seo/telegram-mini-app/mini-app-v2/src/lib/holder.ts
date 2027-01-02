import { createHmac, randomBytes, timingSafeEqual } from "node:crypto";
import nacl from "tweetnacl";
import bs58 from "bs58";
import { CCAT_MINT } from "./constants";
import { SourceError } from "./http";
import { isSolanaAddress } from "./solana-address";
import { solanaRpc } from "./solana-rpc";
import { botToken } from "./telegram";

const CHALLENGE_TTL_MS = 5 * 60_000;
const ENTITLEMENT_TTL_MS = 30 * 60_000;
const MAX_NONCES = 5_000;
const MAC_RE = /^[0-9a-f]{64}$/i;

type ChallengeFields = {
  domain: string;
  userId: number;
  address: string;
  nonce: string;
  exp: number;
};

const consumedNonces = new Map<string, number>();

function challengeSecret(): Buffer {
  const token = botToken();
  if (token) return createHmac("sha256", token).update("ccat-holder").digest();
  const g = globalThis as unknown as { __ccatChallengeSecret?: Buffer };
  g.__ccatChallengeSecret ??= randomBytes(32);
  return g.__ccatChallengeSecret;
}

function pruneNonces(now: number): void {
  for (const [nonce, exp] of consumedNonces) {
    if (now > exp) consumedNonces.delete(nonce);
  }
  while (consumedNonces.size >= MAX_NONCES) {
    const oldest = consumedNonces.keys().next().value;
    if (oldest === undefined) break;
    consumedNonces.delete(oldest);
  }
}

function macFor(fields: ChallengeFields): string {
  return createHmac("sha256", challengeSecret())
    .update(`${fields.domain}|${fields.userId}|${fields.address}|${fields.nonce}|${fields.exp}`)
    .digest("hex");
}

export function canonicalChallengeMessage(fields: ChallengeFields, mac: string): string {
  return [
    "Costco Cat holder check",
    "This signature does not send a transaction.",
    `Domain: ${fields.domain}`,
    `User: ${fields.userId}`,
    `Wallet: ${fields.address}`,
    `Nonce: ${fields.nonce}`,
    `Expires: ${fields.exp}`,
    `Mac: ${mac}`,
  ].join("\n");
}

export function issueChallenge(address: string, domain: string, userId: number): { message: string; nonce: string; exp: number } {
  if (!isSolanaAddress(address)) throw new Error("bad address");
  const nonce = randomBytes(16).toString("hex");
  const exp = Date.now() + CHALLENGE_TTL_MS;
  const fields = { domain, userId, address, nonce, exp };
  const mac = macFor(fields);
  return { message: canonicalChallengeMessage(fields, mac), nonce, exp };
}

function parseChallenge(message: string): (ChallengeFields & { mac: string }) | null {
  const lines = message.split("\n");
  if (lines.length !== 8) return null;
  const domain = lines[2]?.startsWith("Domain: ") ? lines[2].slice(8) : "";
  const userRaw = lines[3]?.startsWith("User: ") ? lines[3].slice(6) : "";
  const address = lines[4]?.startsWith("Wallet: ") ? lines[4].slice(8) : "";
  const nonce = lines[5]?.startsWith("Nonce: ") ? lines[5].slice(7) : "";
  const expRaw = lines[6]?.startsWith("Expires: ") ? lines[6].slice(9) : "";
  const mac = lines[7]?.startsWith("Mac: ") ? lines[7].slice(5) : "";
  const userId = Number(userRaw);
  const exp = Number(expRaw);
  if (!domain || !Number.isInteger(userId) || !isSolanaAddress(address) || !nonce || !Number.isFinite(exp) || !mac) {
    return null;
  }
  return { domain, userId, address, nonce, exp, mac };
}

export function verifyChallenge(
  address: string,
  message: string,
  signatureBase58: string,
  expected: { domain: string; userId: number },
): boolean {
  if (!isSolanaAddress(address)) return false;
  // FULLAUDIT 04|1: bound input sizes BEFORE any base58 decoding (decode time grows with length squared)
  if (typeof signatureBase58 !== "string" || signatureBase58.length < 64 || signatureBase58.length > 90) return false;
  if (typeof message !== "string" || message.length > 2048) return false;
  const parsed = parseChallenge(message);
  if (!parsed) return false;
  if (parsed.address !== address) return false;
  if (parsed.domain !== expected.domain || parsed.userId !== expected.userId) return false;
  if (!MAC_RE.test(parsed.mac)) return false;
  if (Date.now() > parsed.exp) return false;
  const fields = {
    domain: parsed.domain,
    userId: parsed.userId,
    address: parsed.address,
    nonce: parsed.nonce,
    exp: parsed.exp,
  };
  const expectedMac = macFor(fields);
  const canonical = canonicalChallengeMessage(fields, expectedMac);
  if (message !== canonical) return false;
  const a = Buffer.from(expectedMac, "hex");
  const b = Buffer.from(parsed.mac, "hex");
  if (a.length !== b.length || !timingSafeEqual(a, b)) return false;
  pruneNonces(Date.now());
  if (consumedNonces.has(parsed.nonce)) return false;
  try {
    const signature = bs58.decode(signatureBase58);
    const pubkey = bs58.decode(address);
    if (signature.length !== 64 || pubkey.length !== 32) return false;
    const ok = nacl.sign.detached.verify(new TextEncoder().encode(message), signature, pubkey);
    if (!ok) return false;
    consumedNonces.set(parsed.nonce, parsed.exp);
    return true;
  } catch {
    return false;
  }
}

export function issueHolderEntitlement(userId: number, address: string): string {
  const exp = Date.now() + ENTITLEMENT_TTL_MS;
  const mac = createHmac("sha256", challengeSecret()).update(`holder|${userId}|${address}|${exp}`).digest("hex");
  return Buffer.from(JSON.stringify({ userId, address, exp, mac }), "utf8").toString("base64url");
}

export function verifyHolderEntitlement(token: string, userId: number): { address: string } | null {
  try {
    const parsed = JSON.parse(Buffer.from(token, "base64url").toString("utf8")) as {
      userId?: unknown;
      address?: unknown;
      exp?: unknown;
      mac?: unknown;
    };
    if (parsed.userId !== userId) return null;
    if (typeof parsed.address !== "string" || !isSolanaAddress(parsed.address)) return null;
    if (typeof parsed.exp !== "number" || Date.now() > parsed.exp) return null;
    if (typeof parsed.mac !== "string" || !MAC_RE.test(parsed.mac)) return null;
    const expected = createHmac("sha256", challengeSecret())
      .update(`holder|${userId}|${parsed.address}|${parsed.exp}`)
      .digest("hex");
    const a = Buffer.from(expected, "hex");
    const b = Buffer.from(parsed.mac, "hex");
    if (a.length !== b.length || !timingSafeEqual(a, b)) return null;
    return { address: parsed.address };
  } catch {
    return null;
  }
}

type TokenAccountsResult = {
  value?: Array<{
    account?: { data?: { parsed?: { info?: { tokenAmount?: { uiAmount?: number | null; amount?: string; decimals?: number } } } } };
  }>;
};

export async function readCcatBalance(address: string): Promise<{ balance: number; holds: boolean }> {
  if (!isSolanaAddress(address)) throw new Error("bad address");
  const body = await solanaRpc("getTokenAccountsByOwner", [address, { mint: CCAT_MINT }, { encoding: "jsonParsed" }]);
  const result = body.result as TokenAccountsResult | undefined;
  if (!result?.value) throw new SourceError();
  let total = 0;
  let holds = false;
  for (const row of result.value) {
    const tokenAmount = row.account?.data?.parsed?.info?.tokenAmount;
    const raw = tokenAmount?.amount;
    if (typeof raw === "string" && /^\d+$/.test(raw) && BigInt(raw) > 0n) holds = true;
    const amount = tokenAmount?.uiAmount;
    if (typeof amount === "number" && Number.isFinite(amount)) total += amount;
  }
  return { balance: total, holds };
}
