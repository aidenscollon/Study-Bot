import { useState, type FormEvent } from 'react'
import { ApiError } from '../../api/client'
import { useAuth } from '../../auth/useAuth'
import { LIMITS } from '../../profile/options'
import {
  EMPTY_PROFILE_DRAFT,
  profileFromDraft,
  validateProfileDraft,
  type ProfileDraft,
  type ProfileErrors,
} from '../../profile/profileForm'
import { describedBy } from '../describedBy'
import { Field } from '../Field'
import { ProfileFieldsets } from '../profile/ProfileFieldsets'

interface Passwords {
  password: string
  confirm: string
}

type Errors = ProfileErrors & Partial<Record<keyof Passwords, string>>

function validatePasswords({ password, confirm }: Passwords): Errors {
  const errors: Errors = {}
  if (password.length < LIMITS.passwordMin) errors.password = `Use at least ${LIMITS.passwordMin} characters.`
  else if (new TextEncoder().encode(password).length > LIMITS.passwordMax)
    errors.password = `Use at most ${LIMITS.passwordMax} bytes (accented letters count as 2).`
  if (confirm !== password) errors.confirm = 'The passwords don’t match.'
  return errors
}

export function SignUpForm() {
  const { signUp } = useAuth()
  const [draft, setDraft] = useState<ProfileDraft>(EMPTY_PROFILE_DRAFT)
  const [passwords, setPasswords] = useState<Passwords>({ password: '', confirm: '' })
  const [errors, setErrors] = useState<Errors>({})
  const [formError, setFormError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  function clearError(key: keyof Errors) {
    if (errors[key]) setErrors((e) => ({ ...e, [key]: undefined }))
  }

  function setField(key: keyof ProfileDraft, value: string) {
    setDraft((d) => ({ ...d, [key]: value }))
    clearError(key)
  }

  function setPassword(key: keyof Passwords, value: string) {
    setPasswords((p) => ({ ...p, [key]: value }))
    clearError(key)
  }

  async function submit(e: FormEvent) {
    e.preventDefault()
    setFormError(null)
    const found = { ...validateProfileDraft(draft), ...validatePasswords(passwords) }
    setErrors(found)
    if (Object.keys(found).length) return

    setBusy(true)
    try {
      await signUp({ ...profileFromDraft(draft), password: passwords.password })
    } catch (err) {
      setBusy(false)
      if (!(err instanceof ApiError)) return setFormError('Something went wrong. Please try again.')
      if (err.status === 409) return setErrors({ username: 'That username is taken. Try another.' })
      if (Object.keys(err.fields).length) return setErrors(err.fields as Errors)
      setFormError(err.message)
    }
  }

  const passwordHint = `At least ${LIMITS.passwordMin} characters.`
  const control = (key: keyof Errors, hint?: string) => ({
    id: `signup-${key}`,
    'aria-invalid': errors[key] ? true : undefined,
    'aria-describedby': describedBy(`signup-${key}`, hint, errors[key]),
  })

  return (
    <form className="form" onSubmit={submit} noValidate>
      <fieldset className="form-section">
        <legend>Account</legend>
        <Field id="signup-username" label="Username" error={errors.username}>
          <input
            {...control('username')}
            autoComplete="username"
            maxLength={LIMITS.usernameMax}
            value={draft.username}
            onChange={(e) => setField('username', e.target.value)}
          />
        </Field>
        <div className="form-row">
          <Field id="signup-password" label="Password" error={errors.password} hint={passwordHint}>
            <input
              {...control('password', passwordHint)}
              type="password"
              autoComplete="new-password"
              value={passwords.password}
              onChange={(e) => setPassword('password', e.target.value)}
            />
          </Field>
          <Field id="signup-confirm" label="Confirm password" error={errors.confirm}>
            <input
              {...control('confirm')}
              type="password"
              autoComplete="new-password"
              value={passwords.confirm}
              onChange={(e) => setPassword('confirm', e.target.value)}
            />
          </Field>
        </div>
      </fieldset>

      <ProfileFieldsets idPrefix="signup" draft={draft} errors={errors} onChange={setField} />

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
