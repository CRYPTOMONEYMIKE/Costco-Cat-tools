import { describe, expect, it } from 'vitest'
import { EXAMPLE_CASES } from '../lib/examples.ts'
import { scoreValidatorHealth } from '../lib/validator.ts'
import { buildStakeVerdict, rpcUnavailableVerdict } from '../lib/verdict.ts'

describe('validator health scoring', () => {
  it('scores a healthy low-commission voting validator', () => {
    expect(scoreValidatorHealth({ commission: 5, delinquent: false })).toEqual({
      level: 'healthy',
      flags: [],
    })
  })

  it('flags commission above 10% as caution', () => {
    const scored = scoreValidatorHealth({ commission: 15, delinquent: false })
    expect(scored.level).toBe('caution')
    expect(scored.flags.join(' ')).toMatch(/higher than 10%/)
  })

  it('does not flag exactly 10% as caution', () => {
    expect(scoreValidatorHealth({ commission: 10, delinquent: false }).level).toBe('healthy')
  })

  it('flags 100% commission as a critical zero-reward trap', () => {
    const scored = scoreValidatorHealth({ commission: 100, delinquent: false })
    expect(scored.level).toBe('critical')
    expect(scored.flags.join(' ')).toMatch(/100% Commission Trap/)
  })

  it('flags delinquent validators as critical with 0 rewards', () => {
    const scored = scoreValidatorHealth({ commission: 5, delinquent: true })
    expect(scored.level).toBe('critical')
    expect(scored.flags.join(' ')).toMatch(/0% staking rewards/)
  })
})

describe('example replay verdicts', () => {
  it('marks the healthy example as Healthy', () => {
    expect(EXAMPLE_CASES[0]?.report.verdict.title).toBe('Healthy')
  })

  it('marks the 100% commission delinquent example as Action Needed', () => {
    expect(EXAMPLE_CASES[1]?.report.verdict.title).toBe('Action Needed')
  })

  it('marks the mismatched withdrawer and lockup example as Action Needed', () => {
    const report = EXAMPLE_CASES[2]?.report
    expect(report?.authoritiesMatch).toBe(false)
    expect(report?.lockup?.active).toBe(true)
    expect(report?.verdict.title).toBe('Action Needed')
  })
})

describe('RPC failure verdict', () => {
  it('never says Healthy when RPC data failed', () => {
    const verdict = rpcUnavailableVerdict()
    expect(verdict.title).toBe("Couldn't Check (RPC Unavailable)")
    expect(verdict.title).not.toBe('Healthy')
    expect(verdict.level).toBe('unavailable')
  })

  it('does not mark a live stake Healthy if the validator could not be confirmed', () => {
    const healthy = EXAMPLE_CASES[0]?.report
    if (!healthy) throw new Error('missing example')
    const verdict = buildStakeVerdict({
      ...healthy,
      source: 'live',
      validator: null,
      validatorMissing: true,
    })
    expect(verdict.title).not.toBe('Healthy')
    expect(verdict.title).toBe('Caution')
  })
})

