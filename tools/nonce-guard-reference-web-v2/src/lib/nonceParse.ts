import { SYSTEM_PROGRAM_ID } from "./constants";
import type {
  NonceInstructionKind,
  NonceTransactionHit,
  ParsedNonceInstruction,
} from "./types";

const KIND_ALIASES: Record<string, NonceInstructionKind> = {
  advanceNonce: "advanceNonce",
  advanceNonceAccount: "advanceNonce",
  initializeNonce: "initializeNonce",
  initializeNonceAccount: "initializeNonce",
  authorizeNonce: "authorizeNonce",
  authorizeNonceAccount: "authorizeNonce",
};

type UnknownRecord = Record<string, unknown>;

function asRecord(value: unknown): UnknownRecord | null {
  if (value && typeof value === "object" && !Array.isArray(value)) {
    return value as UnknownRecord;
  }
  return null;
}

function asString(value: unknown): string | null {
  return typeof value === "string" && value.length > 0 ? value : null;
}

export function isSystemProgramInstruction(ix: unknown): boolean {
  const record = asRecord(ix);
  if (!record) return false;
  const program = asString(record.program);
  const programId = asString(record.programId);
  return program === "system" || programId === SYSTEM_PROGRAM_ID;
}

export function parseNonceInstruction(
  ix: unknown,
  isFirstInstruction: boolean,
): ParsedNonceInstruction | null {
  if (!isSystemProgramInstruction(ix)) return null;
  const record = asRecord(ix);
  const parsed = asRecord(record?.parsed);
  if (!parsed) return null;
  const typeName = asString(parsed.type);
  if (!typeName) return null;
  const kind = KIND_ALIASES[typeName];
  if (!kind) return null;
  const info = asRecord(parsed.info) ?? {};
  return {
    kind,
    nonceAccount: asString(info.nonceAccount),
    nonceAuthority: asString(info.nonceAuthority),
    newAuthorized: asString(info.newAuthorized),
    isFirstInstruction,
  };
}

function collectInstructions(tx: unknown): unknown[] {
  const root = asRecord(tx);
  const transaction = asRecord(root?.transaction) ?? root;
  const message = asRecord(transaction?.message);
  const top = Array.isArray(message?.instructions) ? message!.instructions : [];
  const meta = asRecord(root?.meta);
  const innerGroups = Array.isArray(meta?.innerInstructions)
    ? meta!.innerInstructions
    : [];
  const inner: unknown[] = [];
  for (const group of innerGroups) {
    const groupRecord = asRecord(group);
    if (Array.isArray(groupRecord?.instructions)) {
      inner.push(...groupRecord.instructions);
    }
  }
  return [...top, ...inner];
}

export function parseNonceTransaction(
  signature: string,
  tx: unknown,
): NonceTransactionHit | null {
  if (!tx) return null;
  const root = asRecord(tx);
  const transaction = asRecord(root?.transaction) ?? root;
  const message = asRecord(transaction?.message);
  const top = Array.isArray(message?.instructions) ? message!.instructions : [];
  const first = top[0];
  const firstParsed = parseNonceInstruction(first, true);

  const hits: ParsedNonceInstruction[] = [];
  const all = collectInstructions(tx);
  all.forEach((ix, index) => {
    const parsed = parseNonceInstruction(ix, index === 0);
    if (parsed) hits.push(parsed);
  });

  if (hits.length === 0) return null;

  const nonceAccounts = [
    ...new Set(hits.map((hit) => hit.nonceAccount).filter((value): value is string => Boolean(value))),
  ];
  const authorities = [
    ...new Set(
      hits
        .flatMap((hit) => [hit.nonceAuthority, hit.newAuthorized])
        .filter((value): value is string => Boolean(value)),
    ),
  ];

  return {
    signature,
    kinds: [...new Set(hits.map((hit) => hit.kind))],
    firstInstructionIsAdvanceNonce: firstParsed?.kind === "advanceNonce",
    nonceAccounts,
    authorities,
  };
}

export function parseNonceAccountData(accountValue: unknown): {
  authority: string | null;
  blockhash: string | null;
} {
  const value = asRecord(accountValue);
  const data = asRecord(value?.data);
  const parsed = asRecord(data?.parsed);
  const info = asRecord(parsed?.info);
  return {
    authority: asString(info?.authority),
    blockhash: asString(info?.blockhash),
  };
}
