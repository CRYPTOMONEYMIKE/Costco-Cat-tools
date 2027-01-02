import { asBigInt } from './format.ts'
import type { EpochCredit, ValidatorHealthLevel, ValidatorSnapshot } from './types.ts'

export interface VoteAccountRecord {
  votePubkey: string
  nodePubkey: string
  activatedStake: number | string
  commission: number
  inflationRewardsCommissionBps?: number
  epochVoteAccount?: boolean
  lastVote: number
  rootSlot: number
  epochCredits: Array<[number, number | string, number | string]>
}

export interface VoteAccountsResult {
  current: VoteAccountRecord[]
  delinquent: VoteAccountRecord[]
}

export function scoreValidatorHealth(input: {
  commission: number
  delinquent: boolean
}): { level: ValidatorHealthLevel; flags: string[] } {
  const flags: string[] = []

  if (input.delinquent) {
    flags.push('This validator is delinquent, so it is earning 0% staking rewards right now.')
  }
  if (input.commission >= 100) {
    flags.push('Zero-Reward / 100% Commission Trap: the validator keeps every reward.')
  } else if (input.commission > 10) {
    flags.push(`Caution: commission is ${input.commission}%, which is higher than 10%.`)
  }

  if (input.delinquent || input.commission >= 100) {
    return { level: 'critical', flags }
  }
  if (input.commission > 10) {
    return { level: 'caution', flags }
  }
  return { level: 'healthy', flags }
}

function toEpochCredits(
  rows: Array<[number, number | string, number | string]> | undefined,
): EpochCredit[] {
  if (!rows) return []
  return rows.map(([epoch, credits, previousCredits]) => {
    const current = asBigInt(credits) ?? 0n
    const previous = asBigInt(previousCredits) ?? 0n
    const earned = current >= previous ? current - previous : 0n
    return {
      epoch,
      credits: current.toString(),
      previousCredits: previous.toString(),
      earned: earned.toString(),
    }
  })
}

export function findVoteAccount(
  voteAccounts: VoteAccountsResult,
  votePubkey: string,
): { record: VoteAccountRecord; delinquent: boolean } | null {
  const current = voteAccounts.current.find((item) => item.votePubkey === votePubkey)
  if (current) return { record: current, delinquent: false }
  const delinquent = voteAccounts.delinquent.find((item) => item.votePubkey === votePubkey)
  if (delinquent) return { record: delinquent, delinquent: true }
  return null
}

export function totalActivatedStake(voteAccounts: VoteAccountsResult): bigint {
  let total = 0n
  for (const record of [...voteAccounts.current, ...voteAccounts.delinquent]) {
    total += asBigInt(record.activatedStake) ?? 0n
  }
  return total
}

export function toValidatorSnapshot(
  record: VoteAccountRecord,
  delinquent: boolean,
  networkStakeLamports: bigint | null,
): ValidatorSnapshot {
  const activatedStakeLamports = asBigInt(record.activatedStake) ?? 0n
  const health = scoreValidatorHealth({ commission: record.commission, delinquent })
  const share =
    networkStakeLamports && networkStakeLamports > 0n
      ? Number(activatedStakeLamports) / Number(networkStakeLamports)
      : null

  return {
    votePubkey: record.votePubkey,
    nodePubkey: record.nodePubkey,
    commission: record.commission,
    commissionBps:
      typeof record.inflationRewardsCommissionBps === 'number'
        ? record.inflationRewardsCommissionBps
        : null,
    delinquent,
    activatedStakeLamports,
    activatedStakeShare: share,
    lastVote: record.lastVote,
    rootSlot: record.rootSlot,
    epochCredits: toEpochCredits(record.epochCredits),
    health: health.level,
    healthFlags: health.flags,
  }
}

