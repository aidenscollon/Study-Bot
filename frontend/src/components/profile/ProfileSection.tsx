import { useState, type FormEvent } from 'react'
import { ApiError } from '../../api/client'
import { updateProfile } from '../../api/profile'
import type { Profile } from '../../api/types'
import { useAuth } from '../../auth/useAuth'
import { LIMITS, TIME_OPTIONS, sessionLengthLabel, yearLabel } from '../../profile/options'
import {
  changedFields,
  draftFromProfile,
  profileFromDraft,
  validateProfileDraft,
  type ProfileDraft,
  type ProfileErrors,
} from '../../profile/profileForm'
import { describedBy } from '../describedBy'
import { Field } from '../Field'
import { ProfileFieldsets } from './ProfileFieldsets'

function timeLabel(p: Profile): string {
  const o = TIME_OPTIONS.find((t) => t.value === p.preferred_time)
  return o ? `${o.label}, ${o.window}` : String(p.preferred_time)
}

/** The student's details: a definition list, with Edit turning it into a form. */
export function ProfileSection({ profile }: { profile: Profile }) {
  const [editing, setEditing] = useState(false)
  const [saved, setSaved] = useState(false)

  return (
    <section className="page-section" aria-labelledby="profile-heading">
      <div className="section-head">
        <h2 id="profile-heading">Profile</h2>
        {!editing && (
          <button className="button" onClick={() => { setEditing(true); setSaved(false) }}>
            Edit profile
          </button>
        )}
      </div>
      <p className="section-intro muted">
        The assistant reads these on every message: schedules use your hours, session lengths and
        preferred time; explanations are pitched to your major and year.
      </p>
      {saved && !editing && (
        <p className="notice" role="status">
          Profile saved.
        </p>
      )}
      {editing ? (
        <ProfileEditForm
          profile={profile}
          onDone={(didSave) => {
            setEditing(false)
            setSaved(didSave)
          }}
        />
      ) : (
        <dl className="details">
          <div><dt>Username</dt><dd>{profile.username}</dd></div>
          <div><dt>Major</dt><dd>{profile.major}</dd></div>
          <div><dt>Year</dt><dd>{yearLabel(profile.year)}</dd></div>
          <div><dt>Weekly study target</dt><dd className="num">{profile.study_hours_week} hours</dd></div>
          <div><dt>Session length</dt><dd>{sessionLengthLabel(profile.session_length, profile.max_session_minutes)}</dd></div>
          <div><dt>Longest session</dt><dd className="num">{profile.max_session_minutes} minutes</dd></div>
          <div><dt>Preferred time</dt><dd>{timeLabel(profile)}</dd></div>
        </dl>
      )}
    </section>
  )
}

function ProfileEditForm({ profile, onDone }: { profile: Profile; onDone: (saved: boolean) => void }) {
  const { setProfile } = useAuth()
  const [draft, setDraft] = useState<ProfileDraft>(() => draftFromProfile(profile))
  const [errors, setErrors] = useState<ProfileErrors>({})
  const [formError, setFormError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  function setField(key: keyof ProfileDraft, value: string) {
    setDraft((d) => ({ ...d, [key]: value }))
    if (errors[key]) setErrors((e) => ({ ...e, [key]: undefined }))
  }

  async function submit(e: FormEvent) {
    e.preventDefault()
    setFormError(null)
    const found = validateProfileDraft(draft)
    setErrors(found)
    if (Object.keys(found).length) return

    const changes = changedFields(profile, profileFromDraft(draft))
    if (!Object.keys(changes).length) return onDone(false)

    setBusy(true)
    try {
      setProfile(await updateProfile(profile.profile_id, changes))
      onDone(true)
    } catch (err) {
      setBusy(false)
      if (!(err instanceof ApiError)) return setFormError('Something went wrong. Please try again.')
      if (err.status === 409) return setErrors({ username: 'That username is taken. Try another.' })
      if (Object.keys(err.fields).length) return setErrors(err.fields as ProfileErrors)
      setFormError(err.message)
    }
  }

  return (
    <form className="form form-narrow" onSubmit={submit} noValidate>
      <fieldset className="form-section">
        <legend>Account</legend>
        <Field id="profile-username" label="Username" error={errors.username}>
          <input
            id="profile-username"
            aria-invalid={errors.username ? true : undefined}
            aria-describedby={describedBy('profile-username', undefined, errors.username)}
            autoComplete="username"
            maxLength={LIMITS.usernameMax}
            value={draft.username}
            onChange={(e) => setField('username', e.target.value)}
          />
        </Field>
      </fieldset>
      <ProfileFieldsets idPrefix="profile" draft={draft} errors={errors} onChange={setField} />
      {formError && (
        <p className="form-error" role="alert">
          {formError}
        </p>
      )}
      <div className="form-actions">
        <button className="button button-primary" type="submit" disabled={busy}>
          {busy ? 'Saving…' : 'Save changes'}
        </button>
        <button className="button" type="button" onClick={() => onDone(false)} disabled={busy}>
          Cancel
        </button>
      </div>
    </form>
  )
}
