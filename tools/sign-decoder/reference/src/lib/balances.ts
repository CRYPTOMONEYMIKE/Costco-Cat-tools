import { KNOWN_MINTS } from "./programs";
import type { SolBalanceChange, TokenBalanceChange } from "./types";

export interface TokenBalanceSnapshot {
  accountIndex: number;
  mint: string;
  owner?: string;
  uiTokenAmount: {
    amount: string;
    decimals: number;
  };
}

export function computeSolChanges(
  accountKeys: string[],
  preBalances: number[],
  postBalances: number[],
): SolBalanceChange[] {
  const changes: SolBalanceChange[] = [];
  const count = Math.max(accountKeys.length, preBalances.length, postBalances.length);
  for (let i = 0; i < count; i++) {
    const pre = BigInt(preBalances[i] ?? 0);
    const post = BigInt(postBalances[i] ?? 0);
    const delta = post - pre;
    if (delta === 0n) continue;
    changes.push({
      account: accountKeys[i] ?? `account-${i}`,
      preLamports: pre,
      postLamports: post,
      deltaLamports: delta,
    });
  }
  return changes;
}

function tokenKey(entry: TokenBalanceSnapshot): string {
  return `${entry.accountIndex}:${entry.mint}`;
}

export function computeTokenChanges(
  accountKeys: string[],
  pre: TokenBalanceSnapshot[] | null | undefined,
  post: TokenBalanceSnapshot[] | null | undefined,
): TokenBalanceChange[] {
  const preMap = new Map((pre ?? []).map((entry) => [tokenKey(entry), entry]));
  const postMap = new Map((post ?? []).map((entry) => [tokenKey(entry), entry]));
  const keys = new Set([...preMap.keys(), ...postMap.keys()]);
  const changes: TokenBalanceChange[] = [];

  for (const key of keys) {
    const before = preMap.get(key);
    const after = postMap.get(key);
    const sample = after ?? before;
    if (!sample) continue;
    const preAmount = BigInt(before?.uiTokenAmount.amount ?? "0");
    const postAmount = BigInt(after?.uiTokenAmount.amount ?? "0");
    const delta = postAmount - preAmount;
    if (delta === 0n) continue;
    const known = KNOWN_MINTS[sample.mint];
    changes.push({
      account: accountKeys[sample.accountIndex] ?? `account-${sample.accountIndex}`,
      mint: sample.mint,
      owner: sample.owner ?? after?.owner ?? before?.owner ?? "",
      decimals: sample.uiTokenAmount.decimals,
      preAmount,
      postAmount,
      deltaAmount: delta,
      symbol: known?.symbol,
    });
  }

  return changes.sort((a, b) => a.account.localeCompare(b.account));
}
