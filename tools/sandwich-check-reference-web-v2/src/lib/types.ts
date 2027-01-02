export type CheckStatus = "sandwiched" | "clean" | "unchecked" | "not_a_swap";

export type ReportStatus =
  | CheckStatus
  | "partial"
  | "no_swaps";

export type SwapDirection = "buy" | "sell";

export type TokenDelta = {
  account: string;
  owner: string;
  mint: string;
  deltaUi: number;
  decimals: number;
};

export type ParsedTx = {
  signature: string;
  index: number;
  success: boolean;
  feePayer: string;
  signers: string[];
  accountKeys: string[];
  feeLamports: number;
  /** Native SOL change in lamports, keyed by account pubkey. */
  solDeltaLamports: Record<string, number>;
  tokenDeltas: TokenDelta[];
};

export type ParsedBlock = {
  slot: number;
  transactions: ParsedTx[];
  complete: boolean;
};

export type SwapLeg = {
  signature: string;
  index: number;
  trader: string;
  signers: string[];
  direction: SwapDirection;
  tokenMint: string;
  quoteMint: string;
  tokenAmount: number;
  quoteAmount: number;
  vaultAccounts: string[];
  poolHint: string;
  netSol: number;
  netUsdc: number;
  isArbitrage: boolean;
  isQuoteOnlyRoute: boolean;
};

export type SandwichHit = {
  slot: number;
  poolAddress: string;
  tokenMint: string;
  attacker: string;
  frontRunIndex: number;
  victimIndex: number;
  backRunIndex: number;
  frontRunSignature: string;
  victimSignature: string;
  backRunSignature: string;
  estimatedLossSol: number;
  estimatedLossUsd: number | null;
  botProfitSol: number;
  victimDirection: SwapDirection;
  heuristics: string[];
};

export type VictimCheck = {
  status: CheckStatus;
  message: string;
  slot: number | null;
  victimSignature: string;
  victimIndex: number | null;
  hit: SandwichHit | null;
};

export type ScanProgress = {
  phase: string;
  current: number;
  total: number;
};

export type PriceContext = {
  name: string | null;
  symbol: string | null;
  priceUsd: number | null;
  poolAddress: string | null;
  poolName: string | null;
};

export type RpcTokenBalance = {
  accountIndex: number;
  mint: string;
  owner?: string;
  uiTokenAmount: {
    amount: string;
    decimals: number;
    uiAmount: number | null;
    uiAmountString?: string;
  };
};

export type RpcAccountKey =
  | string
  | {
      pubkey: string;
      signer?: boolean;
      writable?: boolean;
    };

export type RpcBlockTransaction = {
  meta: {
    err: unknown;
    fee?: number;
    preBalances?: number[];
    postBalances?: number[];
    preTokenBalances?: RpcTokenBalance[] | null;
    postTokenBalances?: RpcTokenBalance[] | null;
    loadedAddresses?: {
      writable?: string[];
      readonly?: string[];
    } | null;
  } | null;
  transaction: {
    signatures?: string[];
    accountKeys?: RpcAccountKey[];
    message?: {
      accountKeys?: RpcAccountKey[];
    };
  };
};

export type RpcBlock = {
  blockhash?: string;
  transactions?: RpcBlockTransaction[];
};

export type SignatureInfo = {
  signature: string;
  slot: number;
  err: unknown;
  transactionIndex?: number;
};

