export type ChainKind = "solana" | "evm";

export type EvmChainId = "1" | "8453" | "42161" | "56" | "137";

export type Grade = "A" | "B" | "C" | "D" | "F";

export type FindingSeverity = "info" | "caution" | "danger";

export type LookupStatusKind =
  | "ok"
  | "demo"
  | "timeout"
  | "rate_limit"
  | "forbidden"
  | "network"
  | "invalid"
  | "upstream"
  | "partial";

export interface TechnicalReceipt {
  label: string;
  value: string;
}

export interface Finding {
  id: string;
  severity: FindingSeverity;
  title: string;
  plainEnglish: string;
  receipts: TechnicalReceipt[];
}

export interface ScanResult {
  address: string;
  chainKind: ChainKind;
  chainLabel: string;
  chainId?: EvmChainId;
  score: number;
  grade: Grade;
  riskyDelegateCount: number;
  riskyApprovalCount: number;
  emptyReclaimableCount: number;
  findings: Finding[];
  notes: string[];
  source: "live" | "demo";
  provider: string;
  status: LookupStatusKind;
  statusMessage: string;
}

export interface LookupFailure {
  ok: false;
  status: LookupStatusKind;
  message: string;
}

export interface LookupSuccess {
  ok: true;
  result: ScanResult;
}

export type LookupOutcome = LookupSuccess | LookupFailure;

export const EVM_CHAINS: { id: EvmChainId; label: string }[] = [
  { id: "1", label: "Ethereum" },
  { id: "8453", label: "Base" },
  { id: "42161", label: "Arbitrum" },
  { id: "56", label: "BSC" },
  { id: "137", label: "Polygon" },
];

export function chainLabelFor(kind: ChainKind, chainId?: EvmChainId): string {
  if (kind === "solana") return "Solana";
  return EVM_CHAINS.find((chain) => chain.id === chainId)?.label ?? "Ethereum";
}
