import { SIGNATURE_LIMIT, TX_THROTTLE_MS } from "./constants";
import { classifyOwner } from "./ownerCheck";
import { parseNonceAccountData, parseNonceTransaction } from "./nonceParse";
import {
  getAccountInfo,
  getSignaturesForAddress,
  getTransaction,
  sleep,
} from "./rpc";
import type {
  AccountSnapshot,
  NonceAccountView,
  NonceTransactionHit,
  ScanResult,
  ScanSuccess,
} from "./types";
import { decideVerdict } from "./verdict";

export type ScanDeps = {
  getAccountInfo: typeof getAccountInfo;
  getSignaturesForAddress: typeof getSignaturesForAddress;
  getTransaction: typeof getTransaction;
  sleep?: (ms: number, signal?: AbortSignal) => Promise<void>;
};

const defaultDeps: ScanDeps = {
  getAccountInfo,
  getSignaturesForAddress,
  getTransaction,
};

function readFailure(address: string): ScanResult {
  return {
    ok: false,
    demo: false,
    address,
    verdict: "error",
    message: "Couldn't read this wallet right now, try again",
  };
}

function throwIfAborted(signal?: AbortSignal): void {
  if (signal?.aborted) {
    throw new Error("Scan aborted");
  }
}

function compromisedWithIncompleteHistory(
  address: string,
  walletAccount: {
    snapshot: AccountSnapshot | null;
    endpoint: string;
  },
  nonceTransactions: NonceTransactionHit[] = [],
  nonceAccounts: NonceAccountView[] = [],
  signaturesChecked = 0,
): ScanSuccess {
  return {
    ok: true,
    demo: false,
    address,
    verdict: "compromised",
    ownerStatus: "reassigned",
    ownerProgram: walletAccount.snapshot?.owner ?? null,
    account: walletAccount.snapshot,
    nonceTxCount: nonceTransactions.length,
    nonceTransactions,
    nonceAccounts,
    signaturesChecked,
    rpcEndpoint: walletAccount.endpoint,
    historyIncomplete: true,
  };
}

function nonceViewFromAccount(
  address: string,
  wallet: string,
  snapshot: AccountSnapshot | null,
  raw: unknown,
): NonceAccountView {
  if (!snapshot) {
    return {
      address,
      exists: false,
      authority: null,
      blockhash: null,
      lamports: null,
      authorityIsWallet: null,
      externalAuthority: false,
    };
  }
  const root = raw && typeof raw === "object" ? (raw as { value?: unknown }) : null;
  const parsed = parseNonceAccountData(root?.value ?? null);
  const authorityIsWallet =
    parsed.authority === null ? null : parsed.authority === wallet;
  return {
    address,
    exists: true,
    authority: parsed.authority,
    blockhash: parsed.blockhash,
    lamports: snapshot.lamports,
    authorityIsWallet,
    externalAuthority: Boolean(parsed.authority && parsed.authority !== wallet),
  };
}

export async function scanWallet(
  address: string,
  deps: ScanDeps = defaultDeps,
  onProgress?: (message: string) => void,
  signal?: AbortSignal,
): Promise<ScanResult> {
  const wait = deps.sleep ?? sleep;
  let confirmedTakeover: {
    snapshot: AccountSnapshot | null;
    endpoint: string;
  } | null = null;

  try {
    throwIfAborted(signal);
    onProgress?.("Checking who owns this wallet account…");
    const walletAccount = await deps.getAccountInfo(address, signal);
    const ownerStatus = classifyOwner(walletAccount.snapshot);
    if (ownerStatus === "reassigned") {
      confirmedTakeover = {
        snapshot: walletAccount.snapshot,
        endpoint: walletAccount.endpoint,
      };
    }

    onProgress?.("Reading recent transaction history…");
    const history = await deps.getSignaturesForAddress(
      address,
      SIGNATURE_LIMIT,
      signal,
    );

    // A funded wallet with a blank history from a weak fallback is not a Safe result.
    if (
      history.signatures.length === 0 &&
      walletAccount.snapshot &&
      (walletAccount.snapshot.lamports ?? 0) > 0 &&
      history.endpoint.includes("pocket.network")
    ) {
      if (confirmedTakeover) {
        return compromisedWithIncompleteHistory(address, confirmedTakeover);
      }
      return readFailure(address);
    }

    const nonceTransactions: NonceTransactionHit[] = [];
    for (let i = 0; i < history.signatures.length; i += 1) {
      throwIfAborted(signal);
      const signature = history.signatures[i]!;
      onProgress?.(
        `Reading transaction ${i + 1} of ${history.signatures.length}…`,
      );
      const tx = await deps.getTransaction(signature, signal);
      if (tx === null || tx === undefined) {
        if (confirmedTakeover) {
          return compromisedWithIncompleteHistory(
            address,
            confirmedTakeover,
            nonceTransactions,
            [],
            i,
          );
        }
        return readFailure(address);
      }
      const hit = parseNonceTransaction(signature, tx);
      if (hit) nonceTransactions.push(hit);
      if (i < history.signatures.length - 1) {
        await wait(TX_THROTTLE_MS, signal);
      }
    }

    const nonceAddresses = [
      ...new Set(nonceTransactions.flatMap((hit) => hit.nonceAccounts)),
    ];
    const nonceAccounts: NonceAccountView[] = [];
    for (const nonceAddress of nonceAddresses) {
      throwIfAborted(signal);
      onProgress?.("Reading referenced nonce accounts…");
      const nonceAccount = await deps.getAccountInfo(nonceAddress, signal);
      nonceAccounts.push(
        nonceViewFromAccount(
          nonceAddress,
          address,
          nonceAccount.snapshot,
          nonceAccount.raw,
        ),
      );
    }

    const verdict = decideVerdict({
      ownerStatus,
      nonceTransactions,
      nonceAccounts,
    });

    return {
      ok: true,
      demo: false,
      address,
      verdict,
      ownerStatus,
      ownerProgram: walletAccount.snapshot?.owner ?? null,
      account: walletAccount.snapshot,
      nonceTxCount: nonceTransactions.length,
      nonceTransactions,
      nonceAccounts,
      signaturesChecked: history.signatures.length,
      rpcEndpoint: walletAccount.endpoint,
      historyIncomplete: false,
    };
  } catch (error) {
    if (signal?.aborted) {
      throw error;
    }
    if (confirmedTakeover) {
      return compromisedWithIncompleteHistory(address, confirmedTakeover);
    }
    return readFailure(address);
  }
}
