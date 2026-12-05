import type { BackendStatus } from '../hooks/useBackendStatus'

const LABELS: Record<BackendStatus, string> = {
  checking: 'Connecting…',
  online: 'Backend connected',
  offline: 'Backend offline',
}

export function StatusBadge({ status }: { status: BackendStatus }) {
  return (
    <span className={`status status-${status}`} role="status">
      <span className="status-dot" aria-hidden="true" />
      <span className="status-label">{LABELS[status]}</span>
    </span>
  )
}
