import type { Finding } from "./types";

export const SPL_TOKEN_PROGRAM = "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA";
export const TOKEN_2022_PROGRAM = "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb";

export interface ParsedTokenAccount {
  pubkey: string;
  mint: string;
  owner: string;
  program: "spl-token" | "spl-token-2022" | string;
  amountRaw: string;
  uiAmount: string;
  decimals: number;
  delegate: string | null;
  delegatedAmount: string | null;
  closeAuthority: string | null;
}

export interface ParsedMint {
  mint: string;
  permanentDelegate: string | null;
  mintCloseAuthority: string | null;
  symbol?: string;
  name?: string;
}

function asRecord(value: unknown): Record<string, unknown> | null {
  return value !== null && typeof value === "object" ? (value as Record<string, unknown>) : null;
}

function asString(value: unknown): string | null {
  return typeof value === "string" && value.length > 0 ? value : null;
}

export function parseTokenAccounts(rpcResult: unknown, owner: string): ParsedTokenAccount[] {
  const root = asRecord(rpcResult);
  const value = Array.isArray(root?.value) ? root.value : [];
  const accounts: ParsedTokenAccount[] = [];

  for (const entry of value) {
    const item = asRecord(entry);
    const pubkey = asString(item?.pubkey);
    const account = asRecord(item?.account);
    const data = asRecord(account?.data);
    const parsed = asRecord(data?.parsed);
    const info = asRecord(parsed?.info);
    if (!pubkey || !info) continue;

    const tokenAmount = asRecord(info.tokenAmount);
    const delegated = asRecord(info.delegatedAmount);
    accounts.push({
      pubkey,
      mint: asString(info.mint) ?? "unknown-mint",
      owner: asString(info.owner) ?? owner,
      program: asString(data?.program) ?? "spl-token",
      amountRaw: asString(tokenAmount?.amount) ?? "0",
      uiAmount: asString(tokenAmount?.uiAmountString) ?? String(tokenAmount?.uiAmount ?? "0"),
      decimals: typeof tokenAmount?.decimals === "number" ? tokenAmount.decimals : 0,
      delegate: asString(info.delegate),
      delegatedAmount: asString(delegated?.uiAmountString) ?? asString(delegated?.amount),
      closeAuthority: asString(info.closeAuthority),
    });
  }

  return accounts;
}

export function parseMintAccount(mint: string, rpcValue: unknown): ParsedMint | null {
  const value = asRecord(rpcValue);
  const data = asRecord(value?.data);
  const parsed = asRecord(data?.parsed);
  const info = asRecord(parsed?.info);
  if (!info) return null;

  let permanentDelegate: string | null = null;
  let mintCloseAuthority: string | null = null;
  let symbol: string | undefined;
  let name: string | undefined;

  const extensions = Array.isArray(info.extensions) ? info.extensions : [];
  for (const extension of extensions) {
    const ext = asRecord(extension);
    const state = asRecord(ext?.state);
    if (ext?.extension === "permanentDelegate") {
      permanentDelegate = asString(state?.delegate);
    }
    if (ext?.extension === "mintCloseAuthority") {
      mintCloseAuthority = asString(state?.closeAuthority);
    }
    if (ext?.extension === "tokenMetadata") {
      symbol = asString(state?.symbol) ?? undefined;
      name = asString(state?.name) ?? undefined;
    }
  }

  return { mint, permanentDelegate, mintCloseAuthority, symbol, name };
}

export function findingsFromSolanaAccounts(
  owner: string,
  accounts: ParsedTokenAccount[],
  mints: Map<string, ParsedMint>,
): { findings: Finding[]; emptyReclaimableCount: number; notes: string[] } {
  const findings: Finding[] = [];
  const notes: string[] = [];
  let emptyReclaimableCount = 0;
  const seenPermanent = new Set<string>();
  const seenMintClose = new Set<string>();

  for (const account of accounts) {
    const tokenLabel = mints.get(account.mint)?.symbol ?? shortenMint(account.mint);

    if (account.delegate) {
      findings.push({
        id: `sol-delegate-${account.pubkey}`,
        severity: "danger",
        title: "Someone else can move tokens from this account",
        plainEnglish: `A delegate is allowed to spend ${account.delegatedAmount ?? "some"} of your ${tokenLabel} tokens without asking you again. If you do not recognize that delegate, revoke it in your wallet.`,
        receipts: [
          { label: "Token account", value: account.pubkey },
          { label: "Mint", value: account.mint },
          { label: "Delegate", value: account.delegate },
          { label: "Delegated amount", value: account.delegatedAmount ?? "unknown" },
          { label: "Program", value: account.program },
        ],
      });
    }

    if (account.closeAuthority && account.closeAuthority !== owner) {
      findings.push({
        id: `sol-close-${account.pubkey}`,
        severity: "danger",
        title: "Someone else can close this token account",
        plainEnglish: `A close authority other than you is set on a ${tokenLabel} account. That address may be able to close the account and take leftover rent. This is a common trap.`,
        receipts: [
          { label: "Token account", value: account.pubkey },
          { label: "Mint", value: account.mint },
          { label: "Close authority", value: account.closeAuthority },
          { label: "Owner", value: owner },
        ],
      });
    }

    const mint = mints.get(account.mint);
    if (mint?.permanentDelegate && !seenPermanent.has(account.mint)) {
      seenPermanent.add(account.mint);
      findings.push({
        id: `sol-perm-${account.mint}`,
        severity: "danger",
        title: "This Token-2022 mint has a permanent delegate",
        plainEnglish: `The ${mint.symbol ?? tokenLabel} token has a permanent delegate. That address can move or burn these tokens from any holder, including you. Some regulated coins do this on purpose. A random new token with this setting is a trap.`,
        receipts: [
          { label: "Mint", value: account.mint },
          { label: "Permanent delegate", value: mint.permanentDelegate },
          { label: "Token name", value: mint.name ?? "unknown" },
          { label: "Symbol", value: mint.symbol ?? "unknown" },
        ],
      });
    }

    if (mint?.mintCloseAuthority && !seenMintClose.has(account.mint)) {
      seenMintClose.add(account.mint);
      findings.push({
        id: `sol-mint-close-${account.mint}`,
        severity: "caution",
        title: "This Token-2022 mint can be closed by an authority",
        plainEnglish: `The ${mint.symbol ?? tokenLabel} mint has a close authority. After supply is gone, that authority can close the mint. Treat unknown tokens with this setting carefully.`,
        receipts: [
          { label: "Mint", value: account.mint },
          { label: "Mint close authority", value: mint.mintCloseAuthority },
        ],
      });
    }

    const isEmpty = account.amountRaw === "0";
    const isNative = account.mint === "So11111111111111111111111111111111111111112";
    if (isEmpty && !isNative && !account.delegate) {
      emptyReclaimableCount += 1;
    }
  }

  if (emptyReclaimableCount > 0) {
    notes.push(
      `${emptyReclaimableCount} empty token account${emptyReclaimableCount === 1 ? "" : "s"} can usually be closed in your wallet to reclaim a little SOL rent. This is housekeeping, not a drain by itself.`,
    );
  }

  if (accounts.length === 0) {
    notes.push("No SPL or Token-2022 token accounts were found for this public address.");
  }

  return { findings, emptyReclaimableCount, notes };
}

function shortenMint(mint: string): string {
  if (mint.length <= 10) return mint;
  return `${mint.slice(0, 4)}…${mint.slice(-4)}`;
}
