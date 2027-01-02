export type Grade = 'A' | 'B' | 'C' | 'D' | 'F'
export type CheckStatus = 'pass' | 'warn' | 'fail' | 'unknown'
export type CheckId = 'authority' | 'holders' | 'liquidity' | 'age' | 'flags'
export type DataSource = 'live' | 'demo' | 'partial'

export interface RiskFlag {
  name: string
  level: string
  description: string
  value?: string
}

export interface HolderRow {
  pct: number
  insider: boolean
  isLp: boolean
  owner?: string
}

export interface TokenSnapshot {
  mint: string
  name: string
  symbol: string
  source: DataSource
  notes: string[]
  mintAuthority: string | null
  freezeAuthority: string | null
  authoritiesKnown: boolean
  topHolders: HolderRow[]
  holdersKnown: boolean
  graphInsidersDetected: number | null
  liquidityUsd: number | null
  lpLockedPct: number | null
  marketCapUsd: number | null
  pairCreatedAt: number | null
  volumeH24: number | null
  buysH24: number | null
  sellsH24: number | null
  risks: RiskFlag[]
  risksKnown: boolean
  rugged: boolean
  jupVerified: boolean
  jupStrict: boolean
  creator: string | null
  creatorBalancePct: number | null
  mutableMetadata: boolean | null
  rugcheckScoreNormalised: number | null
  fetchedAt: string
  demoLabel?: string
}

export interface CheckResult {
  id: CheckId
  title: string
  score: number
  max: 20
  status: CheckStatus
  plain: string
  technical: string[]
}

export interface Scorecard {
  mint: string
  name: string
  symbol: string
  score: number
  grade: Grade
  checks: CheckResult[]
  takeaway: string
  source: DataSource
  notes: string[]
  fetchedAt: string
  demoLabel?: string
  snapshot: TokenSnapshot
}

export interface LookupSuccess {
  ok: true
  card: Scorecard
}

export interface LookupFailure {
  ok: false
  error: string
  notes: string[]
}

export type LookupResult = LookupSuccess | LookupFailure
