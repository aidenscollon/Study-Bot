import { describe, expect, it, vi } from 'vitest'
import { ApiError, errorMessage, getToken, request, setToken } from './client'

/** The ApiError a request rejects with (fails the test if it resolves or throws something else). */
async function rejection(promise: Promise<unknown>): Promise<ApiError> {
  try {
    await promise
  } catch (err) {
    expect(err).toBeInstanceOf(ApiError)
    return err as ApiError
  }
  throw new Error('expected the request to fail')
}

function mockFetch(status: number, body?: unknown, raw?: string) {
  const text = raw ?? (body === undefined ? '' : JSON.stringify(body))
  return vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response(status === 204 ? null : text, { status }))
}

describe('request', () => {
  it('prefixes /api, parses JSON and defaults to GET', async () => {
    const fetchMock = mockFetch(200, { ok: true })
    await expect(request('/auth/me')).resolves.toEqual({ ok: true })
    const [url, init] = fetchMock.mock.calls[0]
    expect(url).toBe('/api/auth/me')
    expect(init?.method).toBe('GET')
  })

  it('sends JSON bodies as POST with a JSON content type', async () => {
    const fetchMock = mockFetch(201, { id: 1 })
    await request('/profiles', { json: { username: 'aiden' } })
    const init = fetchMock.mock.calls[0][1]!
    expect(init.method).toBe('POST')
    expect((init.headers as Record<string, string>)['Content-Type']).toBe('application/json')
    expect(init.body).toBe('{"username":"aiden"}')
  })

  it('sends forms url-encoded (the login endpoint expects this)', async () => {
    const fetchMock = mockFetch(200, {})
    await request('/auth/login', { form: { username: 'a b', password: 'p&q' } })
    const init = fetchMock.mock.calls[0][1]!
    expect((init.headers as Record<string, string>)['Content-Type']).toBe('application/x-www-form-urlencoded')
    expect(String(init.body)).toBe('username=a+b&password=p%26q')
  })

  it('attaches the stored token as a bearer header', async () => {
    setToken('abc123')
    const fetchMock = mockFetch(200, {})
    await request('/auth/me')
    expect((fetchMock.mock.calls[0][1]!.headers as Record<string, string>).Authorization).toBe('Bearer abc123')
  })

  it('returns undefined for 204 No Content', async () => {
    mockFetch(204)
    await expect(request('/auth/logout', { method: 'POST' })).resolves.toBeUndefined()
  })

  it('throws ApiError with the backend detail message', async () => {
    mockFetch(409, { detail: 'Username already taken' })
    const err = await rejection(request('/profiles', { json: {} }))
    expect(err.status).toBe(409)
    expect(err.message).toBe('Username already taken')
  })

  it('reports a network failure as status 0', async () => {
    vi.spyOn(globalThis, 'fetch').mockRejectedValue(new TypeError('Failed to fetch'))
    const err = await rejection(request('/auth/me'))
    expect(err.status).toBe(0)
    expect(err.message).toMatch(/Is the backend running/)
  })

  it('treats a non-JSON 5xx (the dev proxy with no backend) as unreachable', async () => {
    mockFetch(500, undefined, '')
    const err = await rejection(request('/auth/me'))
    expect(err.message).toMatch(/Is the backend running/)
  })
})

describe('errorMessage', () => {
  it('joins FastAPI validation errors into one sentence', () => {
    const body = {
      detail: [
        { loc: ['body', 'password'], msg: 'String should have at least 8 characters' },
        { loc: ['body', 'year'], msg: 'Value error, year must be 1-5' },
      ],
    }
    expect(errorMessage(422, body)).toBe(
      'password: String should have at least 8 characters; year: year must be 1-5',
    )
  })

  it('falls back to the status code', () => {
    expect(errorMessage(418, { something: 'else' })).toBe('Request failed (418)')
  })
})

describe('token storage', () => {
  it('stores, reads and clears the token', () => {
    expect(getToken()).toBeNull()
    setToken('t1')
    expect(getToken()).toBe('t1')
    setToken(null)
    expect(getToken()).toBeNull()
  })
})
