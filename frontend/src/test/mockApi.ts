import { vi } from 'vitest'

type Result = { status: number; body?: unknown }
/** A handler may return a Promise, e.g. to hold a reply open while a test checks the waiting state. */
type Handler = (init: RequestInit) => Result | Promise<Result>

/**
 * Fake backend for tests: map "METHOD /path" to a handler. Records every call.
 * Unknown routes answer 404, so a missing mock shows up as a clear failure.
 */
export function mockApi(routes: Record<string, Handler | Result>) {
  const calls: { key: string; init: RequestInit }[] = []
  const fetchMock = vi.spyOn(globalThis, 'fetch').mockImplementation(async (input, init = {}) => {
    const path = String(input).replace(/^\/api/, '')
    const key = `${init.method ?? 'GET'} ${path}`
    calls.push({ key, init })
    const route = routes[key]
    const result = typeof route === 'function' ? await route(init) : route ?? { status: 404, body: { detail: `no mock for ${key}` } }
    const text = result.body === undefined ? null : JSON.stringify(result.body)
    return new Response(result.status === 204 ? null : text, { status: result.status })
  })
  return { calls, fetchMock }
}

export const PROFILE = {
  profile_id: 1,
  username: 'aiden',
  major: 'Data Science',
  year: 4,
  study_hours_week: 15,
  max_session_minutes: 90,
  session_length: 'medium',
  preferred_time: 3,
} as const

export const TOKEN = {
  access_token: 'token-123',
  token_type: 'bearer',
  profile_id: 1,
  expires_at: '2026-12-12T00:00:00Z',
} as const
