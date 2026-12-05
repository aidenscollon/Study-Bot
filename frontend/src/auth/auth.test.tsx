import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { getToken, setToken } from '../api/client'
import { mockApi, PROFILE, TOKEN } from '../test/mockApi'
import { renderApp } from '../test/renderApp'
import { SESSION_EXPIRED } from './AuthProvider'

const online = {
  'GET /openapi.json': { status: 200, body: {} },
  'GET /profiles/1/conversations': { status: 200, body: [] },
}

async function fillSignUp(user: ReturnType<typeof userEvent.setup>, overrides: Record<string, string> = {}) {
  const values: Record<string, string> = {
    Username: 'aiden', Password: 'correct-horse-42', 'Confirm password': 'correct-horse-42',
    Major: 'Data Science', 'Hours per week': '15', 'Max session length (minutes)': '90', ...overrides,
  }
  for (const [label, value] of Object.entries(values)) {
    const input = screen.getByLabelText(label)
    await user.clear(input)
    if (value) await user.type(input, value)
  }
  await user.selectOptions(screen.getByLabelText('Year'), 'Senior')
  await user.selectOptions(screen.getByLabelText('Preferred time of day'), 'Evening (17:00–21:00)')
}

describe('signing up', () => {
  it('creates the account, logs in, and shows the app', async () => {
    const user = userEvent.setup()
    const { calls } = mockApi({
      ...online,
      'POST /profiles': { status: 201, body: PROFILE },
      'POST /auth/login': { status: 200, body: TOKEN },
      'GET /auth/me': { status: 200, body: PROFILE },
    })
    renderApp()
    await user.click(screen.getByRole('tab', { name: 'Create account' }))
    await fillSignUp(user)
    await user.click(screen.getByRole('button', { name: 'Create account' }))

    expect(await screen.findByRole('heading', { name: /work on, aiden/ })).toBeInTheDocument()
    const sent = JSON.parse(String(calls.find((c) => c.key === 'POST /profiles')!.init.body))
    expect(sent).toEqual({
      username: 'aiden', password: 'correct-horse-42', major: 'Data Science',
      year: 4, study_hours_week: 15, max_session_minutes: 90, session_length: 'medium', preferred_time: 3,
    })
    expect(getToken()).toBe('token-123')
  })

  it('checks the form before sending anything', async () => {
    const user = userEvent.setup()
    const { calls } = mockApi(online)
    renderApp()
    await user.click(screen.getByRole('tab', { name: 'Create account' }))
    await fillSignUp(user, { Password: 'short', 'Confirm password': 'different', 'Hours per week': '200' })
    await user.click(screen.getByRole('button', { name: 'Create account' }))

    expect(screen.getByText('Use at least 8 characters.')).toBeInTheDocument()
    expect(screen.getByText('The passwords don’t match.')).toBeInTheDocument()
    expect(screen.getByText('A whole number from 0 to 168.')).toBeInTheDocument()
    expect(screen.getByLabelText('Password')).toHaveAttribute('aria-invalid', 'true')
    expect(calls.some((c) => c.key === 'POST /profiles')).toBe(false)
  })

  it('shows a taken username under the username field', async () => {
    const user = userEvent.setup()
    mockApi({ ...online, 'POST /profiles': { status: 409, body: { detail: 'Username already taken' } } })
    renderApp()
    await user.click(screen.getByRole('tab', { name: 'Create account' }))
    await fillSignUp(user)
    await user.click(screen.getByRole('button', { name: 'Create account' }))
    expect(await screen.findByText('That username is taken. Try another.')).toBeInTheDocument()
    expect(screen.getByLabelText('Username')).toHaveAttribute('aria-invalid', 'true')
  })

  it('puts server validation errors next to the right field', async () => {
    const user = userEvent.setup()
    mockApi({
      ...online,
      'POST /profiles': {
        status: 422,
        body: { detail: [{ loc: ['body', 'major'], msg: 'String should have at most 100 characters' }] },
      },
    })
    renderApp()
    await user.click(screen.getByRole('tab', { name: 'Create account' }))
    await fillSignUp(user)
    await user.click(screen.getByRole('button', { name: 'Create account' }))
    expect(await screen.findByText('String should have at most 100 characters')).toBeInTheDocument()
    expect(screen.getByLabelText('Major')).toHaveAttribute('aria-invalid', 'true')
  })
})

describe('logging in and out', () => {
  it('logs in and shows who is logged in', async () => {
    const user = userEvent.setup()
    const { calls } = mockApi({
      ...online,
      'POST /auth/login': { status: 200, body: TOKEN },
      'GET /auth/me': { status: 200, body: PROFILE },
    })
    renderApp()
    await user.type(screen.getByLabelText('Username'), 'aiden')
    await user.type(screen.getByLabelText('Password'), 'correct-horse-42')
    await user.click(screen.getByRole('button', { name: 'Log in' }))

    expect(await screen.findByText(/Data Science, Senior/)).toBeInTheDocument()
    expect(String(calls.find((c) => c.key === 'POST /auth/login')!.init.body)).toBe(
      'username=aiden&password=correct-horse-42',
    )
  })

  it('shows the error for a wrong password and stays on the form', async () => {
    const user = userEvent.setup()
    mockApi({ ...online, 'POST /auth/login': { status: 401, body: { detail: 'Incorrect username or password' } } })
    renderApp()
    await user.type(screen.getByLabelText('Username'), 'aiden')
    await user.type(screen.getByLabelText('Password'), 'wrong-password')
    await user.click(screen.getByRole('button', { name: 'Log in' }))
    expect(await screen.findByText('Incorrect username or password')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Log in' })).toBeEnabled()
    expect(getToken()).toBeNull()
  })

  it('stays logged in after a page refresh', async () => {
    setToken('token-123')
    mockApi({ ...online, 'GET /auth/me': { status: 200, body: PROFILE } })
    renderApp()
    expect(screen.getByText('Loading…')).toBeInTheDocument()
    expect(await screen.findByRole('heading', { name: /work on, aiden/ })).toBeInTheDocument()
  })

  it('returns to the login screen with a notice when the session has expired', async () => {
    setToken('expired-token')
    mockApi({ ...online, 'GET /auth/me': { status: 401, body: { detail: 'Not logged in' } } })
    renderApp()
    expect(await screen.findByText(SESSION_EXPIRED)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Log in' })).toBeInTheDocument()
    expect(getToken()).toBeNull()
  })

  it('keeps the session when the backend is unreachable, and resumes on retry', async () => {
    const user = userEvent.setup()
    setToken('token-123')
    let down = true
    mockApi({ ...online, 'GET /auth/me': () => (down ? { status: 502 } : { status: 200, body: PROFILE }) })
    renderApp()
    expect(await screen.findByRole('heading', { name: 'Can’t open your account right now' })).toBeInTheDocument()
    expect(screen.getByRole('alert')).toHaveTextContent('Cannot reach the server')
    expect(screen.queryByRole('button', { name: 'Log in' })).not.toBeInTheDocument()
    expect(getToken()).toBe('token-123')
    down = false
    await user.click(screen.getByRole('button', { name: 'Try again' }))
    expect(await screen.findByRole('heading', { name: /work on, aiden/ })).toBeInTheDocument()
  })

  it('logs out: revokes the token and returns to the login screen', async () => {
    const user = userEvent.setup()
    setToken('token-123')
    const { calls } = mockApi({
      ...online,
      'GET /auth/me': { status: 200, body: PROFILE },
      'POST /auth/logout': { status: 204 },
    })
    renderApp()
    await user.click(await screen.findByRole('button', { name: 'Log out' }))
    expect(await screen.findByRole('button', { name: 'Log in' })).toBeInTheDocument()
    expect(calls.some((c) => c.key === 'POST /auth/logout')).toBe(true)
    await waitFor(() => expect(getToken()).toBeNull())
    expect(screen.queryByText(SESSION_EXPIRED)).not.toBeInTheDocument()
  })
})
