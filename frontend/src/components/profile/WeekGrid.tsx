import type { CourseMeeting, PreferredTime } from '../../api/types'
import { TIME_OPTIONS } from '../../profile/options'
import { preferredWindow } from '../../profile/time'
import { LegendItem } from '../calendar/Legend'
import { WeekCalendar } from '../calendar/WeekCalendar'

/**
 * The Profile page's timetable: the student's classes, with the preferred study window
 * hatched behind them, which shows where the scheduler will try to put sessions.
 */
export function WeekGrid({ meetings, preferredTime }: { meetings: CourseMeeting[]; preferredTime: PreferredTime }) {
  const label = TIME_OPTIONS.find((o) => o.value === preferredTime)!
  return (
    <WeekCalendar
      emphasis="class"
      window={preferredWindow(preferredTime)}
      items={meetings.map((m) => ({
        key: `m${m.meeting_id}`,
        day: m.meeting_day,
        start: m.start_time,
        end: m.end_time,
        title: m.course_code,
        detail: m.course_name ?? undefined,
        kind: 'class',
      }))}
      legend={
        <>
          <LegendItem swatch="class">Class</LegendItem>
          <LegendItem swatch="window">
            Preferred study time ({label.label}, {label.window})
          </LegendItem>
        </>
      }
    />
  )
}
