import { describe, expect, it } from 'vitest'
import { formatWhen } from './format'

describe('formatWhen', () => {
  const now = new Date(2026, 11, 4, 18, 0) // Dec 4 2026, local time

  it('shows the time (24-hour) for today', () => {
    expect(formatWhen(new Date(2026, 11, 4, 14, 5).toISOString(), now)).toMatch(/^14:05$/)
  })

  it('shows month and day earlier this year, and the year before that', () => {
    expect(formatWhen(new Date(2026, 10, 2, 9).toISOString(), now)).not.toMatch(/2026/)
    expect(formatWhen(new Date(2025, 10, 2, 9).toISOString(), now)).toMatch(/2025/)
  })
})
