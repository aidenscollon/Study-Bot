// Small helpers for "HH:MM" times and the weekly timetable.
import type { CourseMeeting, Day, PreferredTime } from '../api/types'
import { TIME_OPTIONS } from './options'

export const DAYS: Day[] = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']

export const DAY_NAMES: Record<Day, string> = {
  Mon: 'Monday', Tue: 'Tuesday', Wed: 'Wednesday', Thu: 'Thursday',
  Fri: 'Friday', Sat: 'Saturday', Sun: 'Sunday',
}

/** "13:45" -> 825. "24:00" -> 1440 (used for the end of the night window). */
export function toMinutes(hhmm: string): number {
  const [h, m] = hhmm.split(':').map(Number)
  return h * 60 + m
}

/** Monday first, then by start time, then by course code. */
export function sortMeetings(meetings: CourseMeeting[]): CourseMeeting[] {
  return [...meetings].sort(
    (a, b) =>
      DAYS.indexOf(a.meeting_day) - DAYS.indexOf(b.meeting_day) ||
      toMinutes(a.start_time) - toMinutes(b.start_time) ||
      a.course_code.localeCompare(b.course_code),
  )
}

/** The preferred study window in minutes, e.g. Evening -> [1020, 1260]. */
export function preferredWindow(time: PreferredTime): [number, number] {
  const window = TIME_OPTIONS.find((o) => o.value === time)!.window // "17:00–21:00"
  const [start, end] = window.split('–')
  return [toMinutes(start), toMinutes(end)]
}

/**
 * Which hours the timetable shows: everything with a class or the preferred window,
 * rounded out to whole hours, and at least 08:00–18:00 so an empty week still reads
 * as a day.
 */
export function gridHours(meetings: CourseMeeting[], window: [number, number]): [number, number] {
  return gridHoursFor(meetings.map((m) => ({ start: m.start_time, end: m.end_time })), window)
}

/** Same, for anything with "HH:MM" start and end times (classes, study sessions). */
export function gridHoursFor(spans: { start: string; end: string }[], window?: [number, number]): [number, number] {
  const starts = [8 * 60, ...(window ? [window[0]] : []), ...spans.map((s) => toMinutes(s.start))]
  const ends = [18 * 60, ...(window ? [window[1]] : []), ...spans.map((s) => toMinutes(s.end))]
  return [Math.floor(Math.min(...starts) / 60), Math.min(24, Math.ceil(Math.max(...ends) / 60))]
}
