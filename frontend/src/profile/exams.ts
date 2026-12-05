// Exam dates are calendar days ("YYYY-MM-DD", no time or time zone), so they are read and
// compared as local dates: "2026-12-10" is Dec 10 wherever the student is.
import type { Exam } from '../api/types'

/** "2026-12-10" -> local midnight on Dec 10 (new Date("2026-12-10") would be UTC midnight). */
export function parseDay(iso: string): Date {
  const [y, m, d] = iso.split('-').map(Number)
  return new Date(y, m - 1, d)
}

/** Today as "YYYY-MM-DD" in the student's time zone: the min for the date input. */
export function todayISO(now: Date = new Date()): string {
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`
}

/** Whole days from today to the exam: 0 today, 1 tomorrow, negative once it has passed. */
export function daysUntil(iso: string, now: Date = new Date()): number {
  const today = new Date(now.getFullYear(), now.getMonth(), now.getDate())
  return Math.round((parseDay(iso).getTime() - today.getTime()) / 86_400_000) // round: DST days are 23 or 25 h
}

/** "today", "tomorrow", "in 5 days", "passed": the same wording the model gets. */
export function whenLabel(iso: string, now: Date = new Date()): string {
  const n = daysUntil(iso, now)
  if (n < 0) return 'passed'
  if (n === 0) return 'today'
  if (n === 1) return 'tomorrow'
  return `in ${n} days`
}

/** "Thu, Dec 10" this year, "Thu, Jan 7, 2027" otherwise. */
export function formatDay(iso: string, now: Date = new Date()): string {
  const d = parseDay(iso)
  return d.toLocaleDateString(undefined, {
    weekday: 'short',
    month: 'short',
    day: 'numeric',
    ...(d.getFullYear() === now.getFullYear() ? {} : { year: 'numeric' }),
  })
}

/** Soonest first, as the API returns them; used after adding one. */
export function sortExams(exams: Exam[]): Exam[] {
  return [...exams].sort((a, b) => a.exam_date.localeCompare(b.exam_date) || a.exam_id - b.exam_id)
}
