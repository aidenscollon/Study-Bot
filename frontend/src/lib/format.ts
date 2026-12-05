// Dates for lists and headers. Timestamps from the API are UTC ("...Z"); these show
// them in the student's own time zone, with 24-hour times to match the rest of the app.

function sameDay(a: Date, b: Date): boolean {
  return a.getFullYear() === b.getFullYear() && a.getMonth() === b.getMonth() && a.getDate() === b.getDate()
}

/** "14:32" today, "Dec 4" this year, "Dec 4, 2025" otherwise. */
export function formatWhen(iso: string, now: Date = new Date()): string {
  const d = new Date(iso)
  if (sameDay(d, now)) {
    return d.toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit', hourCycle: 'h23' })
  }
  return d.toLocaleDateString(undefined, {
    month: 'short',
    day: 'numeric',
    ...(d.getFullYear() === now.getFullYear() ? {} : { year: 'numeric' }),
  })
}

/** "Dec 4, 2026, 14:32" */
export function formatFull(iso: string): string {
  return new Date(iso).toLocaleString(undefined, {
    month: 'short', day: 'numeric', year: 'numeric', hour: '2-digit', minute: '2-digit', hourCycle: 'h23',
  })
}

export const UNTITLED = 'New conversation'
