import { useState, type FormEvent } from 'react'
import { ApiError } from '../../api/client'
import type { Profile } from '../../api/types'
import { useAuth } from '../../auth/useAuth'
import { describedBy } from '../describedBy'
import { Field } from '../Field'

/**
 * Permanently deletes the account and everything stored with it. Because it can't be
 * undone, the student confirms by typing their username first.
 */
export function DeleteAccountSection({ profile }: { profile: Profile }) {
  const { deleteAccount } = useAuth()
  const [confirming, setConfirming] = useState(false)
  const [typed, setTyped] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const matches = typed.trim() === profile.username

  function cancel() {
    setConfirming(false)
    setTyped('')
    setError(null)
  }

  async function submit(e: FormEvent) {
    e.preventDefault()
    if (!matches || busy) return
    setBusy(true)
    setError(null)
    try {
      await deleteAccount(profile.profile_id) // on success the app returns to the login screen
    } catch (err) {
      setBusy(false)
      setError(err instanceof ApiError ? err.message : 'Could not delete the account. Please try again.')
    }
  }

  const hint = `Type your username, ${profile.username}, to confirm.`

  return (
    <section className="page-section" aria-labelledby="delete-account-heading">
      <div className="section-head">
        <h2 id="delete-account-heading">Delete account</h2>
        {!confirming && (
          <button className="button button-danger" onClick={() => setConfirming(true)}>
            Delete account
          </button>
        )}
      </div>
      <p className="section-intro muted">
        Permanently deletes your profile, classes, exams, conversations and uploaded course
        materials, including their copies in the course-material search. This can’t be undone.
      </p>

      {confirming && (
        <form className="inset inset-danger form form-narrow" onSubmit={submit} noValidate>
          <h3 className="inset-title">Delete your account and all of its data?</h3>
          <Field id="delete-account-confirm" label="Username" hint={hint}>
            <input
              id="delete-account-confirm"
              aria-describedby={describedBy('delete-account-confirm', hint, undefined)}
              autoComplete="off"
              autoCapitalize="off"
              spellCheck={false}
              value={typed}
              onChange={(e) => setTyped(e.target.value)}
              autoFocus
            />
          </Field>
          {error && (
            <p className="form-error" role="alert">
              {error}
            </p>
          )}
          <div className="form-actions">
            <button className="button button-danger" type="submit" disabled={!matches || busy}>
              {busy ? 'Deleting…' : 'Delete my account'}
            </button>
            <button className="button" type="button" onClick={cancel} disabled={busy}>
              Cancel
            </button>
          </div>
        </form>
      )}
    </section>
  )
}
