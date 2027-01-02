import { describe, expect, it } from 'vitest'
import { formatTimestamp } from './format'

describe('timestamp formatting', () => {
  it('labels scan times in UTC', () => {
    expect(formatTimestamp('2026-12-23T03:06:00.000Z')).toBe('Dec 23, 2026, 03:06 AM UTC')
  })
})
