import { StatusBadge } from './components/StatusBadge'
import { useBackendStatus } from './hooks/useBackendStatus'

/**
 * The app shell: header, sidebar and main area. Later steps fill these in:
 * login (step 2), profile panel (3), conversations (4), chat (5), materials (6).
 */
export default function App() {
  const backend = useBackendStatus()

  return (
    <div className="app">
      <header className="app-header">
        <h1 className="brand">Study Bot</h1>
        <StatusBadge status={backend} />
      </header>

      <div className="app-body">
        <aside className="sidebar" aria-label="Conversations">
          <p className="muted">Your conversations will appear here.</p>
        </aside>

        <main className="main">
          <section className="welcome">
            <h2>Your AI study assistant</h2>
            <p>
              Build weekly study schedules around your classes, and ask questions about your own
              course materials.
            </p>
            {backend === 'offline' && (
              <p className="notice notice-error">
                Can’t reach the backend. Start it with{' '}
                <code>cd backend && python -m uvicorn main:api --reload --port 9999</code>
              </p>
            )}
          </section>
        </main>
      </div>
    </div>
  )
}
