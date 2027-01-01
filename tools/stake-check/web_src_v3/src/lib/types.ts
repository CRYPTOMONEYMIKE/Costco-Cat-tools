export type LookupMode = 'stake' | 'validator'

export type StakeState =
  | 'Active'
  | 'Activating'
  | 'Deactivating'
  | 'Inactive'
  | 'Uninitialized'

export type VerdictLevel = 'healthy' | 'caution' | 'action' | 'unavailable'

export type ValidatorHealthLevel = 'healthy' | 'caution' | 'critical'

export interface Verdict {
  level: VerdictLevel
  title: 'Healthy' | 'Caution' | 'Action Needed' | "Couldn't Check (RPC Unavailable)"
  summary: string
  reasons: string[]
}

export interface EpochCredit {
  epoch: number
  credits: string
  previousCredits: string
  earned: string
}

export interface ValidatorSnapshot {
  votePubkey: string
  nodePubkey: string
  commission: number
  commissionBps: number | null
  delinquent: boolean
  activatedStakeLamports: bigint
  activatedStakeShare: number | null
  lastVote: number
  rootSlot: number
  epochCredits: EpochCredit[]
  health: ValidatorHealthLevel
  healthFlags: string[]
}

export interface LockupInfo {
  custodian: string
  epoch: number
  unixTimestamp: number
  active: boolean
}

export interface StakeReport {
  kind: 'stake'
  source: 'live' | 'example'
  exampleLabel: string | null
  address: string
  currentEpoch: number
  stakeState: StakeState
  accountLamports: bigint
  rentExemptReserveLamports: bigint
  stakedLamports: bigint
  votePubkey: string | null
  staker: string | null
  withdrawer: string | null
  authoritiesMatch: boolean | null
  lockup: LockupInfo | null
  validator: ValidatorSnapshot | null
  validatorMissing: boolean
  solUsd: number | null
  verdict: Verdict
}

export interface WalletReport {
  kind: 'wallet'
  source: 'live' | 'example'
  address: string
  owner: string
  verdict: Verdict
}

export interface OtherAccountReport {
  kind: 'other'
  source: 'live' | 'example'
  address: string
  owner: string
  isVoteAccount: boolean
  verdict: Verdict
}

export interface MissingAccountReport {
  kind: 'missing'
  address: string
  verdict: Verdict
}

export interface ValidatorReport {
  kind: 'validator'
  source: 'live' | 'example'
  exampleLabel: string | null
  currentEpoch: number
  validator: ValidatorSnapshot
  solUsd: number | null
  verdict: Verdict
}

export interface RpcUnavailableReport {
  kind: 'rpc-unavailable'
  verdict: Verdict
}

export type CheckReport =
  | StakeReport
  | WalletReport
  | OtherAccountReport
  | MissingAccountReport
  | ValidatorReport
  | RpcUnavailableReport

