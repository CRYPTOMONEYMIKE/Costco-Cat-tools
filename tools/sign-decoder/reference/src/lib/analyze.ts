import { encodeBase58 } from "./base58";
import { encodeBase64 } from "./base64";
import { computeSolChanges, computeTokenChanges } from "./balances";
import {
  decodeTransactionBytes,
  instructionAccounts,
  instructionProgramId,
} from "./decodeTx";
import { versionLabel } from "./encodeTx";
import { decodeInstructionData, parseInstruction } from "./explain";
import { analyzeRisk, VERDICT_TITLES } from "./risk";
import type {
  AccountMeta,
  AnalysisResult,
  DecodedTransaction,
  ParsedInstruction,
} from "./types";

export function parsedInstructionsFromDecoded(tx: DecodedTransaction): ParsedInstruction[] {
  return tx.instructions.map((ix, index) =>
    parseInstruction({
      index,
      programId: instructionProgramId(tx, ix),
      accounts: instructionAccounts(tx, ix),
      data: ix.data,
    }),
  );
}

export function analyzeDecodedTransaction(
  tx: DecodedTransaction,
  extras: Partial<AnalysisResult> = {},
): AnalysisResult {
  const instructions = extras.instructions ?? parsedInstructionsFromDecoded(tx);
  const risk = analyzeRisk(instructions, tx.v1Config);
  return {
    source: extras.source ?? "raw",
    versionLabel: versionLabel(tx.version),
    accounts: tx.accounts,
    feePayer: tx.feePayer,
    signatures: tx.signatures.map((sig) => encodeBase58(sig)),
    recentBlockhash: tx.recentBlockhash,
    addressTableLookups: tx.addressTableLookups,
    v1Config: tx.v1Config,
    usesAddressLookupTables: tx.addressTableLookups.length > 0,
    rawBase64: encodeBase64(tx.serialized),
    ...extras,
    instructions,
    flags: risk.flags,
    verdict: risk.verdict,
    verdictTitle: VERDICT_TITLES[risk.verdict],
    kidSummary: risk.kidSummary,
    technicalSummary: risk.technicalSummary,
  };
}

export function analyzeRawBytes(
  bytes: Uint8Array,
  extras: Partial<AnalysisResult> = {},
): AnalysisResult {
  return analyzeDecodedTransaction(decodeTransactionBytes(bytes), extras);
}

interface RpcAccountKey {
  pubkey: string;
  signer: boolean;
  writable: boolean;
  source?: string;
}

interface RpcInstruction {
  programId?: string;
  programIdIndex?: number;
  accounts?: Array<string | number>;
  data?: string;
  parsed?: {
    type?: string;
    info?: Record<string, unknown>;
  };
  program?: string;
}

export interface RpcTransactionResult {
  slot: number;
  version?: TxVersionLike;
  transaction: {
    signatures: string[];
    message: {
      accountKeys: Array<string | RpcAccountKey>;
      recentBlockhash: string;
      instructions: RpcInstruction[];
      addressTableLookups?: { accountKey: string; writableIndexes: number[]; readonlyIndexes: number[] }[];
      transactionConfig?: {
        computeUnitLimit?: number | null;
        priorityFee?: number | null;
        loadedAccountsDataSizeLimit?: number | null;
        heapSize?: number | null;
      };
    };
  };
  meta: {
    err: unknown;
    fee: number;
    preBalances: number[];
    postBalances: number[];
    preTokenBalances?: Array<{
      accountIndex: number;
      mint: string;
      owner?: string;
      uiTokenAmount: { amount: string; decimals: number };
    }> | null;
    postTokenBalances?: Array<{
      accountIndex: number;
      mint: string;
      owner?: string;
      uiTokenAmount: { amount: string; decimals: number };
    }> | null;
    innerInstructions?: Array<{
      index: number;
      instructions: RpcInstruction[];
    }> | null;
    loadedAddresses?: { writable: string[]; readonly: string[] };
    logMessages?: string[] | null;
  } | null;
}

type TxVersionLike = "legacy" | 0 | 1 | null;

function accountKeysFromRpc(result: RpcTransactionResult): AccountMeta[] {
  const messageKeys = result.transaction.message.accountKeys;
  const loadedWritable = result.meta?.loadedAddresses?.writable ?? [];
  const loadedReadonly = result.meta?.loadedAddresses?.readonly ?? [];
  const accounts: AccountMeta[] = messageKeys.map((key) => {
    if (typeof key === "string") {
      return { pubkey: key, signer: false, writable: false, source: "static" };
    }
    return {
      pubkey: key.pubkey,
      signer: key.signer,
      writable: key.writable,
      source: key.source === "lookupTable" ? "lookup-writable" : "static",
    };
  });
  for (const pubkey of loadedWritable) {
    if (!accounts.some((account) => account.pubkey === pubkey)) {
      accounts.push({ pubkey, signer: false, writable: true, source: "lookup-writable" });
    }
  }
  for (const pubkey of loadedReadonly) {
    if (!accounts.some((account) => account.pubkey === pubkey)) {
      accounts.push({ pubkey, signer: false, writable: false, source: "lookup-readonly" });
    }
  }
  return accounts;
}

function resolveIxAccounts(ix: RpcInstruction, accounts: AccountMeta[]): string[] {
  if (!ix.accounts) return [];
  return ix.accounts.map((entry) => {
    if (typeof entry === "string") return entry;
    return accounts[entry]?.pubkey ?? `account-${entry}`;
  });
}

function programIdOf(ix: RpcInstruction, accounts: AccountMeta[]): string {
  if (ix.programId) return ix.programId;
  if (typeof ix.programIdIndex === "number") {
    return accounts[ix.programIdIndex]?.pubkey ?? "";
  }
  return "";
}

function parseRpcInstruction(
  ix: RpcInstruction,
  accounts: AccountMeta[],
  index: number,
  inner: boolean,
  parentIndex?: number,
): ParsedInstruction {
  const programId = programIdOf(ix, accounts);
  const ixAccounts = resolveIxAccounts(ix, accounts);
  const data = ix.data ? decodeInstructionData(ix.data) : new Uint8Array();
  const parsed = parseInstruction({
    index,
    inner,
    parentIndex,
    programId,
    accounts: ixAccounts,
    data,
  });

  if (ix.parsed?.type && parsed.kind === "unknown") {
    parsed.kind = `${ix.program ?? "parsed"}.${ix.parsed.type}`;
    parsed.title = `${parsed.programName}: ${ix.parsed.type}`;
    parsed.explanation = `RPC parsed this as ${ix.parsed.type}. ${parsed.explanation}`;
  }
  return parsed;
}

export function analyzeRpcTransaction(
  signature: string,
  result: RpcTransactionResult,
): AnalysisResult {
  const accounts = accountKeysFromRpc(result);
  const top = result.transaction.message.instructions.map((ix, index) =>
    parseRpcInstruction(ix, accounts, index, false),
  );
  const inner: ParsedInstruction[] = [];
  for (const group of result.meta?.innerInstructions ?? []) {
    group.instructions.forEach((ix, innerIndex) => {
      inner.push(parseRpcInstruction(ix, accounts, innerIndex, true, group.index));
    });
  }
  const instructions = [...top, ...inner];
  const version = result.version ?? "legacy";
  const config = result.transaction.message.transactionConfig;
  const v1Config =
    version === 1
      ? {
          priorityFeeLamports:
            config?.priorityFee == null ? null : BigInt(config.priorityFee),
          computeUnitLimit: config?.computeUnitLimit ?? null,
          loadedAccountsDataSizeLimit: config?.loadedAccountsDataSizeLimit ?? null,
          heapSize: config?.heapSize ?? null,
          mask: 0,
        }
      : null;
  const risk = analyzeRisk(instructions, v1Config);
  const accountPubkeys = accounts.map((account) => account.pubkey);

  return {
    source: "signature",
    versionLabel: versionLabel(version === null ? "legacy" : version),
    verdict: risk.verdict,
    verdictTitle: VERDICT_TITLES[risk.verdict],
    kidSummary: risk.kidSummary,
    technicalSummary: risk.technicalSummary,
    flags: risk.flags,
    instructions,
    accounts,
    feePayer: accounts[0]?.pubkey ?? "",
    signatures: result.transaction.signatures,
    recentBlockhash: result.transaction.message.recentBlockhash,
    addressTableLookups: result.transaction.message.addressTableLookups ?? [],
    v1Config,
    usesAddressLookupTables:
      (result.transaction.message.addressTableLookups?.length ?? 0) > 0 ||
      Boolean(result.meta?.loadedAddresses?.writable.length || result.meta?.loadedAddresses?.readonly.length),
    signature,
    slot: result.slot,
    feeLamports: result.meta ? BigInt(result.meta.fee) : undefined,
    success: result.meta ? result.meta.err == null : undefined,
    solChanges: result.meta
      ? computeSolChanges(accountPubkeys, result.meta.preBalances, result.meta.postBalances)
      : undefined,
    tokenChanges: result.meta
      ? computeTokenChanges(
          accountPubkeys,
          result.meta.preTokenBalances,
          result.meta.postTokenBalances,
        )
      : undefined,
  };
}
