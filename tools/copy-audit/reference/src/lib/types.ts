export type TradeSide = 'buy' | 'sell' | 'transfer_in' | 'transfer_out'

export type AuditWindow = '7d' | '30d' | '90d' | 'all'

export type CopyDelayId = '1b' | '2b' | '5s' | '15s'

export interface PricePoint {
  t: number
  price: number
}

export interface LedgerEvent {
  id: string
  signature?: string
  slot: number
  blockTime: number
  mint: string
  symbol: string
  side: TradeSide
  tokenAmount: number
  quoteUsd: number
  priceUsd: number
  marketCapUsd?: number
  liquidityUsd?: number
}

export interface ClosedTrade {
  id: string
  mint: string
  symbol: string
  buyTime: number
  sellTime: number
  buySlot: number
  sellSlot: number
  holdSeconds: number
  holdBlocks: number
  tokenAmount: number
  costUsd: number
  proceedsUsd: number
  pnlUsd: number
  returnPct: number
  bought: boolean
  transferredIn: boolean
  basisKnown: boolean
  marketCapUsd?: number
  liquidityUsd?: number
  pricePath: PricePoint[]
}

export interface StripOutResult {
  totalPnlUsd: number
  bestTradePnlUsd: number
  bestTradeId: string | null
  bestTradeSymbol: string | null
  pnlWithoutBestUsd: number
  pctOfProfitFromBest: number
}

export interface WinRateResult {
  closedCount: number
  wins: number
  losses: number
  winRate: number
  realizedPnlUsd: number
}

export interface TrapFlag {
  id: 'sold_without_buy' | 'unmatched_sell' | 'ultra_short_hold' | 'microcap_exit'
  title: string
  detail: string
  count: number
  severity: 'high' | 'medium'
}

export interface CopySimTrade {
  tradeId: string
  symbol: string
  leaderReturnPct: number
  copierReturnPct: number
  leaderPnlUsd: number
  copierPnlUsd: number
}

export interface CopySimResult {
  delaySeconds: number
  buySizeUsd: number
  feeSlippagePct: number
  leaderCurve: number[]
  copierCurve: number[]
  leaderPnlUsd: number
  copierPnlUsd: number
  medianCopierReturnPct: number
  medianLeaderReturnPct: number
  trades: CopySimTrade[]
}

export interface AuditResult {
  window: AuditWindow
  trades: ClosedTrade[]
  winRate: WinRateResult
  stripOut: StripOutResult
  flags: TrapFlag[]
  adjustedPnlUsd: number
  headlinePnlUsd: number
}

export interface ScanMeta {
  source: 'preset' | 'live'
  label: string
  address: string
  partialHistory: boolean
  windowNote: string
  txCount: number
  eventCount: number
  solPriceUsd: number
  scannedAt: number
}

export interface WalletAudit {
  meta: ScanMeta
  events: LedgerEvent[]
  trades: ClosedTrade[]
}

export interface SecretHit {
  kind: 'seed' | 'xprv' | 'hex_key' | 'base58_secret' | 'json_keypair'
  message: string
}
