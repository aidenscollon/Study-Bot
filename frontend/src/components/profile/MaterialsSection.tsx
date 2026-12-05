import { useEffect, useRef, useState, type FormEvent } from 'react'
import { ApiError } from '../../api/client'
import { deleteDocument, listDocuments, uploadDocument, uploadProblem, UPLOAD_TYPES } from '../../api/documents'
import { listMeetings } from '../../api/profile'
import type { CourseDocument, Profile } from '../../api/types'
import { formatWhen } from '../../lib/format'
import { Field } from '../Field'
import { LoadError } from '../LoadError'

type Load = { status: 'loading' } | { status: 'error'; message: string } | { status: 'ready'; documents: CourseDocument[] }

/** Lecture notes, slides and syllabi the tutor searches and cites (RAG). */
export function MaterialsSection({ profile }: { profile: Profile }) {
  const [load, setLoad] = useState<Load>({ status: 'loading' })
  const [attempt, setAttempt] = useState(0)
  const [courseCodes, setCourseCodes] = useState<string[]>([])
  const [confirmingId, setConfirmingId] = useState<number | null>(null)
  const [actionError, setActionError] = useState<string | null>(null)

  useEffect(() => {
    let cancelled = false
    listDocuments(profile.profile_id)
      .then((documents) => !cancelled && setLoad({ status: 'ready', documents }))
      .catch((err: Error) => !cancelled && setLoad({ status: 'error', message: err.message }))
    // Suggest the student's course codes when tagging a file (optional).
    listMeetings(profile.profile_id)
      .then((m) => !cancelled && setCourseCodes([...new Set(m.map((x) => x.course_code))].sort()))
      .catch(() => undefined)
    return () => {
      cancelled = true
    }
  }, [profile.profile_id, attempt])

  const documents = load.status === 'ready' ? load.documents : []

  async function remove(doc: CourseDocument) {
    setActionError(null)
    try {
      await deleteDocument(doc.document_id)
      setLoad({ status: 'ready', documents: documents.filter((d) => d.document_id !== doc.document_id) })
    } catch (err) {
      setActionError(err instanceof ApiError ? err.message : 'Could not delete the file.')
    } finally {
      setConfirmingId(null)
    }
  }

  return (
    <section className="page-section" aria-labelledby="materials-heading">
      <div className="section-head">
        <h2 id="materials-heading">Course materials</h2>
      </div>
      <p className="section-intro muted">
        Upload lecture notes, slides (exported as PDF) or a syllabus. When you ask about a course,
        the assistant searches these and cites the passages it uses. Uploaded text is sent to
        Google’s Gemini API to be indexed, so don’t upload anything private.
      </p>

      {load.status === 'ready' && (
        <UploadForm
          profileId={profile.profile_id}
          courseCodes={courseCodes}
          onUploaded={(doc) => setLoad({ status: 'ready', documents: [...documents, doc] })}
        />
      )}

      {load.status === 'loading' && <p className="muted">Loading materials…</p>}
      {load.status === 'error' && (
        <LoadError
          what="your materials"
          message={load.message}
          onRetry={() => {
            setLoad({ status: 'loading' })
            setAttempt((n) => n + 1)
          }}
        />
      )}
      {actionError && (
        <p className="form-error" role="alert">
          {actionError}
        </p>
      )}

      {load.status === 'ready' &&
        (documents.length === 0 ? (
          <p className="empty muted">
            No materials yet. Without them, the assistant answers course questions from general
            knowledge and says so.
          </p>
        ) : (
          <table className="table documents-table">
            <caption className="visually-hidden">Your course materials</caption>
            <thead>
              <tr>
                <th scope="col">File</th>
                <th scope="col">Course</th>
                <th scope="col" className="col-detail">Pages</th>
                <th scope="col" className="col-detail">Chunks</th>
                <th scope="col">Added</th>
                <th scope="col">
                  <span className="visually-hidden">Actions</span>
                </th>
              </tr>
            </thead>
            <tbody>
              {documents.map((d) => (
                <tr key={d.document_id}>
                  <td className="doc-name">{d.filename}</td>
                  <td>{d.course_code ?? <span className="muted">none</span>}</td>
                  <td className="num col-detail">{d.pages}</td>
                  <td className="num col-detail">{d.chunks}</td>
                  <td className="num">{formatWhen(d.created_at)}</td>
                  <td className="row-actions">
                    {confirmingId === d.document_id ? (
                      <>
                        <span className="muted">Delete this file?</span>
                        <button className="button-quiet danger" onClick={() => void remove(d)}>
                          Delete
                        </button>
                        <button className="button-quiet" onClick={() => setConfirmingId(null)}>
                          Keep
                        </button>
                      </>
                    ) : (
                      <button
                        className="button-quiet"
                        aria-label={`Delete ${d.filename}`}
                        onClick={() => setConfirmingId(d.document_id)}
                      >
                        Delete
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        ))}
    </section>
  )
}

function UploadForm({
  profileId,
  courseCodes,
  onUploaded,
}: {
  profileId: number
  courseCodes: string[]
  onUploaded: (doc: CourseDocument) => void
}) {
  const [file, setFile] = useState<File | null>(null)
  const [course, setCourse] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [done, setDone] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const input = useRef<HTMLInputElement>(null)

  function choose(f: File | null) {
    setDone(null)
    setFile(f)
    setError(f ? uploadProblem(f) : null)
  }

  async function submit(e: FormEvent) {
    e.preventDefault()
    if (!file) return setError('Choose a file to upload.')
    const problem = uploadProblem(file)
    if (problem) return setError(problem)
    setBusy(true)
    setError(null)
    try {
      const doc = await uploadDocument(profileId, file, course.trim() || null)
      onUploaded(doc)
      setDone(`${doc.filename} added: ${doc.pages} ${doc.pages === 1 ? 'page' : 'pages'}, ${doc.chunks} ${doc.chunks === 1 ? 'chunk' : 'chunks'}.`)
      setFile(null)
      setCourse('')
      if (input.current) input.current.value = ''
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'The upload failed. Please try again.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <form className="upload-form" onSubmit={submit} noValidate>
      <div className="upload-row">
        <Field id="upload-file" label="File" hint="PDF, .txt or .md, up to 10 MB">
          <input
            id="upload-file"
            ref={input}
            type="file"
            accept={UPLOAD_TYPES.join(',')}
            aria-describedby="upload-file-hint"
            onChange={(e) => choose(e.target.files?.[0] ?? null)}
          />
        </Field>
        <Field id="upload-course" label="Course (optional)">
          <input
            id="upload-course"
            list="upload-course-options"
            maxLength={20}
            placeholder="e.g. CIS 4626"
            value={course}
            onChange={(e) => setCourse(e.target.value)}
          />
          <datalist id="upload-course-options">
            {courseCodes.map((c) => (
              <option key={c} value={c} />
            ))}
          </datalist>
        </Field>
        <button className="button button-primary upload-button" type="submit" disabled={busy || !file || Boolean(error)}>
          {busy ? 'Uploading…' : 'Upload'}
        </button>
      </div>
      {busy && (
        <p className="muted" role="status">
          Reading and indexing the file. Long PDFs take a few seconds.
        </p>
      )}
      {error && (
        <p className="form-error" role="alert">
          {error}
        </p>
      )}
      {done && (
        <p className="notice" role="status">
          {done}
        </p>
      )}
    </form>
  )
}
