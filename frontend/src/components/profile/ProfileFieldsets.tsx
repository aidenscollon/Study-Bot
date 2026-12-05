import type { ProfileDraft, ProfileErrors } from '../../profile/profileForm'
import { LIMITS, TIME_OPTIONS, YEAR_OPTIONS } from '../../profile/options'
import { describedBy } from '../describedBy'
import { Field } from '../Field'

interface Props {
  idPrefix: string
  draft: ProfileDraft
  errors: ProfileErrors
  onChange: (key: keyof ProfileDraft, value: string) => void
}

const HOURS_HINT = 'Your usual weekly goal. You can change it any time.'
const SESSION_HINT = 'The longest you like to study in one sitting.'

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
            id={id('session_minutes')}
            label="Session length (minutes)"
            hint={SESSION_HINT}
            error={errors.session_minutes}
          >
            <input
              {...control('session_minutes', SESSION_HINT)}
              type="number"
              inputMode="numeric"
              min={LIMITS.sessionMin}
              max={LIMITS.sessionMax}
              step={5}
              value={draft.session_minutes}
              onChange={(e) => onChange('session_minutes', e.target.value)}
            />
          </Field>
        </div>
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
      </fieldset>
    </>
  )
}
