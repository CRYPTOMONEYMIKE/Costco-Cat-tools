import { buildStakeVerdict } from './verdict.ts'
import { toValidatorSnapshot, type VoteAccountRecord } from './validator.ts'
import type { StakeReport } from './types.ts'

export interface ExampleCase {
  id: 'healthy' | 'trap' | 'lockup'
  title: string
  blurb: string
  report: StakeReport
}

const EXAMPLE_EPOCH = 1100
const NOW = 1_830_297_600 // 2028-01-01 UTC, so the demo lockup stays in the future

function credits(startEpoch: number, start: bigint): VoteAccountRecord['epochCredits'] {
  const rows: VoteAccountRecord['epochCredits'] = []
  let previous = start
  for (let i = 0; i < 5; i += 1) {
    const next = previous + 1_250_000n
    rows.push([startEpoch + i, next.toString(), previous.toString()])
    previous = next
  }
  return rows
}

function snapshot(
  record: VoteAccountRecord,
  delinquent: boolean,
): StakeReport['validator'] {
  return toValidatorSnapshot(record, delinquent, 400_000_000_000_000_000n)
}

function finish(draft: Omit<StakeReport, 'verdict'>): StakeReport {
  return { ...draft, verdict: buildStakeVerdict(draft) }
}

const healthyValidator = snapshot(
  {
    votePubkey: 'Ah3EqrA2aD8ZdiNVyvFmWMvHFSHg2UZhKDi2a6FwEJB7',
    nodePubkey: 'GUj7pKr72rAsV8rwyGFis9vL73mHBA5h7VGvapr4RQt9',
    activatedStake: '2500000000000',
    commission: 5,
    inflationRewardsCommissionBps: 500,
    lastVote: 480000000,
    rootSlot: 479999900,
    epochCredits: credits(1096, 10_000_000n),
  },
  false,
)

const trapValidator = snapshot(
  {
    votePubkey: 'CiR2KSQ3jwsQeRCTDFxBLdQye5zWpXujoQ72UUjXuaUb',
    nodePubkey: 'HKzEZaEWsjXtg6GFYU9qcKJtMSWFzUQ3gMoRRwAi3s7f',
    activatedStake: '1800000000000',
    commission: 100,
    inflationRewardsCommissionBps: 10_000,
    lastVote: 470000000,
    rootSlot: 469999000,
    epochCredits: [
      [1096, '9000000', '9000000'],
      [1097, '9000000', '9000000'],
      [1098, '9000000', '9000000'],
      [1099, '9000000', '9000000'],
      [1100, '9000000', '9000000'],
    ],
  },
  true,
)

const lockupValidator = snapshot(
  {
    votePubkey: 'DsL6YqepMQmrufe93a2WBnVpFDcdyJJv7xgBw8DGB2wQ',
    nodePubkey: '5i7u4VoesGsperyWzSk5VVMB4HXNGwuT8q2T2q9SiaiM',
    activatedStake: '900000000000',
    commission: 7,
    inflationRewardsCommissionBps: 700,
    lastVote: 480000100,
    rootSlot: 480000000,
    epochCredits: credits(1096, 8_000_000n),
  },
  false,
)

export const EXAMPLE_CASES: ExampleCase[] = [
  {
    id: 'healthy',
    title: 'Healthy Active Stake',
    blurb: '5% commission, active voting, matching staker and withdrawer, no lockup.',
    report: finish({
      kind: 'stake',
      source: 'example',
      exampleLabel: 'Example / Replay Data',
      address: '7P8iENh4jaRDPbMo34513X9B87MwMQqNdpwAyL2VNRGe',
      currentEpoch: EXAMPLE_EPOCH,
      stakeState: 'Active',
      accountLamports: 5_002_282_880n,
      rentExemptReserveLamports: 2_282_880n,
      stakedLamports: 5_000_000_000n,
      votePubkey: healthyValidator?.votePubkey ?? null,
      staker: 'D4pdUpnjfr55EBrkcgKg2SWRVaLSwNaAMtKrZknoNP9D',
      withdrawer: 'D4pdUpnjfr55EBrkcgKg2SWRVaLSwNaAMtKrZknoNP9D',
      authoritiesMatch: true,
      lockup: {
        custodian: '11111111111111111111111111111111',
        epoch: 0,
        unixTimestamp: 0,
        active: false,
      },
      validator: healthyValidator,
      validatorMissing: false,
      solUsd: 58.95,
    }),
  },
  {
    id: 'trap',
    title: '100% Commission / Delinquent Trap',
    blurb: 'The validator keeps every reward and is not voting, so this stake earns 0.',
    report: finish({
      kind: 'stake',
      source: 'example',
      exampleLabel: 'Example / Replay Data',
      address: 'DpVzK5A8dpMXUzmYRURkaSL1DzrW9YDs3up9wB8bF8hp',
      currentEpoch: EXAMPLE_EPOCH,
      stakeState: 'Active',
      accountLamports: 3_002_282_880n,
      rentExemptReserveLamports: 2_282_880n,
      stakedLamports: 3_000_000_000n,
      votePubkey: trapValidator?.votePubkey ?? null,
      staker: '89c6eKYByYt3hr6bkPvH3k99SQHXEZn46P4yGtAMVU2P',
      withdrawer: '89c6eKYByYt3hr6bkPvH3k99SQHXEZn46P4yGtAMVU2P',
      authoritiesMatch: true,
      lockup: {
        custodian: '11111111111111111111111111111111',
        epoch: 0,
        unixTimestamp: 0,
        active: false,
      },
      validator: trapValidator,
      validatorMissing: false,
      solUsd: 58.95,
    }),
  },
  {
    id: 'lockup',
    title: 'Mismatched Withdrawer + Active Lockup',
    blurb: 'Someone else can withdraw, and a lockup custodian is still in force.',
    report: finish({
      kind: 'stake',
      source: 'example',
      exampleLabel: 'Example / Replay Data',
      address: 'BJAYoSUA4LEBLaRMytvDmgwUG6g2cVvtR4BXHckL4tCF',
      currentEpoch: EXAMPLE_EPOCH,
      stakeState: 'Active',
      accountLamports: 8_002_282_880n,
      rentExemptReserveLamports: 2_282_880n,
      stakedLamports: 8_000_000_000n,
      votePubkey: lockupValidator?.votePubkey ?? null,
      staker: 'E1zUD9n1b6URbKJMGbGgnxrzSKJcQWkTr7oct56QM14v',
      withdrawer: '2L52WCAH3vqHZzeUq8x3FXMyb19YgfNUfekEzfyNWaE4',
      authoritiesMatch: false,
      lockup: {
        custodian: '48hACSnf6HmkTFqUR6LoNc5AVMqjzneAg4eR9FQ4XoUe',
        epoch: EXAMPLE_EPOCH + 40,
        unixTimestamp: NOW + 60 * 60 * 24 * 90,
        active: true,
      },
      validator: lockupValidator,
      validatorMissing: false,
      solUsd: 58.95,
    }),
  },
]

export const LIVE_TRY_STAKE = '1vqy1P5Dc867hPrH4vHkwgpxFy6qabwfTb38E3hWT7'
export const LIVE_TRY_WALLET = 'FFxLbZifXEnjiqUjJmtNuk8L4mzH4dnucusCQJ1A6bf1'

export const EXAMPLE_VALIDATORS = [
  {
    label: 'Helius vote account',
    votePubkey: 'he1iusunGwqrNtafDtLdhsUQDFvo13z9sUa36PauBtk',
  },
  {
    label: 'Large public vote account',
    votePubkey: 'CcaHc2L43ZWjwCHART3oZoJvHLAe9hzT2DJNUpBzoTN1',
  },
  {
    label: 'Another large public vote account',
    votePubkey: '3N7s9zXMZ4QqvHQR15t5GNHyqc89KduzMP7423eWiD5g',
  },
]

