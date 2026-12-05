import { useEffect, useState } from 'react'
import { request } from '../api/client'

export type BackendStatus = 'checking' | 'online' | 'offline'

/** How often to try again while the backend is unreachable. */
export const RETRY_MS = 5000

/**
 * Checks that the FastAPI backend answers, using /openapi.json (served by every
 * FastAPI app, no login needed). While it is offline, it keeps retrying, so starting
 * the backend after the front end needs no page refresh.
 */
export function useBackendStatus(): BackendStatus {
  const [status, setStatus] = useState<BackendStatus>('checking')

  useEffect(() => {
    const controller = new AbortController()
    let timer: ReturnType<typeof setTimeout> | undefined

    const check = () => {
      request('/openapi.json', { signal: controller.signal })
        .then(() => setStatus('online'))
        .catch((err: Error) => {
          if (err.name === 'AbortError') return
          setStatus('offline')
          timer = setTimeout(check, RETRY_MS)
        })
    }
    check()

    return () => {
      controller.abort()
      clearTimeout(timer)
    }
  }, [])

  return status
}
