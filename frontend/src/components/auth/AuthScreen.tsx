import { useState } from 'react'
import { useAuth } from '../../auth/useAuth'
import { LoginForm } from './LoginForm'
import { SignUpForm } from './SignUpForm'

type Mode = 'login' | 'signup'

/** Shown when nobody is logged in: what the app does, and the two forms. */
export function AuthScreen() {
  const { state } = useAuth()
  const [mode, setMode] = useState<Mode>('login')
  const notice = state.status === 'anonymous' ? state.notice : null

  return (
    <div className="auth">
      <section className="auth-intro">
        <h2>Plan your week. Understand your courses.</h2>
        <ol className="auth-points">
          <li>
            <span className="auth-point-title">Weekly study schedules</span>
            Built around your class times, your preferred hours and how long you like to study.
          </li>
          <li>
            <span className="auth-point-title">Answers from your own notes</span>
            Upload lecture notes or slides; answers cite the exact passages they use.
          </li>
          <li>
            <span className="auth-point-title">Refine as you go</span>
            Ask for changes in plain language and the plan updates, keeping what you didn’t change.
          </li>
        </ol>
      </section>

      <section className="auth-panel" aria-label={mode === 'login' ? 'Log in' : 'Create account'}>
        <div className="tabs" role="tablist">
          <button
            role="tab"
            aria-selected={mode === 'login'}
            className="tab"
            onClick={() => setMode('login')}
          >
            Log in
          </button>
          <button
            role="tab"
            aria-selected={mode === 'signup'}
            className="tab"
            onClick={() => setMode('signup')}
          >
            Create account
          </button>
        </div>
        {notice && (
          <p className="notice" role="status">
            {notice}
          </p>
        )}
        {mode === 'login' ? <LoginForm /> : <SignUpForm />}
      </section>
    </div>
  )
}
