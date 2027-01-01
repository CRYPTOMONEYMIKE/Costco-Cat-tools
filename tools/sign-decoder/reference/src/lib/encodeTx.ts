import { decodeBase58, encodeBase58 } from "./base58";
import {
  concatBytes,
  encodeCompactU16,
  u16LE,
  u32LE,
  u64LE,
} from "./bytes";
import type { AddressTableLookup, CompiledInstruction, TxVersion, V1Config } from "./types";

export interface EncodeAccount {
  pubkey: string;
  signer: boolean;
  writable: boolean;
}

export interface EncodeInstruction {
  programId: string;
  accounts: { pubkey: string; signer?: boolean; writable?: boolean }[];
  data: Uint8Array;
}

function keyBytes(pubkey: string): Uint8Array {
  const bytes = decodeBase58(pubkey);
  if (bytes.length !== 32) throw new Error(`Invalid pubkey ${pubkey}`);
  return bytes;
}

function uniqueAccounts(
  feePayer: string,
  instructions: EncodeInstruction[],
  extra: EncodeAccount[] = [],
): EncodeAccount[] {
  const map = new Map<string, EncodeAccount>();
  const upsert = (account: EncodeAccount) => {
    const existing = map.get(account.pubkey);
    if (!existing) {
      map.set(account.pubkey, { ...account });
      return;
    }
    existing.signer = existing.signer || account.signer;
    existing.writable = existing.writable || account.writable;
  };

  upsert({ pubkey: feePayer, signer: true, writable: true });
  for (const account of extra) upsert(account);
  for (const ix of instructions) {
    upsert({ pubkey: ix.programId, signer: false, writable: false });
    for (const account of ix.accounts) {
      upsert({
        pubkey: account.pubkey,
        signer: Boolean(account.signer),
        writable: Boolean(account.writable),
      });
    }
  }

  const all = Array.from(map.values());
  const signersWritable = all.filter((a) => a.signer && a.writable);
  const signersReadonly = all.filter((a) => a.signer && !a.writable);
  const unsignedWritable = all.filter((a) => !a.signer && a.writable);
  const unsignedReadonly = all.filter((a) => !a.signer && !a.writable);
  const ordered = [...signersWritable, ...signersReadonly, ...unsignedWritable, ...unsignedReadonly];
  const feeIndex = ordered.findIndex((a) => a.pubkey === feePayer);
  if (feeIndex > 0) {
    const [fee] = ordered.splice(feeIndex, 1);
    ordered.unshift(fee);
  }
  return ordered;
}

function headerFor(accounts: EncodeAccount[]) {
  const numRequiredSignatures = accounts.filter((a) => a.signer).length;
  const numReadonlySignedAccounts = accounts.filter((a) => a.signer && !a.writable).length;
  const numReadonlyUnsignedAccounts = accounts.filter((a) => !a.signer && !a.writable).length;
  return { numRequiredSignatures, numReadonlySignedAccounts, numReadonlyUnsignedAccounts };
}

function compileInstructions(
  accounts: EncodeAccount[],
  instructions: EncodeInstruction[],
  loaded: string[] = [],
): CompiledInstruction[] {
  const keys = [...accounts.map((a) => a.pubkey), ...loaded];
  const indexOf = (pubkey: string) => {
    const index = keys.indexOf(pubkey);
    if (index < 0) throw new Error(`Account ${pubkey} missing from compiled keys`);
    return index;
  };
  return instructions.map((ix) => ({
    programIdIndex: indexOf(ix.programId),
    accountIndexes: ix.accounts.map((account) => indexOf(account.pubkey)),
    data: ix.data,
  }));
}

function encodeLegacyInstruction(ix: CompiledInstruction): Uint8Array {
  return concatBytes([
    Uint8Array.of(ix.programIdIndex),
    encodeCompactU16(ix.accountIndexes.length),
    Uint8Array.from(ix.accountIndexes),
    encodeCompactU16(ix.data.length),
    ix.data,
  ]);
}

export function encodeLegacyTransaction(options: {
  feePayer: string;
  recentBlockhash: string;
  instructions: EncodeInstruction[];
  extraAccounts?: EncodeAccount[];
}): Uint8Array {
  const accounts = uniqueAccounts(options.feePayer, options.instructions, options.extraAccounts);
  const header = headerFor(accounts);
  const compiled = compileInstructions(accounts, options.instructions);
  const message = concatBytes([
    Uint8Array.of(
      header.numRequiredSignatures,
      header.numReadonlySignedAccounts,
      header.numReadonlyUnsignedAccounts,
    ),
    encodeCompactU16(accounts.length),
    ...accounts.map((account) => keyBytes(account.pubkey)),
    keyBytes(options.recentBlockhash),
    encodeCompactU16(compiled.length),
    ...compiled.map(encodeLegacyInstruction),
  ]);
  const signatures = concatBytes([
    encodeCompactU16(header.numRequiredSignatures),
    ...Array.from({ length: header.numRequiredSignatures }, () => new Uint8Array(64)),
  ]);
  return concatBytes([signatures, message]);
}

export function encodeV0Transaction(options: {
  feePayer: string;
  recentBlockhash: string;
  instructions: EncodeInstruction[];
  lookups: AddressTableLookup[];
  loadedWritable?: string[];
  loadedReadonly?: string[];
}): Uint8Array {
  const loadedWritable = options.loadedWritable ?? [];
  const loadedReadonly = options.loadedReadonly ?? [];
  const loaded = new Set([...loadedWritable, ...loadedReadonly]);
  const staticInstructions = options.instructions.map((ix) => ({
    ...ix,
    accounts: ix.accounts.filter((account) => !loaded.has(account.pubkey)),
  }));
  const staticAccounts = uniqueAccounts(options.feePayer, [
    ...staticInstructions,
    ...options.instructions.map((ix) => ({ ...ix, accounts: [] })),
  ]);
  const header = headerFor(staticAccounts);
  const compiled = compileInstructions(staticAccounts, options.instructions, [
    ...loadedWritable,
    ...loadedReadonly,
  ]);

  const lookupBytes = options.lookups.map((lookup) =>
    concatBytes([
      keyBytes(lookup.accountKey),
      encodeCompactU16(lookup.writableIndexes.length),
      Uint8Array.from(lookup.writableIndexes),
      encodeCompactU16(lookup.readonlyIndexes.length),
      Uint8Array.from(lookup.readonlyIndexes),
    ]),
  );

  const message = concatBytes([
    Uint8Array.of(0x80),
    Uint8Array.of(
      header.numRequiredSignatures,
      header.numReadonlySignedAccounts,
      header.numReadonlyUnsignedAccounts,
    ),
    encodeCompactU16(staticAccounts.length),
    ...staticAccounts.map((account) => keyBytes(account.pubkey)),
    keyBytes(options.recentBlockhash),
    encodeCompactU16(compiled.length),
    ...compiled.map(encodeLegacyInstruction),
    encodeCompactU16(options.lookups.length),
    ...lookupBytes,
  ]);
  const signatures = concatBytes([
    encodeCompactU16(header.numRequiredSignatures),
    ...Array.from({ length: header.numRequiredSignatures }, () => new Uint8Array(64)),
  ]);
  return concatBytes([signatures, message]);
}

export function encodeV1Transaction(options: {
  feePayer: string;
  recentBlockhash: string;
  instructions: EncodeInstruction[];
  config?: Partial<V1Config>;
}): Uint8Array {
  const accounts = uniqueAccounts(options.feePayer, options.instructions);
  const header = headerFor(accounts);
  const compiled = compileInstructions(accounts, options.instructions);

  let mask = 0;
  const configParts: Uint8Array[] = [];
  if (options.config?.priorityFeeLamports != null) {
    mask |= 0b11;
    configParts.push(u64LE(options.config.priorityFeeLamports));
  }
  if (options.config?.computeUnitLimit != null) {
    mask |= 1 << 2;
    configParts.push(u32LE(options.config.computeUnitLimit));
  }
  if (options.config?.loadedAccountsDataSizeLimit != null) {
    mask |= 1 << 3;
    configParts.push(u32LE(options.config.loadedAccountsDataSizeLimit));
  }
  if (options.config?.heapSize != null) {
    mask |= 1 << 4;
    configParts.push(u32LE(options.config.heapSize));
  }

  const headers = compiled.map((ix) =>
    concatBytes([
      Uint8Array.of(ix.programIdIndex, ix.accountIndexes.length),
      u16LE(ix.data.length),
    ]),
  );
  const payloads = compiled.map((ix) =>
    concatBytes([Uint8Array.from(ix.accountIndexes), ix.data]),
  );

  return concatBytes([
    Uint8Array.of(0x81),
    Uint8Array.of(
      header.numRequiredSignatures,
      header.numReadonlySignedAccounts,
      header.numReadonlyUnsignedAccounts,
    ),
    u32LE(mask),
    keyBytes(options.recentBlockhash),
    Uint8Array.of(compiled.length, accounts.length),
    ...accounts.map((account) => keyBytes(account.pubkey)),
    ...configParts,
    ...headers,
    ...payloads,
    ...Array.from({ length: header.numRequiredSignatures }, () => new Uint8Array(64)),
  ]);
}

export function fakePubkey(seed: number): string {
  const bytes = new Uint8Array(32);
  bytes[0] = seed & 0xff;
  bytes[1] = (seed >> 8) & 0xff;
  bytes[31] = 0xa5;
  if (bytes.every((b) => b === 0)) bytes[0] = 1;
  return encodeBase58(bytes);
}

export function versionLabel(version: TxVersion): string {
  if (version === "legacy") return "Legacy";
  return `Versioned v${version}`;
}
