import { GET_MULTIPLE_ACCOUNTS_LIMIT } from "./constants";

/** Public Solana RPCs used here accept at most 10 accounts per getMultipleAccounts call. */
export function chunkAccounts<T>(
  items: readonly T[],
  size: number = GET_MULTIPLE_ACCOUNTS_LIMIT,
): T[][] {
  if (!Number.isInteger(size) || size < 1) {
    throw new Error("Chunk size must be a positive integer.");
  }
  if (size > GET_MULTIPLE_ACCOUNTS_LIMIT) {
    throw new Error(
      `getMultipleAccounts chunks cannot exceed ${GET_MULTIPLE_ACCOUNTS_LIMIT} accounts.`,
    );
  }

  const chunks: T[][] = [];
  for (let i = 0; i < items.length; i += size) {
    chunks.push(items.slice(i, i + size));
  }
  return chunks;
}

