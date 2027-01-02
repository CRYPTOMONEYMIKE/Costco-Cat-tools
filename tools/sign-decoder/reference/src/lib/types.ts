export type TxVersion = "legacy" | 0 | 1;

export type VerdictLevel = "stop" | "caution" | "standard";

export interface AccountMeta {
  pubkey: string;
  signer: boolean;
  writable: boolean;
  source: "static" | "lookup-writable" | "lookup-readonly";
  lookupTable?: string;
  lookupIndex?: number;
}

export interface AddressTableLookup {
  accountKey: string;
  writableIndexes: number[];
  readonlyIndexes: number[];
}

export interface V1Config {
  priorityFeeLamports: bigint | null;
  computeUnitLimit: number | null;
  loadedAccountsDataSizeLimit: number | null;
  heapSize: number | null;
  mask: number;
}

export interface CompiledInstruction {
  programIdIndex: number;
  accountIndexes: number[];
  data: Uint8Array;
}

export interface DecodedTransaction {
  version: TxVersion;
  signatures: Uint8Array[];
  header: {
    numRequiredSignatures: number;
    numReadonlySignedAccounts: number;
    numReadonlyUnsignedAccounts: number;
  };
  staticAccountKeys: string[];
  accounts: AccountMeta[];
  recentBlockhash: string;
  instructions: CompiledInstruction[];
  addressTableLookups: AddressTableLookup[];
  v1Config: V1Config | null;
  feePayer: string;
  serialized: Uint8Array;
}

export type RiskSeverity = "critical" | "high" | "info";

export interface RiskFlag {
  id: string;
  severity: RiskSeverity;
  title: string;
  detail: string;
  instructionIndex?: number;
}

export interface ParsedInstruction {
  index: number;
  inner: boolean;
  parentIndex?: number;
  programId: string;
  programName: string;
  accounts: string[];
  data: Uint8Array;
  dataBase58: string;
  kind: string;
  title: string;
  explanation: string;
  risk: RiskSeverity | null;
  fields: Record<string, string>;
}

export interface SolBalanceChange {
  account: string;
  preLamports: bigint;
  postLamports: bigint;
  deltaLamports: bigint;
}

export interface TokenBalanceChange {
  account: string;
  mint: string;
  owner: string;
  decimals: number;
  preAmount: bigint;
  postAmount: bigint;
  deltaAmount: bigint;
  symbol?: string;
}

export interface SimulationResult {
  ok: boolean;
  err: unknown;
  logs: string[];
  unitsConsumed: number | null;
  replacementBlockhash?: string;
}

export interface AnalysisResult {
  source: "raw" | "signature" | "scenario";
  versionLabel: string;
  verdict: VerdictLevel;
  verdictTitle: string;
  kidSummary: string;
  technicalSummary: string;
  flags: RiskFlag[];
  instructions: ParsedInstruction[];
  accounts: AccountMeta[];
  feePayer: string;
  signatures: string[];
  recentBlockhash: string;
  addressTableLookups: AddressTableLookup[];
  v1Config: V1Config | null;
  usesAddressLookupTables: boolean;
  rawBase64?: string;
  signature?: string;
  slot?: number;
  feeLamports?: bigint;
  success?: boolean;
  solChanges?: SolBalanceChange[];
  tokenChanges?: TokenBalanceChange[];
  scenarioId?: string;
  scenarioTitle?: string;
}
