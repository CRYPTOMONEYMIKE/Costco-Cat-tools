import {
  DUST_USD_LIMIT,
  LAMPORTS_PER_SOL,
  SPL_TOKEN_PROGRAM,
  STANDARD_ATA_LAMPORTS,
  TOKEN_2022_PROGRAM,
} from "./constants";

export type TokenProgramKind = "spl-token" | "token-2022";

export interface TokenAccountInput {
  pubkey: string;
  programId: string;
  mint: string;
  amount: string;
  decimals: number;
  uiAmount: number | null;
  state: string;
  lamports?: number | null;
  isNative?: boolean;
}

export interface ClassifiedAccount extends TokenAccountInput {
  program: TokenProgramKind;
  lamportsExact: number;
  rawAmount: bigint;
  frozen: boolean;
  empty: boolean;
  usdValue: number | null;
}

export interface RentReport {
  emptyCloseable: ClassifiedAccount[];
  frozenEmpty: ClassifiedAccount[];
  frozenWithBalance: ClassifiedAccount[];
  dust: ClassifiedAccount[];
  held: ClassifiedAccount[];
  wrappedSol: ClassifiedAccount[];
  splEmptyCloseable: number;
  token2022EmptyCloseable: number;
  frozenCount: number;
  recoverableLamports: number;
  recoverableSol: number;
  recoverableUsd: number;
  dustCount: number;
}

export function programKind(programId: string): TokenProgramKind {
  if (programId === TOKEN_2022_PROGRAM) return "token-2022";
  return "spl-token";
}

export function accountLamports(account: Pick<TokenAccountInput, "lamports">): number {
  if (typeof account.lamports === "number" && Number.isFinite(account.lamports) && account.lamports > 0) {
    return Math.floor(account.lamports);
  }
  return STANDARD_ATA_LAMPORTS;
}

export function lamportsToSol(lamports: number): number {
  return lamports / LAMPORTS_PER_SOL;
}

export function formatSol(lamports: number, digits = 6): string {
  return lamportsToSol(lamports).toFixed(digits);
}

export function formatUsd(value: number): string {
  return value.toLocaleString("en-US", {
    style: "currency",
    currency: "USD",
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
}

function rawAmountOf(amount: string): bigint {
  try {
    return BigInt(amount || "0");
  } catch {
    return BigInt(0);
  }
}

function uiAmountOf(account: TokenAccountInput, raw: bigint): number {
  if (typeof account.uiAmount === "number" && Number.isFinite(account.uiAmount)) {
    return account.uiAmount;
  }
  const decimals = Number.isFinite(account.decimals) ? account.decimals : 0;
  return Number(raw) / 10 ** decimals;
}

export function classifyAccount(
  account: TokenAccountInput,
  priceByMint: Record<string, number> = {},
): ClassifiedAccount {
  const rawAmount = rawAmountOf(account.amount);
  const uiAmount = uiAmountOf(account, rawAmount);
  const price = priceByMint[account.mint];
  const usdValue =
    typeof price === "number" && Number.isFinite(price) && price >= 0 ? uiAmount * price : null;
  return {
    ...account,
    program: programKind(account.programId),
    lamportsExact: accountLamports(account),
    rawAmount,
    frozen: account.state === "frozen",
    empty: rawAmount === BigInt(0),
    uiAmount,
    usdValue,
  };
}

export function isDustAccount(account: ClassifiedAccount): boolean {
  if (account.empty || account.isNative) return false;
  if (account.usdValue !== null) return account.usdValue < DUST_USD_LIMIT;
  const ui = account.uiAmount ?? 0;
  return ui > 0 && ui < 1;
}

export function buildRentReport(
  accounts: TokenAccountInput[],
  solUsd: number,
  priceByMint: Record<string, number> = {},
): RentReport {
  const classified = accounts.map((account) => classifyAccount(account, priceByMint));
  const emptyCloseable: ClassifiedAccount[] = [];
  const frozenEmpty: ClassifiedAccount[] = [];
  const frozenWithBalance: ClassifiedAccount[] = [];
  const dust: ClassifiedAccount[] = [];
  const held: ClassifiedAccount[] = [];
  const wrappedSol: ClassifiedAccount[] = [];

  for (const account of classified) {
    if (account.isNative && !account.empty) {
      wrappedSol.push(account);
      continue;
    }
    if (account.frozen && account.empty) {
      frozenEmpty.push(account);
      continue;
    }
    if (account.frozen) {
      frozenWithBalance.push(account);
      continue;
    }
    if (account.empty) {
      emptyCloseable.push(account);
      continue;
    }
    if (isDustAccount(account)) {
      dust.push(account);
      continue;
    }
    held.push(account);
  }

  const recoverableLamports = emptyCloseable.reduce((sum, account) => sum + account.lamportsExact, 0);
  const recoverableSol = lamportsToSol(recoverableLamports);
  const price = Number.isFinite(solUsd) && solUsd > 0 ? solUsd : 0;

  return {
    emptyCloseable,
    frozenEmpty,
    frozenWithBalance,
    dust,
    held,
    wrappedSol,
    splEmptyCloseable: emptyCloseable.filter((account) => account.program === "spl-token").length,
    token2022EmptyCloseable: emptyCloseable.filter((account) => account.program === "token-2022").length,
    frozenCount: frozenEmpty.length + frozenWithBalance.length,
    recoverableLamports,
    recoverableSol,
    recoverableUsd: recoverableSol * price,
    dustCount: dust.length,
  };
}

export function parseRpcTokenAccounts(
  value: unknown,
  programId: string,
): TokenAccountInput[] {
  if (!Array.isArray(value)) return [];
  const parsed: TokenAccountInput[] = [];
  for (const entry of value) {
    if (!entry || typeof entry !== "object") continue;
    const row = entry as {
      pubkey?: string;
      account?: {
        lamports?: number;
        data?: {
          parsed?: {
            info?: {
              mint?: string;
              state?: string;
              isNative?: boolean;
              tokenAmount?: { amount?: string; decimals?: number; uiAmount?: number | null };
            };
          };
        };
      };
    };
    const info = row.account?.data?.parsed?.info;
    if (!row.pubkey || !info?.mint || !info.tokenAmount?.amount) continue;
    parsed.push({
      pubkey: row.pubkey,
      programId,
      mint: info.mint,
      amount: info.tokenAmount.amount,
      decimals: info.tokenAmount.decimals ?? 0,
      uiAmount: info.tokenAmount.uiAmount ?? null,
      state: info.state ?? "initialized",
      lamports: row.account?.lamports ?? null,
      isNative: Boolean(info.isNative),
    });
  }
  return parsed;
}

export { SPL_TOKEN_PROGRAM, TOKEN_2022_PROGRAM };
