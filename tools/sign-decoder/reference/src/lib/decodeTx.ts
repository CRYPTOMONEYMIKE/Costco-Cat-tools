import { encodeBase58 } from "./base58";
import {
  readBytes,
  readCompactU16,
  readU8,
  readU16LE,
  readU32LE,
  readU64LE,
} from "./bytes";
import type {
  AccountMeta,
  AddressTableLookup,
  CompiledInstruction,
  DecodedTransaction,
  TxVersion,
  V1Config,
} from "./types";

function pubkeyAt(data: Uint8Array, offset: number): [string, number] {
  const [bytes, next] = readBytes(data, offset, 32);
  return [encodeBase58(bytes), next];
}

function classifyAccounts(
  keys: string[],
  header: DecodedTransaction["header"],
  lookups: AddressTableLookup[],
): AccountMeta[] {
  const { numRequiredSignatures, numReadonlySignedAccounts, numReadonlyUnsignedAccounts } = header;
  const staticCount = keys.length;
  const writableSigned = numRequiredSignatures - numReadonlySignedAccounts;
  const writableUnsignedEnd = staticCount - numReadonlyUnsignedAccounts;

  const accounts: AccountMeta[] = keys.map((pubkey, index) => {
    const signer = index < numRequiredSignatures;
    const writable = signer ? index < writableSigned : index < writableUnsignedEnd;
    return { pubkey, signer, writable, source: "static" };
  });

  for (const lookup of lookups) {
    for (const index of lookup.writableIndexes) {
      accounts.push({
        pubkey: `${lookup.accountKey}[${index}]`,
        signer: false,
        writable: true,
        source: "lookup-writable",
        lookupTable: lookup.accountKey,
        lookupIndex: index,
      });
    }
  }
  for (const lookup of lookups) {
    for (const index of lookup.readonlyIndexes) {
      accounts.push({
        pubkey: `${lookup.accountKey}[${index}]`,
        signer: false,
        writable: false,
        source: "lookup-readonly",
        lookupTable: lookup.accountKey,
        lookupIndex: index,
      });
    }
  }
  return accounts;
}

function parseLegacyOrV0Message(
  data: Uint8Array,
  offset: number,
): {
  version: TxVersion;
  header: DecodedTransaction["header"];
  staticAccountKeys: string[];
  recentBlockhash: string;
  instructions: CompiledInstruction[];
  addressTableLookups: AddressTableLookup[];
  next: number;
} {
  let cursor = offset;
  let version: TxVersion = "legacy";
  if (cursor >= data.length) throw new Error("Missing message header");
  const first = data[cursor];
  if ((first & 0x80) !== 0) {
    version = (first & 0x7f) as TxVersion;
    if (version !== 0) {
      throw new Error(`Unsupported message version ${version}`);
    }
    cursor += 1;
  }

  const [numRequiredSignatures, o1] = readU8(data, cursor);
  const [numReadonlySignedAccounts, o2] = readU8(data, o1);
  const [numReadonlyUnsignedAccounts, o3] = readU8(data, o2);
  cursor = o3;

  const [numKeys, o4] = readCompactU16(data, cursor);
  cursor = o4;
  const staticAccountKeys: string[] = [];
  for (let i = 0; i < numKeys; i++) {
    const [key, next] = pubkeyAt(data, cursor);
    staticAccountKeys.push(key);
    cursor = next;
  }

  const [blockhashBytes, o5] = readBytes(data, cursor, 32);
  const recentBlockhash = encodeBase58(blockhashBytes);
  cursor = o5;

  const [numIxs, o6] = readCompactU16(data, cursor);
  cursor = o6;
  const instructions: CompiledInstruction[] = [];
  for (let i = 0; i < numIxs; i++) {
    const [programIdIndex, a] = readU8(data, cursor);
    const [accountCount, b] = readCompactU16(data, a);
    const [accountIndexBytes, c] = readBytes(data, b, accountCount);
    const [dataLen, d] = readCompactU16(data, c);
    const [ixData, e] = readBytes(data, d, dataLen);
    instructions.push({
      programIdIndex,
      accountIndexes: Array.from(accountIndexBytes),
      data: ixData,
    });
    cursor = e;
  }

  const addressTableLookups: AddressTableLookup[] = [];
  if (version === 0) {
    const [lookupCount, o7] = readCompactU16(data, cursor);
    cursor = o7;
    for (let i = 0; i < lookupCount; i++) {
      const [accountKey, a] = pubkeyAt(data, cursor);
      const [writableCount, b] = readCompactU16(data, a);
      const [writableBytes, c] = readBytes(data, b, writableCount);
      const [readonlyCount, d] = readCompactU16(data, c);
      const [readonlyBytes, e] = readBytes(data, d, readonlyCount);
      addressTableLookups.push({
        accountKey,
        writableIndexes: Array.from(writableBytes),
        readonlyIndexes: Array.from(readonlyBytes),
      });
      cursor = e;
    }
  }

  return {
    version,
    header: { numRequiredSignatures, numReadonlySignedAccounts, numReadonlyUnsignedAccounts },
    staticAccountKeys,
    recentBlockhash,
    instructions,
    addressTableLookups,
    next: cursor,
  };
}

function parseV1Config(data: Uint8Array, offset: number, mask: number): [V1Config, number] {
  let cursor = offset;
  let priorityFeeLamports: bigint | null = null;
  let computeUnitLimit: number | null = null;
  let loadedAccountsDataSizeLimit: number | null = null;
  let heapSize: number | null = null;

  const bits01 = mask & 0b11;
  if (bits01 === 0b11) {
    const [fee, next] = readU64LE(data, cursor);
    priorityFeeLamports = fee;
    cursor = next;
  } else if (bits01 !== 0) {
    throw new Error("Invalid v1 priority-fee config bits");
  }
  if (mask & (1 << 2)) {
    const [limit, next] = readU32LE(data, cursor);
    computeUnitLimit = limit;
    cursor = next;
  }
  if (mask & (1 << 3)) {
    const [limit, next] = readU32LE(data, cursor);
    loadedAccountsDataSizeLimit = limit;
    cursor = next;
  }
  if (mask & (1 << 4)) {
    const [size, next] = readU32LE(data, cursor);
    heapSize = size;
    cursor = next;
  }

  return [
    { priorityFeeLamports, computeUnitLimit, loadedAccountsDataSizeLimit, heapSize, mask },
    cursor,
  ];
}

function decodeV1(data: Uint8Array): DecodedTransaction {
  let cursor = 1;
  const [numRequiredSignatures, o1] = readU8(data, cursor);
  const [numReadonlySignedAccounts, o2] = readU8(data, o1);
  const [numReadonlyUnsignedAccounts, o3] = readU8(data, o2);
  const [mask, o4] = readU32LE(data, o3);
  const [blockhashBytes, o5] = readBytes(data, o4, 32);
  const [numInstructions, o6] = readU8(data, o5);
  const [numAddresses, o7] = readU8(data, o6);
  cursor = o7;

  const staticAccountKeys: string[] = [];
  for (let i = 0; i < numAddresses; i++) {
    const [key, next] = pubkeyAt(data, cursor);
    staticAccountKeys.push(key);
    cursor = next;
  }

  const [v1Config, o8] = parseV1Config(data, cursor, mask);
  cursor = o8;

  const headers: { programIdIndex: number; accountCount: number; dataLen: number }[] = [];
  for (let i = 0; i < numInstructions; i++) {
    const [programIdIndex, a] = readU8(data, cursor);
    const [accountCount, b] = readU8(data, a);
    const [dataLen, c] = readU16LE(data, b);
    headers.push({ programIdIndex, accountCount, dataLen });
    cursor = c;
  }

  const instructions: CompiledInstruction[] = [];
  for (const header of headers) {
    const [accountIndexBytes, a] = readBytes(data, cursor, header.accountCount);
    const [ixData, b] = readBytes(data, a, header.dataLen);
    instructions.push({
      programIdIndex: header.programIdIndex,
      accountIndexes: Array.from(accountIndexBytes),
      data: ixData,
    });
    cursor = b;
  }

  const signatures: Uint8Array[] = [];
  const remaining = data.length - cursor;
  if (remaining === numRequiredSignatures * 64) {
    for (let i = 0; i < numRequiredSignatures; i++) {
      const [sig, next] = readBytes(data, cursor, 64);
      signatures.push(sig);
      cursor = next;
    }
  } else if (remaining !== 0) {
    throw new Error("Unexpected trailing bytes in v1 transaction");
  }

  const header = { numRequiredSignatures, numReadonlySignedAccounts, numReadonlyUnsignedAccounts };
  const accounts = classifyAccounts(staticAccountKeys, header, []);
  return {
    version: 1,
    signatures,
    header,
    staticAccountKeys,
    accounts,
    recentBlockhash: encodeBase58(blockhashBytes),
    instructions,
    addressTableLookups: [],
    v1Config,
    feePayer: staticAccountKeys[0] ?? "",
    serialized: data,
  };
}

function decodeLegacyOrV0(data: Uint8Array): DecodedTransaction {
  let cursor = 0;
  const [sigCount, o1] = readCompactU16(data, cursor);
  cursor = o1;
  const signatures: Uint8Array[] = [];
  for (let i = 0; i < sigCount; i++) {
    const [sig, next] = readBytes(data, cursor, 64);
    signatures.push(sig);
    cursor = next;
  }

  const message = parseLegacyOrV0Message(data, cursor);
  if (message.next !== data.length) {
    throw new Error("Unexpected trailing bytes in transaction");
  }
  const accounts = classifyAccounts(
    message.staticAccountKeys,
    message.header,
    message.addressTableLookups,
  );
  return {
    version: message.version,
    signatures,
    header: message.header,
    staticAccountKeys: message.staticAccountKeys,
    accounts,
    recentBlockhash: message.recentBlockhash,
    instructions: message.instructions,
    addressTableLookups: message.addressTableLookups,
    v1Config: null,
    feePayer: message.staticAccountKeys[0] ?? "",
    serialized: data,
  };
}

export function decodeTransactionBytes(data: Uint8Array): DecodedTransaction {
  if (data.length < 4) throw new Error("Transaction is too short");
  if (data[0] === 0x81) return decodeV1(data);
  return decodeLegacyOrV0(data);
}

export function tryDecodeTransactionBytes(data: Uint8Array): DecodedTransaction | null {
  try {
    const decoded = decodeTransactionBytes(data);
    if (!decoded.staticAccountKeys.length) return null;
    if (decoded.header.numRequiredSignatures < 1) return null;
    return decoded;
  } catch {
    return null;
  }
}

export function instructionProgramId(
  tx: DecodedTransaction,
  instruction: CompiledInstruction,
): string {
  return tx.accounts[instruction.programIdIndex]?.pubkey ?? `unknown-program-${instruction.programIdIndex}`;
}

export function instructionAccounts(
  tx: DecodedTransaction,
  instruction: CompiledInstruction,
): string[] {
  return instruction.accountIndexes.map(
    (index) => tx.accounts[index]?.pubkey ?? `account-${index}`,
  );
}
