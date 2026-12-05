import { useEffect, useState } from 'react'
import { ApiError } from '../../api/client'
import { createMeetings, deleteMeeting, listMeetings, updateMeeting } from '../../api/profile'
import type { CourseMeeting, Profile } from '../../api/types'
import { meetingChanges, meetingsFromValues, type MeetingValues } from '../../profile/meetings'
import { DAY_NAMES, sortMeetings } from '../../profile/time'
import { MeetingForm } from './MeetingForm'
import { WeekGrid } from './WeekGrid'
import { LoadError } from '../LoadError'

type Load = { status: 'loading' } | { status: 'error'; message: string } | { status: 'ready'; meetings: CourseMeeting[] }

/** The student's fixed weekly commitments: a timetable, a list, and add / edit / delete. */
export function ClassesSection({ profile }: { profile: Profile }) {
  const [load, setLoad] = useState<Load>({ status: 'loading' })
  const [attempt, setAttempt] = useState(0)
  const [adding, setAdding] = useState(false)
  const [editingId, setEditingId] = useState<number | null>(null)
  const [confirmingId, setConfirmingId] = useState<number | null>(null)
  const [actionError, setActionError] = useState<string | null>(null)

  useEffect(() => {
    let cancelled = false
    listMeetings(profile.profile_id)
      .then((meetings) => !cancelled && setLoad({ status: 'ready', meetings: sortMeetings(meetings) }))
      .catch((err: Error) => !cancelled && setLoad({ status: 'error', message: err.message }))
    return () => {
      cancelled = true
    }
  }, [profile.profile_id, attempt])

  const meetings = load.status === 'ready' ? load.meetings : []
  const setMeetings = (next: CourseMeeting[]) => setLoad({ status: 'ready', meetings: sortMeetings(next) })

  async function add(values: MeetingValues) {
    const created = await createMeetings(profile.profile_id, meetingsFromValues(values))
    setMeetings([...meetings, ...created])
    setAdding(false)
  }

  async function save(meeting: CourseMeeting, values: MeetingValues) {
    const changes = meetingChanges(meeting, values)
    if (Object.keys(changes).length) {
      const updated = await updateMeeting(meeting.meeting_id, changes)
      setMeetings(meetings.map((m) => (m.meeting_id === updated.meeting_id ? updated : m)))
    }
    setEditingId(null)
  }

  async function remove(meeting: CourseMeeting) {
    setActionError(null)
    try {
      await deleteMeeting(meeting.meeting_id)
      setMeetings(meetings.filter((m) => m.meeting_id !== meeting.meeting_id))
    } catch (err) {
      setActionError(err instanceof ApiError ? err.message : 'Could not delete the class.')
    } finally {
      setConfirmingId(null)
    }
  }

  return (
    <section className="page-section" aria-labelledby="classes-heading">
      <div className="section-head">
        <h2 id="classes-heading">Classes</h2>
        {!adding && load.status === 'ready' && (
          <button className="button" onClick={() => { setAdding(true); setEditingId(null) }}>
            Add class
          </button>
        )}
      </div>
      <p className="section-intro muted">
        Fixed weekly commitments. Study sessions are never placed on top of these, and keep a
        15-minute buffer before and after each.
      </p>

      {load.status === 'loading' && <p className="muted">Loading classes…</p>}
      {load.status === 'error' && (
        <LoadError
          what="your classes"
          message={load.message}
          onRetry={() => {
            setLoad({ status: 'loading' })
            setAttempt((n) => n + 1)
          }}
        />
      )}

      {adding && (
        <div className="inset">
          <h3 className="inset-title">Add a class</h3>
          <MeetingForm idPrefix="add" submitLabel="Add class" onSubmit={add} onCancel={() => setAdding(false)} />
        </div>
      )}

      {load.status === 'ready' && (
        <>
          <WeekGrid meetings={meetings} preferredTime={profile.preferred_time} />
          {actionError && (
            <p className="form-error" role="alert">
              {actionError}
            </p>
          )}
          {meetings.length === 0 ? (
            !adding && <p className="empty muted">No classes yet. Add your class times so schedules can work around them.</p>
          ) : (
            <table className="table meetings-table">
              <caption className="visually-hidden">Your classes</caption>
              <thead>
                <tr>
                  <th scope="col">Day</th>
                  <th scope="col">Time</th>
                  <th scope="col">Course</th>
                  <th scope="col"><span className="visually-hidden">Actions</span></th>
                </tr>
              </thead>
              <tbody>
                {meetings.map((m) =>
                  editingId === m.meeting_id ? (
                    <tr key={m.meeting_id} className="editing-row">
                      <td colSpan={4}>
                        <MeetingForm
                          initial={m}
                          idPrefix={`edit-${m.meeting_id}`}
                          submitLabel="Save"
                          onSubmit={(v) => save(m, v)}
                          onCancel={() => setEditingId(null)}
                        />
                      </td>
                    </tr>
                  ) : (
                    <tr key={m.meeting_id}>
                      <td>
                        <abbr title={DAY_NAMES[m.meeting_day]}>{m.meeting_day}</abbr>
                      </td>
                      <td className="num">
                        {m.start_time}–{m.end_time}
                      </td>
                      <td>
                        <span className="course-code">{m.course_code}</span>
                        {m.course_name && <span className="muted"> {m.course_name}</span>}
                      </td>
                      <td className="row-actions">
                        {confirmingId === m.meeting_id ? (
                          <>
                            <span className="muted">Delete this class?</span>
                            <button className="button-quiet danger" onClick={() => void remove(m)}>
                              Delete
                            </button>
                            <button className="button-quiet" onClick={() => setConfirmingId(null)}>
                              Keep
                            </button>
                          </>
                        ) : (
                          <>
                            <button
                              className="button-quiet"
                              aria-label={`Edit ${m.course_code} on ${DAY_NAMES[m.meeting_day]}`}
                              onClick={() => { setEditingId(m.meeting_id); setAdding(false) }}
                            >
                              Edit
                            </button>
                            <button
                              className="button-quiet"
                              aria-label={`Delete ${m.course_code} on ${DAY_NAMES[m.meeting_day]}`}
                              onClick={() => setConfirmingId(m.meeting_id)}
                            >
                              Delete
                            </button>
                          </>
                        )}
                      </td>
                    </tr>
                  ),
                )}
              </tbody>
            </table>
          )}
        </>
      )}
    </section>
  )
}
