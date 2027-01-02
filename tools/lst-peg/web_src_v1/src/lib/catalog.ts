export const SOL_MINT = "So11111111111111111111111111111111111111112";
export const JUPITER_PRICE_URL = "https://lite-api.jup.ag/price/v3";
export const SOLANA_RPC_URL = "https://solana-rpc.publicnode.com";

export type LstKind = "spl-stake-pool" | "marinade" | "market-only";

export type CuratedLst = {
  symbol: string;
  name: string;
  mint: string;
  kind: LstKind;
  pool?: string;
  marinadeState?: string;
  notes: string;
};

export const CURATED_LSTS: CuratedLst[] = [
  {
    symbol: "JitoSOL",
    name: "Jito Staked SOL",
    mint: "J1toso1uCk3RLmjorhTtrVwY9HJ7X8V9yYac6Y7kGCPn",
    pool: "Jito4APyf642JPZPx3hGc6WWJ8zPKtRbRs4P815Awbb",
    kind: "spl-stake-pool",
    notes: "Canonical SPL Stake Pool, verified live.",
  },
  {
    symbol: "bSOL",
    name: "BlazeStake Staked SOL",
    mint: "bSo13r4TkiE4KumL71LsHTPpL2euBYLFx6h9HP3piy1",
    pool: "stk9ApL5HeVAwPLr3TLhDXdZS8ptVu7zp6ov8HFDuMi",
    kind: "spl-stake-pool",
    notes: "Canonical SPL Stake Pool, verified live.",
  },
  {
    symbol: "jupSOL",
    name: "Jupiter Staked SOL",
    mint: "jupSoLaHXQiZZTSfEWMTRRgpnyFm8f6sZdosWBjx93v",
    pool: "8VpRhuxa7sUUepdY3kQiTmX9rS5vx4WgaXiAnXq4KCtr",
    kind: "spl-stake-pool",
    notes: "Sanctum-compatible SPL Stake Pool layout, verified live.",
  },
  {
    symbol: "bonkSOL",
    name: "Bonk Staked SOL",
    mint: "BonK1YhkXEGLZzwtcvRTip3gAL9nCeQD7ppZBLXhtTs",
    pool: "ArAQfbzsdotoKB5jJcZa3ajQrrPcWr2YQoDAEAiFxJAC",
    kind: "spl-stake-pool",
    notes: "Sanctum SPL Stake Pool layout, verified live.",
  },
  {
    symbol: "dSOL",
    name: "Drift Staked SOL",
    mint: "Dso1bDeDjCQxTrWHqUUi63oBvV7Mdm6WaobLbQ7gnPQ",
    pool: "9mhGNSPArRMHpLDMSmxAvuoizBqtBGqYdT8WGuqgxNdn",
    kind: "spl-stake-pool",
    notes: "Sanctum SPL Stake Pool layout, verified live.",
  },
  {
    symbol: "bbSOL",
    name: "Bybit Staked SOL",
    mint: "Bybit2vBJGhPF52GBdNaQfUJ6ZpThSgHBobjWZpLPb4B",
    pool: "2aMLkB5p5gVvCwKkdSo5eZAL1WwhZbxezQr1wxiynRhq",
    kind: "spl-stake-pool",
    notes: "Mint confirmed from the live pool account, not from older third-party lists.",
  },
  {
    symbol: "hSOL",
    name: "Helius Staked SOL",
    mint: "he1iusmfkpAdwvxLNGV8Y1iSbj4rUy6yMhEA3fotn9A",
    pool: "3wK2g8ZdzAH8FJ7PKr2RcvGh7V9VYson5hrVsJM5Lmws",
    kind: "spl-stake-pool",
    notes: "Sanctum SPL Stake Pool layout, verified live.",
  },
  {
    symbol: "mSOL",
    name: "Marinade Staked SOL",
    mint: "mSoLzYCxHdYgdzU16g5QSh3i5K3z3KZK7ytfqcJm7So",
    marinadeState: "8szGkuLTAux9XMgZ2vtY39jVSowEcpBfFfD8hXSEqdGC",
    kind: "marinade",
    notes: "Fair value uses Marinade's live-verified msol_price field.",
  },
  {
    symbol: "INF",
    name: "Sanctum Infinity",
    mint: "5oVNBeEEQvYi1cX3ir8Dx5n1P7pdxydbGF2X4TxVusJm",
    kind: "market-only",
    notes: "INF is a basket token, not an SPL Stake Pool, so this page shows market price only.",
  },
];

export function findCuratedByAddress(address: string): CuratedLst | undefined {
  return CURATED_LSTS.find(
    (item) => item.mint === address || item.pool === address || item.marinadeState === address,
  );
}

export function findCuratedByMint(mint: string): CuratedLst | undefined {
  return CURATED_LSTS.find((item) => item.mint === mint);
}


