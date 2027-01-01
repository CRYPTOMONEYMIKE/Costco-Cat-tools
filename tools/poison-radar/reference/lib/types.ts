export type AssetKind = "SOL" | "USDC" | "SPL";

export type TransferDirection = "in" | "out" | "other";

export interface WalletTransfer {
  signature: string;
  slot?: number;
  blockTime?: number | null;
  counterparty: string;
  direction: TransferDirection;
  asset: AssetKind;
  mint?: string;
  amount: number;
  rawAmount: string;
  dust: boolean;
}

export interface LookalikeMatch {
  prefixLength: number;
  suffixLength: number;
  prefix: string;
  suffix: string;
}

export interface SpoofPair {
  realAddress: string;
  spoofAddress: string;
  realLabel?: string;
  match: LookalikeMatch;
  dustTransfers: WalletTransfer[];
  realTransfers: WalletTransfer[];
}

export interface DustFlood {
  sender: string;
  count: number;
  transfers: WalletTransfer[];
}

export type VerdictLevel = "HIGH RISK" | "CAUTION" | "CLEAN";

export interface ScanReport {
  wallet: string;
  source: "live" | "demo";
  demoId?: string;
  demoLabel?: string;
  scannedCount: number;
  transfers: WalletTransfer[];
  spoofPairs: SpoofPair[];
  dustFloods: DustFlood[];
  dustPingCount: number;
  verdict: VerdictLevel;
  headline: string;
  technical: string[];
}

export type DiffVerdict =
  | "EXACT MATCH — SAFE TO SEND"
  | "SPOOF ALERT — MATCHING ENDS, DIFFERENT MIDDLE!"
  | "DIFFERENT ADDRESS"
  | "INVALID ADDRESS"
  | "SECRET BLOCKED";

export interface CharDiffCell {
  char: string;
  kind: "match" | "prefix" | "suffix" | "diff" | "missing";
}

export interface AddressDiffResult {
  verdict: DiffVerdict;
  explanation: string;
  expected: string;
  pasted: string;
  chain: "solana" | "evm" | "unknown";
  prefixLength: number;
  suffixLength: number;
  expectedCells: CharDiffCell[];
  pastedCells: CharDiffCell[];
}

export interface DemoWallet {
  id: "poisoned" | "dust" | "clean";
  buttonLabel: string;
  title: string;
  wallet: string;
  summaryHint: string;
  transfers: WalletTransfer[];
}
