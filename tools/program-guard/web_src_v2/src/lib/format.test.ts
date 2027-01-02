import { describe, expect, it } from 'vitest'
import { formatUtc } from './format.ts'

describe('timestamp formatting', () => {
  it('prints one UTC suffix and no trailing Z', () => {
    const formatted = formatUtc(1710000000)
    expect(formatted).toMatch(/^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2} UTC$/)
    expect(formatted).not.toMatch(/Z UTC/)
    expect(formatted.endsWith('Z')).toBe(false)
  })
})

