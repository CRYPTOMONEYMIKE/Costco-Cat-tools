import { describe, expect, it } from 'vitest'
import {
  authoritiesMatch,
  classifyAccountKind,
  classifyStakeState,
  isLockupActive,
  parseStakeAccount,
  type AccountInfoValue,
} from '../lib/stake.ts'

function delegatedAccount(overrides: {
  activationEpoch: string
  deactivationEpoch: string
  staker?: string
  withdrawer?: string
  lockupEpoch?: number
  lockupUnix?: number
}): AccountInfoValue {
  return {
    lamports: 5_002_282_880,
    owner: 'Stake11111111111111111111111111111111111111',
    data: {
      program: 'stake',
      parsed: {
        type: 'delegated',
        info: {
          meta: {
            authorized: {
              staker: overrides.staker ?? 'D4pdUpnjfr55EBrkcgKg2SWRVaLSwNaAMtKrZknoNP9D',
              withdrawer: overrides.withdrawer ?? 'D4pdUpnjfr55EBrkcgKg2SWRVaLSwNaAMtKrZknoNP9D',
            },
            lockup: {
              custodian: '11111111111111111111111111111111',
              epoch: overrides.lockupEpoch ?? 0,
              unixTimestamp: overrides.lockupUnix ?? 0,
            },
            rentExemptReserve: '2282880',
          },
          stake: {
            creditsObserved: 1,
            delegation: {
              activationEpoch: overrides.activationEpoch,
              deactivationEpoch: overrides.deactivationEpoch,
              stake: '5000000000',
              voter: 'Ah3EqrA2aD8ZdiNVyvFmWMvHFSHg2UZhKDi2a6FwEJB7',
            },
          },
        },
      },
    },
  }
}

describe('stake account state classification', () => {
  it('classifies an active delegated stake', () => {
    const parsed = parseStakeAccount(
      delegatedAccount({
        activationEpoch: '900',
        deactivationEpoch: '18446744073709551615',
      }),
    )
    expect(classifyStakeState(parsed, 1100)).toBe('Active')
  })

  it('classifies an activating stake', () => {
    const parsed = parseStakeAccount(
      delegatedAccount({
        activationEpoch: '1100',
        deactivationEpoch: '18446744073709551615',
      }),
    )
    expect(classifyStakeState(parsed, 1100)).toBe('Activating')
  })

  it('classifies a deactivating stake', () => {
    const parsed = parseStakeAccount(
      delegatedAccount({
        activationEpoch: '900',
        deactivationEpoch: '1100',
      }),
    )
    expect(classifyStakeState(parsed, 1100)).toBe('Deactivating')
  })

  it('classifies an inactive stake after cooldown', () => {
    const parsed = parseStakeAccount(
      delegatedAccount({
        activationEpoch: '900',
        deactivationEpoch: '1090',
      }),
    )
    expect(classifyStakeState(parsed, 1100)).toBe('Inactive')
  })

  it('classifies an uninitialized stake account', () => {
    const parsed = parseStakeAccount({
      lamports: 2_282_880,
      owner: 'Stake11111111111111111111111111111111111111',
      data: { program: 'stake', parsed: { type: 'uninitialized', info: {} } },
    })
    expect(classifyStakeState(parsed, 1100)).toBe('Uninitialized')
  })

  it('detects a regular wallet address owned by the system program', () => {
    expect(
      classifyAccountKind({
        lamports: 1_000_000,
        owner: '11111111111111111111111111111111',
        data: ['', 'base64'],
      }),
    ).toBe('wallet')
  })
})

describe('authority mismatch and active lockup detection', () => {
  it('flags when staker and withdrawer differ', () => {
    expect(
      authoritiesMatch(
        'E1zUD9n1b6URbKJMGbGgnxrzSKJcQWkTr7oct56QM14v',
        '2L52WCAH3vqHZzeUq8x3FXMyb19YgfNUfekEzfyNWaE4',
      ),
    ).toBe(false)
    expect(
      authoritiesMatch(
        'D4pdUpnjfr55EBrkcgKg2SWRVaLSwNaAMtKrZknoNP9D',
        'D4pdUpnjfr55EBrkcgKg2SWRVaLSwNaAMtKrZknoNP9D',
      ),
    ).toBe(true)
  })

  it('detects an active lockup by future epoch or unix timestamp', () => {
    expect(isLockupActive({ epoch: 1200, unixTimestamp: 0 }, 1100, 1_700_000_000)).toBe(true)
    expect(isLockupActive({ epoch: 0, unixTimestamp: 1_800_000_000 }, 1100, 1_700_000_000)).toBe(true)
    expect(isLockupActive({ epoch: 0, unixTimestamp: 0 }, 1100, 1_700_000_000)).toBe(false)
    expect(isLockupActive({ epoch: 1000, unixTimestamp: 1_600_000_000 }, 1100, 1_700_000_000)).toBe(false)
  })
})

