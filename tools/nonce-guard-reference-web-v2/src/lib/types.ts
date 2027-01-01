export type VerdictKind = "safe" | "caution" | "compromised" | "unfunded" | "error";

export type SecretKind = "seed" | "private-key" | "json-bytes";

export type GuardResult =
  | { ok: true; address: string }
  | { ok: false; kind: SecretKind | "invalid"; message: string };

export type OwnerStatus = "system" | "unfunded" | "reassigned";

export type NonceInstructionKind =
  | "advanceNonce"
  | "initializeNonce"
  | "authorizeNonce";

export type ParsedNonceInstruction = {
  kind: NonceInstructionKind;
  nonceAccount: string | null;
  nonceAuthority: string | null;
  newAuthorized: string | null;
  isFirstInstruction: boolean;
};

export type NonceTransactionHit = {
  signature: string;
  kinds: NonceInstructionKind[];
  firstInstructionIsAdvanceNonce: boolean;
  nonceAccounts: string[];
  authorities: string[];
};

export type NonceAccountView = {
  address: string;
  exists: boolean;
  authority: string | null;
  blockhash: string | null;
  lamports: number | null;
  authorityIsWallet: boolean | null;
  externalAuthority: boolean;
};

export type AccountSnapshot = {
  owner: string | null;
  lamports: number | null;
  executable: boolean | null;
  space: number | null;
  dataPreview: string | null;
  parsedProgram: string | null;
};

export type ScanSuccess = {
  ok: true;
  demo: boolean;
  address: string;
  verdict: Exclude<VerdictKind, "error">;
  ownerStatus: OwnerStatus;
  ownerProgram: string | null;
  account: AccountSnapshot | null;
  nonceTxCount: number;
  nonceTransactions: NonceTransactionHit[];
  nonceAccounts: NonceAccountView[];
  signaturesChecked: number;
  rpcEndpoint: string | null;
  historyIncomplete: boolean;
};

export type ScanFailure = {
  ok: false;
  demo: boolean;
  address: string | null;
  verdict: "error";
  message: string;
};

export type ScanResult = ScanSuccess | ScanFailure;

export type VerdictCardModel = {
  title: string;
  badge: "Safe" | "Caution" | "Compromised" | "Unfunded";
  ownerStatus: string;
  nonceTxCountLabel: string;
  addressShort: string;
  footer: string;
  demoLabel: string | null;
};
