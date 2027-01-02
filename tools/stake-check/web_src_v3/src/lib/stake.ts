import { STAKE_PROGRAM_ID, SYSTEM_PROGRAM_ID } from './address.ts'
import { asBigInt, asNumber, U64_MAX } from './format.ts'
import type { LockupInfo, StakeState } from './types.ts'

export interface ParsedStakeAccount {
  type: string
  staker: string | null
  withdrawer: string | null
  rentExemptReserveLamports: bigint
  lockup: LockupInfo | null
  votePubkey: string | null
  stakedLamports: bigint
  activationEpoch: bigint | null
  deactivationEpoch: bigint | null
}

export interface AccountInfoValue {
  lamports: number
  owner: string
  data: unknown
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null
}

export function classifyAccountKind(
  account: AccountInfoValue | null,
): 'missing' | 'wallet' | 'stake' | 'other' {
  if (account === null) return 'missing'
  if (account.owner === SYSTEM_PROGRAM_ID) return 'wallet'
  if (account.owner === STAKE_PROGRAM_ID) return 'stake'
  return 'other'
}

export function parseStakeAccount(account: AccountInfoValue): ParsedStakeAccount | null {
  if (!isRecord(account.data)) return null
  const parsed = account.data.parsed
  if (!isRecord(parsed)) return null
  const type = typeof parsed.type === 'string' ? parsed.type : 'unknown'
  const info = isRecord(parsed.info) ? parsed.info : {}
  const meta = isRecord(info.meta) ? info.meta : {}
  const authorized = isRecord(meta.authorized) ? meta.authorized : {}
  const lockupRaw = isRecord(meta.lockup) ? meta.lockup : null
  const stake = isRecord(info.stake) ? info.stake : null
  const delegation = stake && isRecord(stake.delegation) ? stake.delegation : null

  const rent = asBigInt(
    typeof meta.rentExemptReserve === 'string' || typeof meta.rentExemptReserve === 'number'
      ? meta.rentExemptReserve
      : 2_282_880,
  )

  const lockup =
    lockupRaw === null
      ? null
      : {
          custodian: typeof lockupRaw.custodian === 'string' ? lockupRaw.custodian : SYSTEM_PROGRAM_ID,
          epoch: asNumber(lockupRaw.epoch as string | number | undefined) ?? 0,
          unixTimestamp: asNumber(lockupRaw.unixTimestamp as string | number | undefined) ?? 0,
          active: false,
        }

  return {
    type,
    staker: typeof authorized.staker === 'string' ? authorized.staker : null,
    withdrawer: typeof authorized.withdrawer === 'string' ? authorized.withdrawer : null,
    rentExemptReserveLamports: rent ?? 2_282_880n,
    lockup,
    votePubkey: delegation && typeof delegation.voter === 'string' ? delegation.voter : null,
    stakedLamports:
      delegation === null
        ? 0n
        : (asBigInt(delegation.stake as string | number | undefined) ?? 0n),
    activationEpoch:
      delegation === null ? null : asBigInt(delegation.activationEpoch as string | number | undefined),
    deactivationEpoch:
      delegation === null
        ? null
        : asBigInt(delegation.deactivationEpoch as string | number | undefined),
  }
}

export function classifyStakeState(
  parsed: ParsedStakeAccount | null,
  currentEpoch: number,
): StakeState {
  if (parsed === null || parsed.type === 'uninitialized') return 'Uninitialized'
  if (parsed.type === 'initialized' || parsed.activationEpoch === null || parsed.deactivationEpoch === null) {
    return 'Inactive'
  }

  const epoch = BigInt(currentEpoch)
  if (parsed.deactivationEpoch < epoch) return 'Inactive'
  if (parsed.deactivationEpoch === epoch) return 'Deactivating'
  if (parsed.deactivationEpoch !== U64_MAX && parsed.deactivationEpoch > epoch) return 'Deactivating'
  if (parsed.activationEpoch >= epoch) return 'Activating'
  return 'Active'
}

export function authoritiesMatch(staker: string | null, withdrawer: string | null): boolean | null {
  if (!staker || !withdrawer) return null
  return staker === withdrawer
}

export function isLockupActive(
  lockup: Pick<LockupInfo, 'epoch' | 'unixTimestamp'> | null,
  currentEpoch: number,
  nowUnixSeconds: number,
): boolean {
  if (lockup === null) return false
  const epochActive = lockup.epoch > 0 && lockup.epoch > currentEpoch
  const timeActive = lockup.unixTimestamp > 0 && lockup.unixTimestamp > nowUnixSeconds
  return epochActive || timeActive
}

export function withLockupStatus(
  lockup: LockupInfo | null,
  currentEpoch: number,
  nowUnixSeconds: number,
): LockupInfo | null {
  if (lockup === null) return null
  return {
    ...lockup,
    active: isLockupActive(lockup, currentEpoch, nowUnixSeconds),
  }
}

