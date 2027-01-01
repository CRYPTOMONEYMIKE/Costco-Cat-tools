import { USDC_MINT, isDustAmount } from "./addresses";
import type { AssetKind, WalletTransfer } from "./types";

interface ParsedIx {
  program?: string;
  programId?: string;
  parsed?: {
    type?: string;
    info?: Record<string, unknown>;
  };
}

interface TokenBalance {
  accountIndex: number;
  mint: string;
  owner?: string;
  uiTokenAmount?: {
    amount?: string;
    decimals?: number;
    uiAmount?: number | null;
    uiAmountString?: string;
  };
}

interface JsonParsedTx {
  slot?: number;
  blockTime?: number | null;
  transaction?: {
    message?: {
      accountKeys?: Array<string | { pubkey?: string }>;
      instructions?: ParsedIx[];
    };
  };
  meta?: {
    err?: unknown;
    innerInstructions?: Array<{ instructions?: ParsedIx[] }>;
    preTokenBalances?: TokenBalance[];
    postTokenBalances?: TokenBalance[];
    preBalances?: number[];
    postBalances?: number[];
  };
}

function accountKeyList(tx: JsonParsedTx): string[] {
  const keys = tx.transaction?.message?.accountKeys ?? [];
  return keys.map((key) => (typeof key === "string" ? key : key.pubkey ?? ""));
}

function tokenOwnerMap(tx: JsonParsedTx): Map<string, { owner: string; mint: string }> {
  const keys = accountKeyList(tx);
  const map = new Map<string, { owner: string; mint: string }>();
  const balances = [
    ...(tx.meta?.preTokenBalances ?? []),
    ...(tx.meta?.postTokenBalances ?? []),
  ];
  for (const balance of balances) {
    const account = keys[balance.accountIndex];
    if (!account || !balance.owner) continue;
    map.set(account, { owner: balance.owner, mint: balance.mint });
  }
  return map;
}

function allInstructions(tx: JsonParsedTx): ParsedIx[] {
  const outer = tx.transaction?.message?.instructions ?? [];
  const inner = (tx.meta?.innerInstructions ?? []).flatMap(
    (group) => group.instructions ?? [],
  );
  return [...outer, ...inner];
}

function asNumber(value: unknown): number {
  if (typeof value === "number") return value;
  if (typeof value === "string" && value.trim()) return Number(value);
  return 0;
}

function assetForMint(mint?: string): AssetKind {
  if (!mint) return "SPL";
  if (mint === USDC_MINT) return "USDC";
  return "SPL";
}

function pushTransfer(
  out: WalletTransfer[],
  wallet: string,
  signature: string,
  tx: JsonParsedTx,
  from: string,
  to: string,
  asset: AssetKind,
  amount: number,
  rawAmount: string,
  mint?: string,
) {
  if (!from || !to) return;
  let counterparty = "";
  let direction: WalletTransfer["direction"] = "other";
  if (from === wallet && to !== wallet) {
    counterparty = to;
    direction = "out";
  } else if (to === wallet && from !== wallet) {
    counterparty = from;
    direction = "in";
  } else if (from === wallet && to === wallet) {
    return;
  } else {
    return;
  }

  out.push({
    signature,
    slot: tx.slot,
    blockTime: tx.blockTime ?? null,
    counterparty,
    direction,
    asset,
    mint,
    amount,
    rawAmount,
    dust: isDustAmount(asset, amount),
  });
}

export function parseTransactionTransfers(
  wallet: string,
  signature: string,
  tx: JsonParsedTx | null,
): WalletTransfer[] {
  if (!tx || tx.meta?.err) return [];
  const owners = tokenOwnerMap(tx);
  const transfers: WalletTransfer[] = [];

  for (const ix of allInstructions(tx)) {
    const parsed = ix.parsed;
    if (!parsed?.type || !parsed.info) continue;
    const info = parsed.info;
    const program = ix.program ?? "";

    if (
      (program === "system" || ix.programId === "11111111111111111111111111111111") &&
      (parsed.type === "transfer" || parsed.type === "transferWithSeed")
    ) {
      const lamports = asNumber(info.lamports);
      pushTransfer(
        transfers,
        wallet,
        signature,
        tx,
        String(info.source ?? ""),
        String(info.destination ?? ""),
        "SOL",
        lamports / 1_000_000_000,
        String(lamports),
      );
      continue;
    }

    if (
      program === "spl-token" ||
      ix.programId === "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA" ||
      ix.programId === "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb"
    ) {
      if (parsed.type !== "transfer" && parsed.type !== "transferChecked") {
        continue;
      }
      const sourceAccount = String(info.source ?? "");
      const destAccount = String(info.destination ?? "");
      const sourceOwner = owners.get(sourceAccount)?.owner ?? String(info.authority ?? "");
      const destOwner = owners.get(destAccount)?.owner ?? destAccount;
      const mint =
        String(info.mint ?? "") ||
        owners.get(sourceAccount)?.mint ||
        owners.get(destAccount)?.mint;
      const tokenAmount = info.tokenAmount as
        | { uiAmount?: number | null; amount?: string; decimals?: number }
        | undefined;
      let amount = 0;
      let rawAmount = "0";
      if (tokenAmount) {
        rawAmount = String(tokenAmount.amount ?? "0");
        amount =
          typeof tokenAmount.uiAmount === "number"
            ? tokenAmount.uiAmount
            : Number(rawAmount) / 10 ** (tokenAmount.decimals ?? 0);
      } else {
        rawAmount = String(info.amount ?? "0");
        const decimals = mint === USDC_MINT ? 6 : 0;
        amount = Number(rawAmount) / 10 ** decimals;
      }
      const asset = assetForMint(mint);
      pushTransfer(
        transfers,
        wallet,
        signature,
        tx,
        sourceOwner,
        destOwner,
        asset,
        amount,
        rawAmount,
        mint,
      );
    }
  }

  if (transfers.length === 0) {
    const keys = accountKeyList(tx);
    const index = keys.indexOf(wallet);
    if (
      index >= 0 &&
      tx.meta?.preBalances &&
      tx.meta?.postBalances &&
      tx.meta.preBalances[index] !== undefined
    ) {
      const delta =
        (tx.meta.postBalances[index] - tx.meta.preBalances[index]) / 1_000_000_000;
      if (delta !== 0) {
        const counterparty =
          keys.find((key, i) => i !== index && key && key !== wallet) ?? "";
        if (counterparty) {
          transfers.push({
            signature,
            slot: tx.slot,
            blockTime: tx.blockTime ?? null,
            counterparty,
            direction: delta > 0 ? "in" : "out",
            asset: "SOL",
            amount: Math.abs(delta),
            rawAmount: String(
              Math.abs(tx.meta.postBalances[index] - tx.meta.preBalances[index]),
            ),
            dust: isDustAmount("SOL", Math.abs(delta)),
          });
        }
      }
    }
  }

  return transfers;
}

export type { JsonParsedTx };
