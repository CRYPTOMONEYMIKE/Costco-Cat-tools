import { describe, expect, it } from "vitest";
import { encodeBase58 } from "../src/lib/base58";
import { encodeBase64 } from "../src/lib/base64";
import { concatBytes, u32LE, u64LE } from "../src/lib/bytes";
import { decodeTransactionBytes } from "../src/lib/decodeTx";
import {
  encodeLegacyTransaction,
  encodeV0Transaction,
  encodeV1Transaction,
  fakePubkey,
} from "../src/lib/encodeTx";
import { classifyUserInput } from "../src/lib/input";
import { SYSTEM_PROGRAM } from "../src/lib/programs";

const payer = fakePubkey(11);
const dest = fakePubkey(12);
const blockhash = fakePubkey(13);
const table = fakePubkey(14);

function transferIx() {
  return {
    programId: SYSTEM_PROGRAM,
    accounts: [
      { pubkey: payer, signer: true, writable: true },
      { pubkey: dest, writable: true },
    ],
    data: concatBytes([u32LE(2), u64LE(1_000_000n)]),
  };
}

describe("binary transaction decoding", () => {
  it("decodes a legacy transfer from raw bytes, base64, and base58", () => {
    const bytes = encodeLegacyTransaction({
      feePayer: payer,
      recentBlockhash: blockhash,
      instructions: [transferIx()],
    });
    const decoded = decodeTransactionBytes(bytes);
    expect(decoded.version).toBe("legacy");
    expect(decoded.feePayer).toBe(payer);
    expect(decoded.instructions).toHaveLength(1);
    expect(decoded.accounts.some((account) => account.pubkey === dest && account.writable)).toBe(true);

    const fromB64 = classifyUserInput(encodeBase64(bytes));
    const fromB58 = classifyUserInput(encodeBase58(bytes));
    expect(fromB64.type).toBe("raw");
    expect(fromB58.type).toBe("raw");
  });

  it("decodes a v0 transaction and reports address lookup tables", () => {
    const loadedDest = fakePubkey(15);
    const bytes = encodeV0Transaction({
      feePayer: payer,
      recentBlockhash: blockhash,
      instructions: [
        {
          programId: SYSTEM_PROGRAM,
          accounts: [
            { pubkey: payer, signer: true, writable: true },
            { pubkey: loadedDest, writable: true },
          ],
          data: concatBytes([u32LE(2), u64LE(42n)]),
        },
      ],
      lookups: [{ accountKey: table, writableIndexes: [3], readonlyIndexes: [] }],
      loadedWritable: [loadedDest],
    });
    const decoded = decodeTransactionBytes(bytes);
    expect(decoded.version).toBe(0);
    expect(decoded.addressTableLookups).toHaveLength(1);
    expect(decoded.addressTableLookups[0].accountKey).toBe(table);
    expect(decoded.accounts.some((account) => account.source === "lookup-writable")).toBe(true);
  });

  it("decodes a v1 transaction with message config", () => {
    const bytes = encodeV1Transaction({
      feePayer: payer,
      recentBlockhash: blockhash,
      instructions: [transferIx()],
      config: {
        priorityFeeLamports: 5000n,
        computeUnitLimit: 20_000,
        loadedAccountsDataSizeLimit: 64 * 1024,
      },
    });
    expect(bytes[0]).toBe(0x81);
    const decoded = decodeTransactionBytes(bytes);
    expect(decoded.version).toBe(1);
    expect(decoded.v1Config?.computeUnitLimit).toBe(20_000);
    expect(decoded.v1Config?.priorityFeeLamports).toBe(5000n);
    expect(decoded.v1Config?.loadedAccountsDataSizeLimit).toBe(64 * 1024);
    expect(decoded.instructions).toHaveLength(1);
    expect(decoded.signatures).toHaveLength(1);
    expect(classifyUserInput(encodeBase64(bytes)).type).toBe("raw");
  });
});
