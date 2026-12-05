import { useEffect, useState, type FormEvent } from 'react'
import { ApiError } from '../../api/client'
import { createExam, deleteExam, listExams } from '../../api/profile'
import type { Exam, ExamCreate, Profile } from '../../api/types'
import { daysUntil, formatDay, sortExams, todayISO, whenLabel } from '../../profile/exams'
import { describedBy } from '../describedBy'
import { Field } from '../Field'
import { LoadError } from '../LoadError'

type Load = { status: 'loading' } | { status: 'error'; message: string } | { status: 'ready'; exams: Exam[] }

/** Dated exams and deadlines: schedules plan toward the upcoming ones. */
export function ExamsSection({ profile }: { profile: Profile }) {
  const [load, setLoad] = useState<Load>({ status: 'loading' })
  const [attempt, setAttempt] = useState(0)
  const [adding, setAdding] = useState(false)
  const [confirmingId, setConfirmingId] = useState<number | null>(null)
  const [actionError, setActionError] = useState<string | null>(null)

  useEffect(() => {
    let cancelled = false
    listExams(profile.profile_id)
      .then((exams) => !cancelled && setLoad({ status: 'ready', exams }))
      .catch((err: Error) => !cancelled && setLoad({ status: 'error', message: err.message }))
    return () => {
      cancelled = true
    }
  }, [profile.profile_id, attempt])

  const exams = load.status === 'ready' ? load.exams : []

  async function add(values: ExamCreate) {
    const created = await createExam(profile.profile_id, values)
    setLoad({ status: 'ready', exams: sortExams([...exams, created]) })
    setAdding(false)
  }

  async function remove(exam: Exam) {
    setActionError(null)
    try {
      await deleteExam(exam.exam_id)
      setLoad({ status: 'ready', exams: exams.filter((e) => e.exam_id !== exam.exam_id) })
    } catch (err) {
      setActionError(err instanceof ApiError ? err.message : 'Could not delete the exam.')
    } finally {
      setConfirmingId(null)
    }
  }

  const describe = (e: Exam) => `${e.course_code} ${e.title ?? 'exam'} on ${formatDay(e.exam_date)}`

  return (
    <section className="page-section" aria-labelledby="exams-heading">
      <div className="section-head">
        <h2 id="exams-heading">Exams</h2>
        {!adding && load.status === 'ready' && (
          <button className="button" onClick={() => setAdding(true)}>
            Add exam
          </button>
        )}
      </div>
      <p className="section-intro muted">
        Exams and deadlines schedules should plan toward. When one is within two weeks, its course
        gets more time in the days before, with a review the day before and a light exam day.
      </p>

      {load.status === 'loading' && <p className="muted">Loading exams…</p>}
      {load.status === 'error' && (
        <LoadError
          what="your exams"
          message={load.message}
          onRetry={() => {
            setLoad({ status: 'loading' })
            setAttempt((n) => n + 1)
          }}
        />
      )}

      {adding && (
        <div className="inset">
          <h3 className="inset-title">Add an exam</h3>
          <ExamForm onSubmit={add} onCancel={() => setAdding(false)} />
        </div>
      )}

      {load.status === 'ready' && (
        <>
          {actionError && (
            <p className="form-error" role="alert">
              {actionError}
            </p>
          )}
          {exams.length === 0 ? (
            !adding && <p className="empty muted">No exams yet. Add your exam dates so schedules can prepare you for them.</p>
          ) : (
            <table className="table exams-table">
              <caption className="visually-hidden">Your exams</caption>
              <thead>
                <tr>
                  <th scope="col">Date</th>
                  <th scope="col">Exam</th>
                  <th scope="col">When</th>
                  <th scope="col"><span className="visually-hidden">Actions</span></th>
                </tr>
              </thead>
              <tbody>
                {exams.map((e) => {
                  const past = daysUntil(e.exam_date) < 0
                  return (
                    <tr key={e.exam_id} className={past ? 'muted' : undefined}>
                      <td className="num">
                        <time dateTime={e.exam_date}>{formatDay(e.exam_date)}</time>
                      </td>
                      <td>
                        <span className="course-code">{e.course_code}</span>
                        {e.title && <span className={past ? undefined : 'muted'}> {e.title}</span>}
                      </td>
                      <td>{past ? 'Passed (not used)' : whenLabel(e.exam_date)}</td>
                      <td className="row-actions">
                        {confirmingId === e.exam_id ? (
                          <>
                            <span className="muted">Delete this exam?</span>
                            <button className="button-quiet danger" onClick={() => void remove(e)}>
                              Delete
                            </button>
                            <button className="button-quiet" onClick={() => setConfirmingId(null)}>
                              Keep
                            </button>
                          </>
                        ) : (
                          <button
                            className="button-quiet"
                            aria-label={`Delete ${describe(e)}`}
                            onClick={() => setConfirmingId(e.exam_id)}
                          >
                            Delete
                          </button>
                        )}
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          )}
        </>
      )}
    </section>
  )
}

type Errors = Partial<Record<'course_code' | 'title' | 'exam_date', string>>

function ExamForm({ onSubmit, onCancel }: { onSubmit: (values: ExamCreate) => Promise<void>; onCancel: () => void }) {
  const [code, setCode] = useState('')
  const [title, setTitle] = useState('')
  const [date, setDate] = useState('')
  const [errors, setErrors] = useState<Errors>({})
  const [formError, setFormError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const today = todayISO()

  function validate(): Errors {
    const found: Errors = {}
    if (!code.trim()) found.course_code = 'Enter the course code, e.g. CIS 4626.'
    if (!date) found.exam_date = 'Choose the date.'
    else if (date < today) found.exam_date = 'That date has passed. Choose today or later.'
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
      await onSubmit({ course_code: code.trim(), title: title.trim() || null, exam_date: date })
    } catch (err) {
      setBusy(false)
      if (!(err instanceof ApiError)) return setFormError('Something went wrong. Please try again.')
      if (Object.keys(err.fields).length) return setErrors(err.fields as Errors)
      setFormError(err.message)
    }
  }

  const aria = (key: keyof Errors) => ({
    id: `exam-${key}`,
    'aria-invalid': errors[key] ? true : undefined,
    'aria-describedby': describedBy(`exam-${key}`, undefined, errors[key]),
  })

  return (
    <form className="form meeting-form" onSubmit={submit} noValidate>
      <div className="form-row">
        <Field id="exam-course_code" label="Course code" error={errors.course_code}>
          <input {...aria('course_code')} maxLength={20} placeholder="e.g. CIS 4626" value={code} onChange={(e) => setCode(e.target.value)} />
        </Field>
        <Field id="exam-title" label="What it is (optional)" error={errors.title}>
          <input {...aria('title')} maxLength={100} placeholder="e.g. Midterm 2" value={title} onChange={(e) => setTitle(e.target.value)} />
        </Field>
      </div>
      <div className="form-row">
        <Field id="exam-exam_date" label="Date" error={errors.exam_date}>
          <input {...aria('exam_date')} type="date" min={today} value={date} onChange={(e) => setDate(e.target.value)} />
        </Field>
      </div>
      {formError && (
        <p className="form-error" role="alert">
          {formError}
        </p>
      )}
      <div className="form-actions">
        <button className="button button-primary" type="submit" disabled={busy}>
          {busy ? 'Saving…' : 'Add exam'}
        </button>
        <button className="button" type="button" onClick={onCancel} disabled={busy}>
          Cancel
        </button>
      </div>
    </form>
  )
}
