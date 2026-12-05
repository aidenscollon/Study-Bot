import type { CourseMeeting, CourseMeetingCreate, CourseMeetingUpdate, Day } from '../api/types'

/** What the class form produces: one class, on one or more days. */
export interface MeetingValues {
  course_code: string
  course_name: string | null
  days: Day[]
  start_time: string
  end_time: string
}

/** One meeting per chosen day, for POST /profiles/{id}/meetings. */
export function meetingsFromValues(v: MeetingValues): CourseMeetingCreate[] {
  return v.days.map((day) => ({
    course_code: v.course_code,
    course_name: v.course_name,
    meeting_day: day,
    start_time: v.start_time,
    end_time: v.end_time,
  }))
}

/** Only what changed on one meeting, for PATCH /meetings/{id}. */
export function meetingChanges(saved: CourseMeeting, v: MeetingValues): CourseMeetingUpdate {
  const next: CourseMeetingUpdate = {
    course_code: v.course_code,
    course_name: v.course_name,
    meeting_day: v.days[0],
    start_time: v.start_time,
    end_time: v.end_time,
  }
  const changes: CourseMeetingUpdate = {}
  for (const key of Object.keys(next) as (keyof CourseMeetingUpdate)[]) {
    if (next[key] !== saved[key]) (changes as Record<string, unknown>)[key] = next[key]
  }
  return changes
}
