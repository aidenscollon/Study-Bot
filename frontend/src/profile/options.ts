// Labels for the coded profile fields. Keep in sync with backend/prompt_builder.py
// (YEAR_LABELS, TIME_OF_DAY and SESSION_LENGTHS), which describes the same values to the model.
import type { PreferredTime, SessionLength, Year } from '../api/types'

export const YEAR_OPTIONS: { value: Year; label: string }[] = [
  { value: 1, label: 'Freshman' },
  { value: 2, label: 'Sophomore' },
  { value: 3, label: 'Junior' },
  { value: 4, label: 'Senior' },
  { value: 5, label: 'Graduate student' },
]

export const TIME_OPTIONS: { value: PreferredTime; label: string; window: string }[] = [
  { value: 1, label: 'Morning', window: '06:00–12:00' },
  { value: 2, label: 'Afternoon', window: '12:00–17:00' },
  { value: 3, label: 'Evening', window: '17:00–21:00' },
  { value: 4, label: 'Night', window: '21:00–24:00' },
]

/** Most sessions fall in this range; the model varies lengths within it, never above the maximum. */
export const SESSION_LENGTH_OPTIONS: { value: SessionLength; label: string; low: number; high: number }[] = [
  { value: 'short', label: 'Short', low: 25, high: 45 },
  { value: 'medium', label: 'Medium', low: 45, high: 90 },
  { value: 'long', label: 'Long', low: 90, high: 150 },
]

/** Limits enforced by backend/schemas.py, repeated here so the form can say them up front. */
export const LIMITS = {
  usernameMax: 50,
  majorMax: 100,
  passwordMin: 8,
  passwordMax: 72,
  hoursMin: 0,
  hoursMax: 168,
  sessionMin: 5,
  sessionMax: 600,
} as const

export function yearLabel(year: Year): string {
  return YEAR_OPTIONS.find((o) => o.value === year)?.label ?? String(year)
}

/** "Medium, mostly 45–90 minutes"; the range is cut at the maximum, as the backend does. */
export function sessionLengthLabel(length: SessionLength, maxMinutes?: number): string {
  const o = SESSION_LENGTH_OPTIONS.find((x) => x.value === length)
  if (!o) return length
  const high = maxMinutes ? Math.min(o.high, maxMinutes) : o.high
  const low = Math.min(o.low, high)
  return low === high ? `${o.label}, mostly ${high} minutes` : `${o.label}, mostly ${low}–${high} minutes`
}
