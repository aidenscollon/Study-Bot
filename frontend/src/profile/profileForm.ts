// The editable profile fields as a form: text values while typing, checks, and
// conversion to the API's numbers. Shared by sign-up and the profile editor.
import type { PreferredTime, Profile, ProfileFields, SessionLength, Year } from '../api/types'
import { LIMITS, SESSION_LENGTH_OPTIONS } from './options'

/** Form values are strings while being typed; converted on submit. */
export interface ProfileDraft {
  username: string
  major: string
  year: string
  study_hours_week: string
  max_session_minutes: string
  session_length: string
  preferred_time: string
}

export type ProfileErrors = Partial<Record<keyof ProfileDraft, string>>

export const EMPTY_PROFILE_DRAFT: ProfileDraft = {
  username: '',
  major: '',
  year: '',
  study_hours_week: '',
  max_session_minutes: '',
  session_length: 'medium', // the backend's default too
  preferred_time: '',
}

export function draftFromProfile(p: Profile): ProfileDraft {
  return {
    username: p.username,
    major: p.major,
    year: String(p.year),
    study_hours_week: String(p.study_hours_week),
    max_session_minutes: String(p.max_session_minutes),
    session_length: p.session_length,
    preferred_time: String(p.preferred_time),
  }
}

function wholeNumberIn(value: string, min: number, max: number): boolean {
  const n = Number(value)
  return value.trim() !== '' && Number.isInteger(n) && n >= min && n <= max
}

/** Checks the browser can do before sending; the backend re-checks everything. */
export function validateProfileDraft(d: ProfileDraft): ProfileErrors {
  const errors: ProfileErrors = {}
  if (!d.username.trim()) errors.username = 'Choose a username.'
  if (!d.major.trim()) errors.major = 'Enter your major.'
  if (!d.year) errors.year = 'Choose your year.'
  if (!wholeNumberIn(d.study_hours_week, LIMITS.hoursMin, LIMITS.hoursMax))
    errors.study_hours_week = `A whole number from ${LIMITS.hoursMin} to ${LIMITS.hoursMax}.`
  if (!wholeNumberIn(d.max_session_minutes, LIMITS.sessionMin, LIMITS.sessionMax))
    errors.max_session_minutes = `A whole number from ${LIMITS.sessionMin} to ${LIMITS.sessionMax}.`
  if (!SESSION_LENGTH_OPTIONS.some((o) => o.value === d.session_length))
    errors.session_length = 'Choose a session length.'
  if (!d.preferred_time) errors.preferred_time = 'Choose a time of day.'
  return errors
}

export function profileFromDraft(d: ProfileDraft): ProfileFields {
  return {
    username: d.username.trim(),
    major: d.major.trim(),
    year: Number(d.year) as Year,
    study_hours_week: Number(d.study_hours_week),
    max_session_minutes: Number(d.max_session_minutes),
    session_length: d.session_length as SessionLength,
    preferred_time: Number(d.preferred_time) as PreferredTime,
  }
}

/** Only the fields that differ from the saved profile (for PATCH). */
export function changedFields(saved: Profile, next: ProfileFields): Partial<ProfileFields> {
  const changes: Partial<ProfileFields> = {}
  for (const key of Object.keys(next) as (keyof ProfileFields)[]) {
    if (next[key] !== saved[key]) (changes as Record<string, unknown>)[key] = next[key]
  }
  return changes
}
