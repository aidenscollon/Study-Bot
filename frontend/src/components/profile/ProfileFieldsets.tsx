import type { ProfileDraft, ProfileErrors } from '../../profile/profileForm'
import { LIMITS, SESSION_LENGTH_OPTIONS, TIME_OPTIONS, YEAR_OPTIONS } from '../../profile/options'
import { describedBy } from '../describedBy'
import { Field } from '../Field'

interface Props {
  idPrefix: string
  draft: ProfileDraft
  errors: ProfileErrors
  onChange: (key: keyof ProfileDraft, value: string) => void
}

const HOURS_HINT = 'Your usual weekly goal. You can change it any time.'
const MAX_HINT = 'No session will be longer than this.'
const LENGTH_HINT = 'Most sessions fall in this range, with lengths varied to fit your week.'

/** "About you" and "How you like to study": used by sign-up and by the profile editor. */
export function ProfileFieldsets({ idPrefix, draft, errors, onChange }: Props) {
  const control = (key: keyof ProfileDraft, hint?: string) => ({
    id: `${idPrefix}-${key}`,
    'aria-invalid': errors[key] ? true : undefined,
    'aria-describedby': describedBy(`${idPrefix}-${key}`, hint, errors[key]),
  })
  const id = (key: keyof ProfileDraft) => `${idPrefix}-${key}`

  return (
    <>
      <fieldset className="form-section">
        <legend>About you</legend>
        <div className="form-row">
          <Field id={id('major')} label="Major" error={errors.major}>
            <input
              {...control('major')}
              maxLength={LIMITS.majorMax}
              placeholder="e.g. Data Science"
              value={draft.major}
              onChange={(e) => onChange('major', e.target.value)}
            />
          </Field>
          <Field id={id('year')} label="Year" error={errors.year}>
            <select {...control('year')} required value={draft.year} onChange={(e) => onChange('year', e.target.value)}>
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
          <Field id={id('study_hours_week')} label="Hours per week" hint={HOURS_HINT} error={errors.study_hours_week}>
            <input
              {...control('study_hours_week', HOURS_HINT)}
              type="number"
              inputMode="numeric"
              min={LIMITS.hoursMin}
              max={LIMITS.hoursMax}
              value={draft.study_hours_week}
              onChange={(e) => onChange('study_hours_week', e.target.value)}
            />
          </Field>
          <Field
            id={id('max_session_minutes')}
            label="Max session length (minutes)"
            hint={MAX_HINT}
            error={errors.max_session_minutes}
          >
            <input
              {...control('max_session_minutes', MAX_HINT)}
              type="number"
              inputMode="numeric"
              min={LIMITS.sessionMin}
              max={LIMITS.sessionMax}
              step={5}
              value={draft.max_session_minutes}
              onChange={(e) => onChange('max_session_minutes', e.target.value)}
            />
          </Field>
        </div>
        <div className="form-row">
          <Field id={id('session_length')} label="Preferred session length" hint={LENGTH_HINT} error={errors.session_length}>
            <select
              {...control('session_length', LENGTH_HINT)}
              required
              value={draft.session_length}
              onChange={(e) => onChange('session_length', e.target.value)}
            >
              {SESSION_LENGTH_OPTIONS.map((o) => (
                <option key={o.value} value={o.value}>
                  {o.label} ({o.low}–{o.high} min)
                </option>
              ))}
            </select>
          </Field>
          <Field id={id('preferred_time')} label="Preferred time of day" error={errors.preferred_time}>
            <select
              {...control('preferred_time')}
              required
              value={draft.preferred_time}
              onChange={(e) => onChange('preferred_time', e.target.value)}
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
        </div>
      </fieldset>
    </>
  )
}
