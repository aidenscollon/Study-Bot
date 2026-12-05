import { useState, type FormEvent } from 'react'
import { ApiError } from '../../api/client'
import type { PreferredTime, ProfileCreate, Year } from '../../api/types'
import { useAuth } from '../../auth/useAuth'
import { LIMITS, TIME_OPTIONS, YEAR_OPTIONS } from '../../profile/options'
import { describedBy } from '../describedBy'
import { Field } from '../Field'

interface Draft {
  username: string
  password: string
  confirm: string
  major: string
  year: string
  study_hours_week: string
  session_minutes: string
  preferred_time: string
}

const EMPTY: Draft = {
  username: '',
  password: '',
  confirm: '',
  major: '',
  year: '',
  study_hours_week: '',
  session_minutes: '',
  preferred_time: '',
}

type Errors = Partial<Record<keyof Draft, string>>

/** Checks the browser can do before sending; the backend re-checks everything. */
function validate(d: Draft): Errors {
  const errors: Errors = {}
  if (!d.username.trim()) errors.username = 'Choose a username.'
  if (d.password.length < LIMITS.passwordMin) errors.password = `Use at least ${LIMITS.passwordMin} characters.`
  else if (new TextEncoder().encode(d.password).length > LIMITS.passwordMax)
    errors.password = `Use at most ${LIMITS.passwordMax} bytes (accented letters count as 2).`
  if (d.confirm !== d.password) errors.confirm = 'The passwords don’t match.'
  if (!d.major.trim()) errors.major = 'Enter your major.'
  if (!d.year) errors.year = 'Choose your year.'
  const hours = Number(d.study_hours_week)
  if (d.study_hours_week === '' || !Number.isInteger(hours) || hours < LIMITS.hoursMin || hours > LIMITS.hoursMax)
    errors.study_hours_week = `A whole number from ${LIMITS.hoursMin} to ${LIMITS.hoursMax}.`
  const minutes = Number(d.session_minutes)
  if (d.session_minutes === '' || !Number.isInteger(minutes) || minutes < LIMITS.sessionMin || minutes > LIMITS.sessionMax)
    errors.session_minutes = `A whole number from ${LIMITS.sessionMin} to ${LIMITS.sessionMax}.`
  if (!d.preferred_time) errors.preferred_time = 'Choose a time of day.'
  return errors
}

function toPayload(d: Draft): ProfileCreate {
  return {
    username: d.username.trim(),
    password: d.password,
    major: d.major.trim(),
    year: Number(d.year) as Year,
    study_hours_week: Number(d.study_hours_week),
    session_minutes: Number(d.session_minutes),
    preferred_time: Number(d.preferred_time) as PreferredTime,
  }
}

export function SignUpForm() {
  const { signUp } = useAuth()
  const [draft, setDraft] = useState<Draft>(EMPTY)
  const [errors, setErrors] = useState<Errors>({})
  const [formError, setFormError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  function set<K extends keyof Draft>(key: K, value: Draft[K]) {
    setDraft((d) => ({ ...d, [key]: value }))
    if (errors[key]) setErrors((e) => ({ ...e, [key]: undefined }))
  }

  async function submit(e: FormEvent) {
    e.preventDefault()
    setFormError(null)
    const found = validate(draft)
    setErrors(found)
    if (Object.keys(found).length) return

    setBusy(true)
    try {
      await signUp(toPayload(draft))
    } catch (err) {
      setBusy(false)
      if (!(err instanceof ApiError)) return setFormError('Something went wrong. Please try again.')
      if (err.status === 409) return setErrors({ username: 'That username is taken. Try another.' })
      if (Object.keys(err.fields).length) return setErrors(err.fields as Errors)
      setFormError(err.message)
    }
  }

  const input = (key: keyof Draft, hint?: string) => ({
    id: `signup-${key}`,
    'aria-invalid': errors[key] ? true : undefined,
    'aria-describedby': describedBy(`signup-${key}`, hint, errors[key]),
  })

  const passwordHint = `At least ${LIMITS.passwordMin} characters.`
  const hoursHint = 'Your usual weekly goal. You can change it any time.'
  const sessionHint = 'The longest you like to study in one sitting.'

  return (
    <form className="form" onSubmit={submit} noValidate>
      <fieldset className="form-section">
        <legend>Account</legend>
        <Field id="signup-username" label="Username" error={errors.username}>
          <input
            {...input('username')}
            autoComplete="username"
            maxLength={LIMITS.usernameMax}
            value={draft.username}
            onChange={(e) => set('username', e.target.value)}
          />
        </Field>
        <div className="form-row">
          <Field id="signup-password" label="Password" error={errors.password} hint={passwordHint}>
            <input
              {...input('password', passwordHint)}
              type="password"
              autoComplete="new-password"
              value={draft.password}
              onChange={(e) => set('password', e.target.value)}
            />
          </Field>
          <Field id="signup-confirm" label="Confirm password" error={errors.confirm}>
            <input
              {...input('confirm')}
              type="password"
              autoComplete="new-password"
              value={draft.confirm}
              onChange={(e) => set('confirm', e.target.value)}
            />
          </Field>
        </div>
      </fieldset>

      <fieldset className="form-section">
        <legend>About you</legend>
        <div className="form-row">
          <Field id="signup-major" label="Major" error={errors.major}>
            <input
              {...input('major')}
              maxLength={LIMITS.majorMax}
              placeholder="e.g. Data Science"
              value={draft.major}
              onChange={(e) => set('major', e.target.value)}
            />
          </Field>
          <Field id="signup-year" label="Year" error={errors.year}>
            <select {...input('year')} required value={draft.year} onChange={(e) => set('year', e.target.value)}>
              <option value="" disabled>
                Select…
              </option>
              {YEAR_OPTIONS.map((o) => (
                <option key={o.value} value={o.value}>
                  {o.label}
                </option>
              ))}
            </select>
          </Field>
        </div>
      </fieldset>

      <fieldset className="form-section">
        <legend>How you like to study</legend>
        <div className="form-row">
          <Field id="signup-study_hours_week" label="Hours per week" hint={hoursHint} error={errors.study_hours_week}>
            <input
              {...input('study_hours_week', hoursHint)}
              type="number"
              inputMode="numeric"
              min={LIMITS.hoursMin}
              max={LIMITS.hoursMax}
              value={draft.study_hours_week}
              onChange={(e) => set('study_hours_week', e.target.value)}
            />
          </Field>
          <Field id="signup-session_minutes" label="Session length (minutes)" hint={sessionHint} error={errors.session_minutes}>
            <input
              {...input('session_minutes', sessionHint)}
              type="number"
              inputMode="numeric"
              min={LIMITS.sessionMin}
              max={LIMITS.sessionMax}
              step={5}
              value={draft.session_minutes}
              onChange={(e) => set('session_minutes', e.target.value)}
            />
          </Field>
        </div>
        <Field id="signup-preferred_time" label="Preferred time of day" error={errors.preferred_time}>
          <select
            {...input('preferred_time')}
            required
            value={draft.preferred_time}
            onChange={(e) => set('preferred_time', e.target.value)}
          >
            <option value="" disabled>
              Select…
            </option>
            {TIME_OPTIONS.map((o) => (
              <option key={o.value} value={o.value}>
                {o.label} ({o.window})
              </option>
            ))}
          </select>
        </Field>
      </fieldset>

      {formError && (
        <p className="form-error" role="alert">
          {formError}
        </p>
      )}
      <button className="button button-primary" type="submit" disabled={busy}>
        {busy ? 'Creating account…' : 'Create account'}
      </button>
    </form>
  )
}
