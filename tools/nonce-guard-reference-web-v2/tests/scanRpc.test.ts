import { describe, expect, it } from "vitest";
import { SYSTEM_PROGRAM_ID } from "../src/lib/constants";
import { needsHigherTransactionVersion } from "../src/lib/rpc";
import { scanWallet, type ScanDeps } from "../src/lib/scan";
import { canShowSafe } from "../src/lib/verdict";
import type { AccountSnapshot } from "../src/lib/types";

const WALLET = "GDSgESGNYEJFmYpRecA1yuG8t1rcyJnuwUpMqMztGsk9";

function snapshot(owner: string | null): AccountSnapshot | null {
  if (owner === null) return null;
  return {
    owner,
    lamports: 1000,
    executable: false,
    space: 0,
    dataPreview: "",
    parsedProgram: null,
  };
}

function deps(partial: Partial<ScanDeps> & Pick<ScanDeps, "getAccountInfo">): ScanDeps {
  return {
    getSignaturesForAddress: async () => ({
      signatures: [],
      endpoint: "https://solana-rpc.publicnode.com",
    }),
    getTransaction: async () => ({
      transaction: { message: { instructions: [] } },
    }),
    sleep: async () => undefined,
    ...partial,
  };
}

describe("RPC error handling", () => {
  it("retries getTransaction when the RPC rejects version 0 for a newer transaction", () => {
    expect(
      needsHigherTransactionVersion(
        'Transaction version (1) is not supported by the requesting client. Please try the request again with the following configuration parameter: "maxSupportedTransactionVersion": 1',
      ),
    ).toBe(true);
    expect(needsHigherTransactionVersion("RPC timeout")).toBe(false);
  });

  it("never returns Safe when getAccountInfo fails", async () => {
    const result = await scanWallet(
      WALLET,
      deps({
        getAccountInfo: async () => {
          throw new Error("rpc down");
        },
      }),
    );
    expect(result.ok).toBe(false);
    expect(result.verdict).toBe("error");
    if (!result.ok) {
      expect(result.message).toBe("Couldn't read this wallet right now, try again");
    }
    expect(canShowSafe(result)).toBe(false);
  });

  it("never returns Safe when signature history fails", async () => {
    const result = await scanWallet(
      WALLET,
      deps({
        getAccountInfo: async () => ({
          snapshot: snapshot(SYSTEM_PROGRAM_ID),
          raw: { value: { owner: SYSTEM_PROGRAM_ID } },
          endpoint: "https://solana-rpc.publicnode.com",
        }),
        getSignaturesForAddress: async () => {
          throw new Error("history down");
        },
      }),
    );
    expect(result.ok).toBe(false);
    expect(result.verdict).not.toBe("safe");
    expect(canShowSafe(result)).toBe(false);
  });

  it("never returns Safe when a transaction read returns null", async () => {
    const result = await scanWallet(
      WALLET,
      deps({
        getAccountInfo: async () => ({
          snapshot: snapshot(SYSTEM_PROGRAM_ID),
          raw: { value: { owner: SYSTEM_PROGRAM_ID } },
          endpoint: "https://solana-rpc.publicnode.com",
        }),
        getSignaturesForAddress: async () => ({
          signatures: ["abc"],
          endpoint: "https://solana-rpc.publicnode.com",
        }),
        getTransaction: async () => null,
      }),
    );
    expect(result.ok).toBe(false);
    expect(canShowSafe(result)).toBe(false);
  });

  it("returns Safe only after a complete successful read", async () => {
    const result = await scanWallet(
      WALLET,
      deps({
        getAccountInfo: async () => ({
          snapshot: snapshot(SYSTEM_PROGRAM_ID),
          raw: { value: { owner: SYSTEM_PROGRAM_ID } },
          endpoint: "https://solana-rpc.publicnode.com",
        }),
      }),
    );
    expect(result.ok).toBe(true);
    if (result.ok) {
      expect(result.verdict).toBe("safe");
      expect(result.nonceTxCount).toBe(0);
    }
  });

  it("keeps a confirmed takeover verdict when later history reads fail", async () => {
    const takeoverOwner = "563aTZEbHpc6JNLfzyT69c9C2qGYGtc7jXAXa9uEReHB";
    const historyFail = await scanWallet(
      WALLET,
      deps({
        getAccountInfo: async () => ({
          snapshot: snapshot(takeoverOwner),
          raw: { value: { owner: takeoverOwner } },
          endpoint: "https://solana-rpc.publicnode.com",
        }),
        getSignaturesForAddress: async () => {
          throw new Error("history down");
        },
      }),
    );
    expect(historyFail.ok).toBe(true);
    if (historyFail.ok) {
      expect(historyFail.verdict).toBe("compromised");
      expect(historyFail.ownerStatus).toBe("reassigned");
      expect(historyFail.historyIncomplete).toBe(true);
    }

    const txFail = await scanWallet(
      WALLET,
      deps({
        getAccountInfo: async () => ({
          snapshot: snapshot(takeoverOwner),
          raw: { value: { owner: takeoverOwner } },
          endpoint: "https://solana-rpc.publicnode.com",
        }),
        getSignaturesForAddress: async () => ({
          signatures: ["abc"],
          endpoint: "https://solana-rpc.publicnode.com",
        }),
        getTransaction: async () => {
          throw new Error("tx down");
        },
      }),
    );
    expect(txFail.ok).toBe(true);
    if (txFail.ok) {
      expect(txFail.verdict).toBe("compromised");
      expect(txFail.historyIncomplete).toBe(true);
    }
    expect(canShowSafe(txFail)).toBe(false);
  });

  it("returns unfunded, not compromised, when the account is missing", async () => {
    const result = await scanWallet(
      WALLET,
      deps({
        getAccountInfo: async () => ({
          snapshot: null,
          raw: { value: null },
          endpoint: "https://solana-rpc.publicnode.com",
        }),
      }),
    );
    expect(result.ok).toBe(true);
    if (result.ok) {
      expect(result.ownerStatus).toBe("unfunded");
      expect(result.verdict).toBe("unfunded");
    }
  });
});
