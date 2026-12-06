import { useAuth } from './auth/useAuth'
import { AuthScreen } from './components/auth/AuthScreen'
import { ProfilePage } from './components/profile/ProfilePage'
import { StudyPage } from './components/study/StudyPage'
import { LoadError } from './components/LoadError'
import { StatusBadge } from './components/StatusBadge'
import { useBackendStatus } from './hooks/useBackendStatus'
import { useHashRoute } from './hooks/useHashRoute'
import { yearLabel } from './profile/options'

/**
 * The app shell. Logged out: the login / sign-up screen. Logged in: header with the
 * Study page (conversations; chat and course materials come in steps 5-6) and the
 * Profile page.
 */
export default function App() {
  const backend = useBackendStatus()
  const { state, logout, retry } = useAuth()
  const route = useHashRoute()
  // The Study page fits the window: the header stays put and the conversation list and
  // the chat each scroll on their own. Other pages scroll normally under a sticky header.
  const fitsWindow = state.status === 'authenticated' && route.view === 'study'

  return (
    <div className={`app${fitsWindow ? ' app-fit' : ''}`}>
      <header className="app-header">
        <div className="header-left">
          <h1 className="brand">Study Bot</h1>
          {state.status === 'authenticated' && (
            <nav className="nav" aria-label="Pages">
              <a href="#/" aria-current={route.view === 'study' ? 'page' : undefined}>
                Study
              </a>
              <a href="#/profile" aria-current={route.view === 'profile' ? 'page' : undefined}>
                Profile
              </a>
            </nav>
          )}
        </div>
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
      {state.status === 'unreachable' && (
        <main className="main main-page">
          <section className="empty-state">
            <h2>Can’t open your account right now</h2>
            <LoadError what="your profile" message={state.message} onRetry={retry} />
            <p className="muted">You’re still logged in. This page checks again every few seconds.</p>
          </section>
        </main>
      )}
      {state.status === 'authenticated' &&
        (route.view === 'profile' ? (
          <main className="main main-page">
            <ProfilePage profile={state.profile} />
          </main>
        ) : (
          <StudyPage profile={state.profile} conversationId={route.conversationId} />
        ))}
    </div>
  )
}
