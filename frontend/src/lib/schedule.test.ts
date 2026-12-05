import { describe, expect, it } from 'vitest'
import { isOpenFocus, parseScheduleReply, splitFocus } from './schedule'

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

describe('parseScheduleReply without a Focus column', () => {
  const NO_FOCUS = `## Weekly Schedule

| Day | Start | End   | Minutes |
| --- | ----- | ----- | ------- |
| Mon | 10:30 | 11:30 | 60      |
| Tue | 08:30 | 09:45 | 75      |
| Wed | 10:30 | 11:15 | 45      |

Total: 3 h 0 min across 3 sessions.

## Rationale
- Varied lengths.

What do you want to work on this week?`

  it('reads every row: one row never swallows the next', () => {
    const parsed = parseScheduleReply(NO_FOCUS)!
    expect(parsed.sessions).toEqual([
      { day: 'Mon', start: '10:30', end: '11:30', minutes: 60, focus: '' },
      { day: 'Tue', start: '08:30', end: '09:45', minutes: 75, focus: '' },
      { day: 'Wed', start: '10:30', end: '11:15', minutes: 45, focus: '' },
    ])
    expect(parsed.total).toBe('3 h 0 min across 3 sessions')
    expect(parsed.text).toBe('## Rationale\n- Varied lengths.\n\nWhat do you want to work on this week?')
  })

  it('also reads rows with no closing pipe', () => {
    const parsed = parseScheduleReply('## Weekly Schedule\n| Sat | 9:00 | 10:30 | 90\n| Sun | 9:00 | 10:00 | 60')!
    expect(parsed.sessions.map((s) => [s.day, s.minutes, s.focus])).toEqual([['Sat', 90, ''], ['Sun', 60, '']])
  })

  it('keeps "Open" sessions next to ones with a known focus', () => {
    const parsed = parseScheduleReply(
      '## Weekly Schedule\n| Mon | 10:30 | 12:00 | 90 | CHEM 220: midterm prep |\n| Wed | 10:30 | 11:15 | 45 | Open |',
    )!
    expect(parsed.sessions.map((s) => s.focus)).toEqual(['CHEM 220: midterm prep', 'Open'])
  })
})

describe('isOpenFocus', () => {
  it('is true when the reply gives no focus', () => {
    for (const f of ['', ' ', 'Open', 'open', '-', '—']) expect(isOpenFocus(f)).toBe(true)
    for (const f of ['CHEM 220: midterm prep', 'Opening chapter review']) expect(isOpenFocus(f)).toBe(false)
  })
})

describe('splitFocus', () => {
  it('splits a course code from the activity', () => {
    expect(splitFocus('CIS 4626: retrieval practice')).toEqual(['CIS 4626', 'retrieval practice'])
    expect(splitFocus('Mixed review of the week')).toEqual(['Mixed review of the week', ''])
  })
})
