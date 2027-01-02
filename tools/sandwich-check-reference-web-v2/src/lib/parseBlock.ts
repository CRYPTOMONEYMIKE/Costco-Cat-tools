import { KNOWN_PROGRAMS, QUOTE_MINTS, USDC_MINT, WSOL_MINT } from "./constants";
import type {
  ParsedBlock,
  ParsedTx,
  RpcAccountKey,
  RpcBlock,
  RpcBlockTransaction,
  RpcTokenBalance,
  SwapDirection,
  SwapLeg,
  TokenDelta,
} from "./types";

const DUST_UI = 1e-9;

function accountPubkey(key: RpcAccountKey): string {
  return typeof key === "string" ? key : key.pubkey;
}

function accountIsSigner(key: RpcAccountKey, index: number): boolean {
  if (typeof key === "string") return index === 0;
  return Boolean(key.signer);
}

function uiAmount(balance: RpcTokenBalance): number {
  if (typeof balance.uiTokenAmount.uiAmount === "number") {
    return balance.uiTokenAmount.uiAmount;
  }
  const raw = Number(balance.uiTokenAmount.amount);
  const decimals = balance.uiTokenAmount.decimals;
  if (!Number.isFinite(raw)) return 0;
  return raw / 10 ** decimals;
}

function tokenKey(balance: RpcTokenBalance, accounts: string[]): string {
  return accounts[balance.accountIndex] ?? `idx:${balance.accountIndex}`;
}

export function parseRpcTransaction(
  raw: RpcBlockTransaction,
  index: number,
): ParsedTx | null {
  const accountKeysRaw =
    raw.transaction.accountKeys ?? raw.transaction.message?.accountKeys ?? [];
  const loadedWritable = raw.meta?.loadedAddresses?.writable ?? [];
  const loadedReadonly = raw.meta?.loadedAddresses?.readonly ?? [];
  const accountKeys = [
    ...accountKeysRaw.map(accountPubkey),
    ...loadedWritable,
    ...loadedReadonly,
  ];
  const signature = raw.transaction.signatures?.[0];
  if (!signature || accountKeys.length === 0) return null;

  const signers = accountKeysRaw
    .map((key, i) => (accountIsSigner(key, i) ? accountPubkey(key) : null))
    .filter((value): value is string => Boolean(value));
  const feePayer = signers[0] ?? accountKeys[0]!;

  const preBalances = raw.meta?.preBalances ?? [];
  const postBalances = raw.meta?.postBalances ?? [];
  const solDeltaLamports: Record<string, number> = {};
  for (let i = 0; i < accountKeys.length; i += 1) {
    const pre = preBalances[i] ?? 0;
    const post = postBalances[i] ?? 0;
    solDeltaLamports[accountKeys[i]!] = post - pre;
  }

  const preTokens = raw.meta?.preTokenBalances ?? [];
  const postTokens = raw.meta?.postTokenBalances ?? [];
  const merged = new Map<
    string,
    { account: string; owner: string; mint: string; pre: number; post: number; decimals: number }
  >();

  const ingest = (balance: RpcTokenBalance, side: "pre" | "post") => {
    const account = tokenKey(balance, accountKeys);
    const owner = balance.owner ?? "";
    const id = `${account}:${balance.mint}`;
    const current = merged.get(id) ?? {
      account,
      owner,
      mint: balance.mint,
      pre: 0,
      post: 0,
      decimals: balance.uiTokenAmount.decimals,
    };
    if (side === "pre") current.pre = uiAmount(balance);
    else current.post = uiAmount(balance);
    if (owner) current.owner = owner;
    merged.set(id, current);
  };

  for (const balance of preTokens) ingest(balance, "pre");
  for (const balance of postTokens) ingest(balance, "post");

  const tokenDeltas: TokenDelta[] = [];
  for (const entry of merged.values()) {
    const deltaUi = entry.post - entry.pre;
    if (Math.abs(deltaUi) <= DUST_UI) continue;
    tokenDeltas.push({
      account: entry.account,
      owner: entry.owner,
      mint: entry.mint,
      deltaUi,
      decimals: entry.decimals,
    });
  }

  return {
    signature,
    index,
    success: raw.meta?.err == null,
    feePayer,
    signers: signers.length > 0 ? signers : [feePayer],
    accountKeys,
    feeLamports: raw.meta?.fee ?? 0,
    solDeltaLamports,
    tokenDeltas,
  };
}

export function parseRpcBlock(slot: number, block: RpcBlock | null): ParsedBlock | null {
  if (!block || !Array.isArray(block.transactions)) return null;
  const transactions: ParsedTx[] = [];
  for (let i = 0; i < block.transactions.length; i += 1) {
    const parsed = parseRpcTransaction(block.transactions[i]!, i);
    if (parsed) transactions.push(parsed);
  }
  return {
    slot,
    transactions,
    complete: transactions.length === block.transactions.length,
  };
}

function ownerDelta(tx: ParsedTx, owner: string, mint: string): number {
  return tx.tokenDeltas
    .filter((delta) => delta.owner === owner && delta.mint === mint)
    .reduce((sum, delta) => sum + delta.deltaUi, 0);
}

function nativeSolDelta(tx: ParsedTx, owner: string): number {
  return (tx.solDeltaLamports[owner] ?? 0) / 1e9;
}

function traderMints(tx: ParsedTx, trader: string): Map<string, number> {
  const totals = new Map<string, number>();
  for (const delta of tx.tokenDeltas) {
    if (delta.owner !== trader) continue;
    totals.set(delta.mint, (totals.get(delta.mint) ?? 0) + delta.deltaUi);
  }
  const wsol = totals.get(WSOL_MINT) ?? 0;
  const sol = nativeSolDelta(tx, trader);
  // Fee payers always lose a fee; ignore tiny SOL dust unless it looks like a swap.
  if (Math.abs(sol) > 0.00001 || Math.abs(wsol) > DUST_UI) {
    totals.set(WSOL_MINT, wsol + sol);
  }
  return totals;
}

function vaultAccountsFor(tx: ParsedTx, trader: string, mints: Set<string>): string[] {
  const vaults = new Set<string>();
  for (const delta of tx.tokenDeltas) {
    if (!mints.has(delta.mint)) continue;
    if (delta.owner === trader) continue;
    if (!delta.account || KNOWN_PROGRAMS.has(delta.account)) continue;
    vaults.add(delta.account);
  }
  return [...vaults];
}

function poolHintFrom(tx: ParsedTx, vaults: string[]): string {
  const vaultOwners = new Set(
    tx.tokenDeltas
      .filter((delta) => vaults.includes(delta.account) && delta.owner)
      .map((delta) => delta.owner),
  );
  for (const owner of vaultOwners) {
    if (tx.accountKeys.includes(owner) && !KNOWN_PROGRAMS.has(owner)) return owner;
  }
  return vaults[0] ?? tx.accountKeys.find((key) => !KNOWN_PROGRAMS.has(key)) ?? "unknown-pool";
}

function isRoundTripArb(tx: ParsedTx, trader: string, tokenMint: string): boolean {
  const mintDelta = Math.abs(ownerDelta(tx, trader, tokenMint));
  const vaults = tx.tokenDeltas.filter(
    (delta) => delta.mint === tokenMint && delta.owner !== trader,
  );
  const vaultIds = new Set(vaults.map((delta) => delta.account));
  if (vaultIds.size < 2) return false;
  const signs = new Set(vaults.map((delta) => Math.sign(delta.deltaUi)));
  return mintDelta < 1e-6 && signs.has(1) && signs.has(-1);
}

export function extractSwapLegs(tx: ParsedTx, preferredTrader?: string): SwapLeg[] {
  if (!tx.success) return [];
  const traders = preferredTrader
    ? [preferredTrader, tx.feePayer, ...tx.signers]
    : [tx.feePayer, ...tx.signers];
  const uniqueTraders = [...new Set(traders.filter(Boolean))];
  const legs: SwapLeg[] = [];

  for (const trader of uniqueTraders) {
    const totals = traderMints(tx, trader);
    const changed = [...totals.entries()].filter(([, amount]) => Math.abs(amount) > 1e-8);
    if (changed.length < 2) continue;

    const nonQuote = changed.filter(([mint]) => !QUOTE_MINTS.has(mint));
    const quotes = changed.filter(([mint]) => QUOTE_MINTS.has(mint));

    let tokenMint: string;
    let quoteMint: string;
    let tokenAmount: number;
    let quoteAmount: number;
    let direction: SwapDirection;

    if (nonQuote.length >= 1 && quotes.length >= 1) {
      nonQuote.sort((a, b) => Math.abs(b[1]) - Math.abs(a[1]));
      quotes.sort((a, b) => Math.abs(b[1]) - Math.abs(a[1]));
      tokenMint = nonQuote[0]![0];
      quoteMint = quotes[0]![0];
      tokenAmount = Math.abs(nonQuote[0]![1]);
      quoteAmount = Math.abs(quotes[0]![1]);
      direction = nonQuote[0]![1] > 0 ? "buy" : "sell";
    } else if (changed.length >= 2) {
      changed.sort((a, b) => Math.abs(b[1]) - Math.abs(a[1]));
      const gained = changed.find(([, amount]) => amount > 0);
      const spent = changed.find(([, amount]) => amount < 0);
      if (!gained || !spent) continue;
      tokenMint = gained[0];
      quoteMint = spent[0];
      tokenAmount = Math.abs(gained[1]);
      quoteAmount = Math.abs(spent[1]);
      direction = "buy";
    } else {
      continue;
    }

    const mintSet = new Set([tokenMint, quoteMint]);
    const vaultAccounts = vaultAccountsFor(tx, trader, mintSet);
    const usdc = ownerDelta(tx, trader, USDC_MINT);
    const netSol = nativeSolDelta(tx, trader) + ownerDelta(tx, trader, WSOL_MINT);
    const quoteOnly =
      nonQuote.length === 0 &&
      quotes.length >= 2 &&
      quotes.every(([mint]) => QUOTE_MINTS.has(mint));

    legs.push({
      signature: tx.signature,
      index: tx.index,
      trader,
      signers: tx.signers,
      direction,
      tokenMint,
      quoteMint,
      tokenAmount,
      quoteAmount,
      vaultAccounts,
      poolHint: poolHintFrom(tx, vaultAccounts),
      netSol,
      netUsdc: usdc,
      isArbitrage: isRoundTripArb(tx, trader, tokenMint),
      isQuoteOnlyRoute: quoteOnly && nonQuote.length === 0,
    });

    if (!preferredTrader) break;
  }

  return legs;
}

export function samePool(a: SwapLeg, b: SwapLeg): boolean {
  const vaultsA = new Set(a.vaultAccounts);
  const overlap = b.vaultAccounts.filter((vault) => vaultsA.has(vault));
  if (overlap.length > 0) return true;
  return a.poolHint !== "unknown-pool" && a.poolHint === b.poolHint;
}

export function linkedAttacker(front: SwapLeg, back: SwapLeg): boolean {
  if (front.trader === back.trader) return true;
  const frontIds = new Set([front.trader, ...front.signers]);
  return back.signers.some((signer) => frontIds.has(signer)) || frontIds.has(back.trader);
}

