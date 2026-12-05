import { useAuth } from './auth/useAuth'
import { AuthScreen } from './components/auth/AuthScreen'
import { StatusBadge } from './components/StatusBadge'
import { useBackendStatus } from './hooks/useBackendStatus'
import { yearLabel } from './profile/options'

/**
 * The app shell. Logged out: the login / sign-up screen. Logged in: header, sidebar
 * and main area, which later steps fill in: profile panel (step 3), conversations (4),
 * chat (5), course materials (6).
 */
export default function App() {
  const backend = useBackendStatus()
  const { state, logout } = useAuth()

  return (
    <div className="app">
      <header className="app-header">
        <h1 className="brand">Study Bot</h1>
        <div className="header-right">
          <StatusBadge status={backend} />
          {state.status === 'authenticated' && (
            <>
              <span className="header-user">
                {state.profile.username}
                <span className="muted"> · {state.profile.major}, {yearLabel(state.profile.year)}</span>
              </span>
              <button className="button button-quiet" onClick={() => void logout()}>
                Log out
              </button>
            </>
          )}
        </div>
      </header>

      {backend === 'offline' && (
        <p className="banner banner-error" role="alert">
          Can’t reach the backend. Start it with{' '}
          <code>cd backend && python -m uvicorn main:api --reload --port 9999</code>
        </p>
      )}

      {state.status === 'loading' && <p className="loading muted">Loading…</p>}
      {state.status === 'anonymous' && <AuthScreen />}
      {state.status === 'authenticated' && (
        <div className="app-body">
          <aside className="sidebar" aria-label="Conversations">
            <p className="muted">Your conversations will appear here.</p>
          </aside>
          <main className="main">
            <section className="welcome">
              <h2>Welcome, {state.profile.username}</h2>
              <p className="muted">
                Your profile and class schedule come next, then conversations and chat.
              </p>
            </section>
          </main>
        </div>
      )}
    </div>
  )
}
