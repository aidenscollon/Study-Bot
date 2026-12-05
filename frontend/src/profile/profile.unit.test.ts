import { describe, expect, it } from 'vitest'
import type { CourseMeeting } from '../api/types'
import { meetingChanges, meetingsFromValues } from './meetings'
import { daysUntil, formatDay, sortExams, todayISO, whenLabel } from './exams'
import { sessionLengthLabel } from './options'
import { changedFields, draftFromProfile, profileFromDraft, validateProfileDraft } from './profileForm'
import { gridHours, preferredWindow, sortMeetings, toMinutes } from './time'

const meeting = (over: Partial<CourseMeeting> = {}): CourseMeeting => ({
  meeting_id: 1, profile_id: 1, course_code: 'CIS 4626', course_name: 'Deep Learning',
  meeting_day: 'Tue', start_time: '12:30', end_time: '13:45', ...over,
})

describe('time helpers', () => {
  it('converts HH:MM to minutes, including 24:00', () => {
    expect(toMinutes('13:45')).toBe(825)
    expect(toMinutes('24:00')).toBe(1440)
  })

  it('maps the preferred time to its window', () => {
    expect(preferredWindow(1)).toEqual([360, 720])
    expect(preferredWindow(4)).toEqual([1260, 1440])
  })

  it('sorts Monday first, then by start time', () => {
    const sorted = sortMeetings([
      meeting({ meeting_id: 1, meeting_day: 'Thu' }),
      meeting({ meeting_id: 2, meeting_day: 'Mon', start_time: '15:00', end_time: '16:00' }),
      meeting({ meeting_id: 3, meeting_day: 'Mon', start_time: '09:00', end_time: '10:00' }),
    ])
    expect(sorted.map((m) => m.meeting_id)).toEqual([3, 2, 1])
  })

  it('shows at least 08:00-18:00 and stretches to fit classes and the study window', () => {
    expect(gridHours([], [720, 1020])).toEqual([8, 18])
    expect(gridHours([meeting({ start_time: '07:30', end_time: '08:20' })], preferredWindow(4))).toEqual([7, 24])
  })
})

describe('profile form helpers', () => {
  const profile = { profile_id: 1, username: 'aiden', major: 'Data Science', year: 4 as const,
    study_hours_week: 15, max_session_minutes: 90, session_length: 'medium' as const, preferred_time: 3 as const }

  it('round-trips a profile and finds no changes', () => {
    expect(changedFields(profile, profileFromDraft(draftFromProfile(profile)))).toEqual({})
  })

  it('reports only the changed fields', () => {
    const draft = { ...draftFromProfile(profile), study_hours_week: '12', major: ' Statistics ' }
    expect(changedFields(profile, profileFromDraft(draft))).toEqual({ study_hours_week: 12, major: 'Statistics' })
  })

  it('rejects out-of-range and non-integer numbers', () => {
    const errors = validateProfileDraft({ ...draftFromProfile(profile), study_hours_week: '7.5', max_session_minutes: '601' })
    expect(Object.keys(errors).sort()).toEqual(['max_session_minutes', 'study_hours_week'])
  })

  it('accepts only short, medium or long and sends it as chosen', () => {
    expect(validateProfileDraft({ ...draftFromProfile(profile), session_length: 'huge' }).session_length).toBeDefined()
    const draft = { ...draftFromProfile(profile), session_length: 'long', max_session_minutes: '120' }
    expect(changedFields(profile, profileFromDraft(draft))).toEqual({ session_length: 'long', max_session_minutes: 120 })
  })

  it('describes the session length range, cut at the maximum like the backend does', () => {
    expect(sessionLengthLabel('medium', 90)).toBe('Medium, mostly 45–90 minutes')
    expect(sessionLengthLabel('medium', 60)).toBe('Medium, mostly 45–60 minutes')
    expect(sessionLengthLabel('long', 60)).toBe('Long, mostly 60 minutes')
    expect(sessionLengthLabel('short')).toBe('Short, mostly 25–45 minutes')
  })
})

describe('exam date helpers', () => {
  const now = new Date(2026, 11, 7, 23, 30) // Mon Dec 7 2026, late evening local time

  it('counts calendar days in local time, not hours', () => {
    expect(todayISO(now)).toBe('2026-12-07')
    expect(daysUntil('2026-12-07', now)).toBe(0)
    expect(daysUntil('2026-12-08', now)).toBe(1)
    expect(daysUntil('2026-12-05', now)).toBe(-2)
    expect(daysUntil('2027-03-15', now)).toBe(98) // across a daylight-saving change
  })

  it('words the distance the way the model is told it', () => {
    expect(['2026-12-07', '2026-12-08', '2026-12-11', '2026-12-01'].map((d) => whenLabel(d, now)))
      .toEqual(['today', 'tomorrow', 'in 4 days', 'passed'])
  })

  it('shows the weekday, and the year only when it is not this year', () => {
    expect(formatDay('2026-12-11', now)).toContain('11')
    expect(formatDay('2026-12-11', now)).not.toContain('2026')
    expect(formatDay('2027-01-07', now)).toContain('2027')
  })

  it('sorts soonest first', () => {
    const exam = (exam_id: number, exam_date: string) => ({ exam_id, profile_id: 1, course_code: 'X', title: null, exam_date })
    expect(sortExams([exam(1, '2026-12-20'), exam(2, '2026-12-10'), exam(3, '2026-12-10')]).map((e) => e.exam_id))
      .toEqual([2, 3, 1])
  })
})

describe('meeting helpers', () => {
  it('creates one meeting per chosen day', () => {
    const created = meetingsFromValues({ course_code: 'MATH 3080', course_name: null, days: ['Mon', 'Wed'],
      start_time: '17:30', end_time: '18:50' })
    expect(created.map((m) => m.meeting_day)).toEqual(['Mon', 'Wed'])
  })

  it('sends only what changed when editing, and null clears the course name', () => {
    expect(meetingChanges(meeting(), { course_code: 'CIS 4626', course_name: null, days: ['Tue'],
      start_time: '12:00', end_time: '13:45' })).toEqual({ course_name: null, start_time: '12:00' })
  })
})
