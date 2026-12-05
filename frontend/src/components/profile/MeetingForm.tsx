import { useState, type FormEvent } from 'react'
import { ApiError } from '../../api/client'
import type { CourseMeeting, Day } from '../../api/types'
import type { MeetingValues } from '../../profile/meetings'
import { DAYS, DAY_NAMES, toMinutes } from '../../profile/time'
import { describedBy } from '../describedBy'
import { Field } from '../Field'

interface Props {
  /** Editing one existing meeting (one day), or adding a class on several days. */
  initial?: CourseMeeting
  idPrefix: string
  submitLabel: string
  onSubmit: (values: MeetingValues) => Promise<void>
  onCancel: () => void
}

type Errors = Partial<Record<'course_code' | 'course_name' | 'days' | 'start_time' | 'end_time', string>>

/** One class on one or more days, e.g. "CIS 4626, Tue + Thu, 12:30–13:45". */
export function MeetingForm({ initial, idPrefix, submitLabel, onSubmit, onCancel }: Props) {
  const editing = Boolean(initial)
  const [code, setCode] = useState(initial?.course_code ?? '')
  const [name, setName] = useState(initial?.course_name ?? '')
  const [days, setDays] = useState<Day[]>(initial ? [initial.meeting_day] : [])
  const [start, setStart] = useState(initial?.start_time ?? '')
  const [end, setEnd] = useState(initial?.end_time ?? '')
  const [errors, setErrors] = useState<Errors>({})
  const [formError, setFormError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  function toggleDay(day: Day) {
    if (editing) setDays([day])
    else setDays((ds) => (ds.includes(day) ? ds.filter((d) => d !== day) : DAYS.filter((d) => d === day || ds.includes(d))))
    setErrors((e) => ({ ...e, days: undefined }))
  }

  function validate(): Errors {
    const found: Errors = {}
    if (!code.trim()) found.course_code = 'Enter the course code, e.g. CIS 4626.'
    if (!days.length) found.days = 'Choose at least one day.'
    if (!start) found.start_time = 'Enter a start time.'
    if (!end) found.end_time = 'Enter an end time.'
    else if (start && toMinutes(end) <= toMinutes(start)) found.end_time = 'The class must end after it starts.'
    return found
  }

  async function submit(e: FormEvent) {
    e.preventDefault()
    setFormError(null)
    const found = validate()
    setErrors(found)
    if (Object.keys(found).length) return
    setBusy(true)
    try {
      await onSubmit({ course_code: code.trim(), course_name: name.trim() || null, days, start_time: start, end_time: end })
    } catch (err) {
      setBusy(false)
      if (!(err instanceof ApiError)) return setFormError('Something went wrong. Please try again.')
      if (Object.keys(err.fields).length) {
        const fields = err.fields as Errors & { meeting_day?: string }
        return setErrors({ ...fields, days: fields.meeting_day ?? fields.days })
      }
      setFormError(err.message) // e.g. 409: "CIS 4626 (Tue 12:30–13:45) overlaps MATH 3080 (...)"
    }
  }

  const id = (key: string) => `${idPrefix}-${key}`
  const aria = (key: keyof Errors) => ({
    'aria-invalid': errors[key] ? true : undefined,
    'aria-describedby': describedBy(id(key), undefined, errors[key]),
  })

  return (
    <form className="form meeting-form" onSubmit={submit} noValidate>
      <div className="form-row">
        <Field id={id('course_code')} label="Course code" error={errors.course_code}>
          <input
            id={id('course_code')}
            {...aria('course_code')}
            maxLength={20}
            placeholder="e.g. CIS 4626"
            value={code}
            onChange={(e) => setCode(e.target.value)}
          />
        </Field>
        <Field id={id('course_name')} label="Course name (optional)" error={errors.course_name}>
          <input
            id={id('course_name')}
            {...aria('course_name')}
            maxLength={100}
            value={name}
            onChange={(e) => setName(e.target.value)}
          />
        </Field>
      </div>

      <fieldset className="field days" aria-describedby={errors.days ? id('days-error') : undefined}>
        <legend className="days-legend">{editing ? 'Day' : 'Days'}</legend>
        <div className="day-toggles">
          {DAYS.map((d) => (
            <label key={d} className="day-toggle" title={DAY_NAMES[d]}>
              <input
                type={editing ? 'radio' : 'checkbox'}
                name={id('days')}
                checked={days.includes(d)}
                onChange={() => toggleDay(d)}
                aria-label={DAY_NAMES[d]}
              />
              <span>{d}</span>
            </label>
          ))}
        </div>
        {errors.days && (
          <p className="field-error" id={id('days-error')} role="alert">
            {errors.days}
          </p>
        )}
      </fieldset>

      <div className="form-row">
        <Field id={id('start_time')} label="Starts" error={errors.start_time}>
          <input id={id('start_time')} {...aria('start_time')} type="time" step={300} value={start} onChange={(e) => setStart(e.target.value)} />
        </Field>
        <Field id={id('end_time')} label="Ends" error={errors.end_time}>
          <input id={id('end_time')} {...aria('end_time')} type="time" step={300} value={end} onChange={(e) => setEnd(e.target.value)} />
        </Field>
      </div>

      {formError && (
        <p className="form-error" role="alert">
          {formError}
        </p>
      )}
      <div className="form-actions">
        <button className="button button-primary" type="submit" disabled={busy}>
          {busy ? 'Saving…' : submitLabel}
        </button>
        <button className="button" type="button" onClick={onCancel} disabled={busy}>
          Cancel
        </button>
      </div>
    </form>
  )
}
