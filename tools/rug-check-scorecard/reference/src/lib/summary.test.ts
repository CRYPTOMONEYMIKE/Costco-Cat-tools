import { describe, expect, it } from 'vitest'
import { demoScorecard } from './demos'
import { buildShareSummary, DISCLAIMER } from './summary'

describe('share summary', () => {
  it('includes grade, checks, branding, and the NFA disclaimer', () => {
    const card = demoScorecard('high', Date.parse('2026-12-23T03:00:00.000Z'))
    const summary = buildShareSummary(card)
    expect(summary).toContain('Fake Pump ($FAKEPUMP)')
    expect(summary).toContain('Grade F')
    expect(summary).toContain('Mint & Freeze Authority')
    expect(summary).toContain(DISCLAIMER)
    expect(summary).toContain('UTC')
    expect(summary).toContain('costcocat.com')
    expect(summary).not.toMatch(/Paper research only/i)
    expect(summary).not.toMatch(/\$CCAT/)
  })
})
