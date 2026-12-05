import type { CourseMeeting, PreferredTime } from '../../api/types'
import { TIME_OPTIONS } from '../../profile/options'
import { DAY_NAMES, preferredWindow } from '../../profile/time'
import type { StudySession } from '../../lib/schedule'
import { isOpenFocus, splitFocus } from '../../lib/schedule'
import { LegendItem } from '../calendar/Legend'
import { WeekCalendar, type CalendarItem } from '../calendar/WeekCalendar'

/** What the calendar draws around the plan: the student's classes and preferred window. */
export interface ScheduleContext {
  meetings: CourseMeeting[]
  preferredTime: PreferredTime | null
}

interface Props {
  sessions: StudySession[]
  total: string | null
  version: number | null
  context: ScheduleContext
}

/**
 * A schedule reply as a calendar: study sessions as solid blocks, the student's classes
 * faintly behind them, the preferred study window hatched; then the sessions as a
 * list (the accessible, readable version with the full focus of each session). Sessions
 * the reply gives no focus for are labelled "Study"; the list drops its Focus column
 * when no session has one.
 */
export function ScheduleView({ sessions, total, version, context }: Props) {
  const items: CalendarItem[] = [
    ...context.meetings.map((m) => ({
      key: `m${m.meeting_id}`,
      day: m.meeting_day,
      start: m.start_time,
      end: m.end_time,
      title: m.course_code,
      detail: m.course_name ?? 'class',
      kind: 'class' as const,
    })),
    ...sessions.map((s, i) => {
      const [title, detail] = isOpenFocus(s.focus) ? ['Study', ''] : splitFocus(s.focus)
      return { key: `s${i}`, day: s.day, start: s.start, end: s.end, title, detail, kind: 'session' as const }
    }),
  ]
  const showFocus = sessions.some((s) => !isOpenFocus(s.focus))
  const window = context.preferredTime ? preferredWindow(context.preferredTime) : undefined
  const time = TIME_OPTIONS.find((o) => o.value === context.preferredTime)

  return (
    <section className="schedule" aria-label={`Weekly schedule${version ? `, version ${version}` : ''}`}>
      <header className="schedule-head">
        <span className="schedule-title">Weekly schedule{version ? ` · v${version}` : ''}</span>
        {total && <span className="schedule-total num">{total}</span>}
      </header>

      <WeekCalendar
        emphasis="session"
        window={window}
        items={items}
        legend={
          <>
            <LegendItem swatch="session">Study session</LegendItem>
            {context.meetings.length > 0 && <LegendItem swatch="class">Your classes</LegendItem>}
            {time && (
              <LegendItem swatch="window">
                Preferred time ({time.label}, {time.window})
              </LegendItem>
            )}
          </>
        }
      />

      <table className="table session-list">
        <caption className="visually-hidden">Study sessions</caption>
        <thead>
          <tr>
            <th scope="col">Day</th>
            <th scope="col">Time</th>
            <th scope="col">Min</th>
            {showFocus && <th scope="col">Focus</th>}
          </tr>
        </thead>
        <tbody>
          {sessions.map((s, i) => (
            <tr key={i}>
              <td>
                <abbr title={DAY_NAMES[s.day]}>{s.day}</abbr>
              </td>
              <td className="num">
                {s.start}–{s.end}
              </td>
              <td className="num">{s.minutes}</td>
              {showFocus && <td className={isOpenFocus(s.focus) ? 'muted' : undefined}>{s.focus || 'Open'}</td>}
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  )
}
