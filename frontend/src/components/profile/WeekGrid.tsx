import type { CourseMeeting, PreferredTime } from '../../api/types'
import { TIME_OPTIONS } from '../../profile/options'
import { DAYS, gridHours, preferredWindow, toMinutes } from '../../profile/time'

const HOUR_PX = 44

/**
 * A ruled weekly timetable: days across, hours down, each class a block. The
 * preferred study window is hatched behind the classes, so it shows where the
 * scheduler will try to put sessions. Visual only (aria-hidden): the class list
 * below is the accessible version of the same information.
 */
export function WeekGrid({ meetings, preferredTime }: { meetings: CourseMeeting[]; preferredTime: PreferredTime }) {
  const window = preferredWindow(preferredTime)
  const [firstHour, lastHour] = gridHours(meetings, window)
  const top = (minutes: number) => ((minutes - firstHour * 60) / 60) * HOUR_PX
  const height = (lastHour - firstHour) * HOUR_PX
  const hours = Array.from({ length: lastHour - firstHour }, (_, i) => firstHour + i)
  const label = TIME_OPTIONS.find((o) => o.value === preferredTime)!

  return (
    <figure className="week" aria-hidden="true">
      <div className="week-scroll">
        <div className="week-grid">
          <div className="week-corner" />
          {DAYS.map((d) => (
            <div key={d} className="week-day-head">
              {d}
            </div>
          ))}

          <div className="week-hours" style={{ height }}>
            {hours.map((h) => (
              <span key={h} className="week-hour" style={{ top: top(h * 60) }}>
                {String(h).padStart(2, '0')}:00
              </span>
            ))}
          </div>

          {DAYS.map((day) => (
            <div key={day} className="week-col" style={{ height, backgroundSize: `100% ${HOUR_PX}px` }}>
              <div
                className="week-window"
                style={{ top: top(window[0]), height: top(window[1]) - top(window[0]) }}
              />
              {meetings
                .filter((m) => m.meeting_day === day)
                .map((m) => {
                  const start = toMinutes(m.start_time)
                  const end = toMinutes(m.end_time)
                  return (
                    <div
                      key={m.meeting_id}
                      className="week-block"
                      style={{ top: top(start), height: top(end) - top(start) }}
                      title={`${m.course_code}${m.course_name ? ` ${m.course_name}` : ''}, ${m.start_time}–${m.end_time}`}
                    >
                      <span className="week-block-code">{m.course_code}</span>
                      <span className="week-block-time">
                        {m.start_time}–{m.end_time}
                      </span>
                    </div>
                  )
                })}
            </div>
          ))}
        </div>
      </div>
      <figcaption className="week-legend">
        <span className="legend-item">
          <span className="legend-swatch legend-class" /> Class
        </span>
        <span className="legend-item">
          <span className="legend-swatch legend-window" /> Preferred study time ({label.label}, {label.window})
        </span>
      </figcaption>
    </figure>
  )
}
