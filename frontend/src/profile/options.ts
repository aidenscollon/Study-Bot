// Labels for the numeric profile fields. Keep in sync with backend/prompt_builder.py
// (YEAR_LABELS and TIME_OF_DAY), which describes the same values to the model.
import type { PreferredTime, Year } from '../api/types'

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
