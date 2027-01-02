export type LoaderKind = 'upgradeable' | 'bpf-loader-2' | 'bpf-loader-1' | 'native' | 'other'

export type AuthorityKind =
  | 'single-wallet'
  | 'off-curve-pda'
  | 'recognized-squads-v4'
  | 'recognized-squads-v3'
  | 'recognized-spl-governance'
  | 'program-controlled'

export type VerdictKind =
  | 'immutable'
  | 'upgradeable-program'
  | 'upgradeable-wallet'
  | 'rpc-unavailable'
  | 'not-program'
  | 'not-found'
  | 'invalid-input'
  | 'secret-blocked'

export type AccountSnapshot = {
  executable: boolean
  owner: string
  lamports: number
  data: unknown
}

export type AuthorityReport = {
  address: string
  kind: AuthorityKind
  ownerProgram: string | null
  accountExists: boolean
  recognizedName: string | null
  summary: string
}

export type AnalysisSuccess = {
  ok: true
  source: 'live' | 'example'
  verdict: Extract<VerdictKind, 'immutable' | 'upgradeable-program' | 'upgradeable-wallet' | 'not-program' | 'not-found'>
  title: string
  kidSummary: string
  programId: string
  programLabel: string | null
  executable: boolean | null
  bpfLoader: string | null
  loaderKind: LoaderKind | null
  programData: string | null
  upgradeAuthority: string | null
  authority: AuthorityReport | null
  lastUpgradedSlot: number | null
  lastUpgradedUnix: number | null
  notes: string[]
}

export type AnalysisFailure = {
  ok: false
  source: 'live' | 'example'
  verdict: Extract<VerdictKind, 'rpc-unavailable' | 'invalid-input' | 'secret-blocked'>
  title: string
  kidSummary: string
  programId: string | null
  notes: string[]
}

export type AnalysisResult = AnalysisSuccess | AnalysisFailure

export type KnownProgram = {
  name: string
  programId: string
  blurb: string
}

