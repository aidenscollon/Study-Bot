import type { ReactNode } from 'react'
import type { Day } from '../../api/types'
import { DAYS, gridHoursFor, toMinutes } from '../../profile/time'

const HOUR_PX = 44

export interface CalendarItem {
  key: string
  day: Day
  start: string // "HH:MM"
  end: string
  title: string
  /** Shown on hover. */
  detail?: string
  kind: 'class' | 'session'
}

interface Props {
  items: CalendarItem[]
  /** The preferred study window in minutes, hatched behind everything. */
  window?: [number, number]
  /** Which kind of block is the point of this calendar; the other is drawn muted. */
  emphasis: 'class' | 'session'
  legend: ReactNode
}

/**
 * A ruled weekly timetable: days across, hours down, blocks for classes and/or study
 * sessions, with the preferred study window hatched behind them. Used by the Profile
 * page (classes) and by schedule replies (sessions, with classes for context).
 * Visual only (aria-hidden): each use also shows the same information as a list.
 */
export function WeekCalendar({ items, window, emphasis, legend }: Props) {
  const [firstHour, lastHour] = gridHoursFor(items, window)
  const top = (minutes: number) => ((Math.min(Math.max(minutes, firstHour * 60), lastHour * 60) - firstHour * 60) / 60) * HOUR_PX
  const height = (lastHour - firstHour) * HOUR_PX
  const hours = Array.from({ length: lastHour - firstHour }, (_, i) => firstHour + i)

  return (
    <figure className={`week week-emphasis-${emphasis}`} aria-hidden="true">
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
              {window && (
                <div className="week-window" style={{ top: top(window[0]), height: top(window[1]) - top(window[0]) }} />
              )}
              {items
                .filter((item) => item.day === day)
                .map((item) => {
                  const start = toMinutes(item.start)
                  const end = toMinutes(item.end)
                  return (
                    <div
                      key={item.key}
                      className={`week-block week-block-${item.kind}`}
                      style={{ top: top(start), height: Math.max(top(end) - top(start), 14) }}
                      title={`${item.title}${item.detail ? `: ${item.detail}` : ''}, ${item.start}–${item.end}`}
                    >
                      <span className="week-block-code">{item.title}</span>
                      <span className="week-block-time">
                        {item.start}–{item.end}
                      </span>
                    </div>
                  )
                })}
            </div>
          ))}
        </div>
      </div>
      <figcaption className="week-legend">{legend}</figcaption>
    </figure>
  )
}
