import { describe, expect, it } from 'vitest'
import { parseScheduleReply, splitFocus } from './schedule'

const REPLY = `## Assessment
Mornings are open.

## Weekly Schedule

| Day | Start | End | Minutes | Focus |
| --- | ----- | --- | ------- | ----- |
| Mon | 7:30 | 09:30 | 120 | BIO 3224: metabolic pathway mapping |
| **Tuesday** | 07:00 | 11:00 | **240** | CHEM 4331: calibration curves |

Total: 6 h 0 min across 2 sessions.

## Rationale
- Fits your mornings.`

describe('parseScheduleReply', () => {
  it('reads the sessions, the total, and the rest of the text', () => {
    const parsed = parseScheduleReply(REPLY)!
    expect(parsed.sessions).toEqual([
      { day: 'Mon', start: '07:30', end: '09:30', minutes: 120, focus: 'BIO 3224: metabolic pathway mapping' },
      { day: 'Tue', start: '07:00', end: '11:00', minutes: 240, focus: 'CHEM 4331: calibration curves' },
    ])
    expect(parsed.total).toBe('6 h 0 min across 2 sessions')
    expect(parsed.text).toBe('## Assessment\nMornings are open.\n\n## Rationale\n- Fits your mornings.')
  })

  it('returns null without a Weekly Schedule section or without readable rows', () => {
    expect(parseScheduleReply('## Assessment\nNo plan here.')).toBeNull()
    expect(parseScheduleReply('## Weekly Schedule\nMonday evening.')).toBeNull()
  })

  it('handles the section being last, and no Total line', () => {
    const parsed = parseScheduleReply('## Weekly Schedule\n| Sat | 10:00 | 11:00 | 60 | Review |')!
    expect(parsed.sessions).toHaveLength(1)
    expect(parsed.total).toBeNull()
    expect(parsed.text).toBe('')
  })
})

describe('splitFocus', () => {
  it('splits a course code from the activity', () => {
    expect(splitFocus('CIS 4626: retrieval practice')).toEqual(['CIS 4626', 'retrieval practice'])
    expect(splitFocus('Mixed review of the week')).toEqual(['Mixed review of the week', ''])
  })
})
