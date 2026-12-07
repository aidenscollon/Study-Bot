import { fireEvent, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it } from 'vitest'
import { getToken, setToken } from '../../api/client'
import type { CourseMeeting, Exam } from '../../api/types'
import { todayISO } from '../../profile/exams'
import { mockApi, PROFILE } from '../../test/mockApi'
import { renderApp } from '../../test/renderApp'

const TUE: CourseMeeting = { meeting_id: 7, profile_id: 1, course_code: 'CIS 4626', course_name: 'Deep Learning',
  meeting_day: 'Tue', start_time: '12:30', end_time: '13:45' }

const base = {
  'GET /openapi.json': { status: 200, body: {} },
  'GET /auth/me': { status: 200, body: PROFILE },
  'GET /profiles/1/exams': { status: 200, body: [] },
}

function body(calls: { key: string; init: RequestInit }[], key: string) {
  const call = calls.find((c) => c.key === key)
  return call ? JSON.parse(String(call.init.body)) : undefined
}

beforeEach(() => {
  setToken('token-123')
  window.location.hash = '#/profile'
})

describe('navigation', () => {
  it('opens the profile page from the header and keeps it in the URL', async () => {
    const user = userEvent.setup()
    window.location.hash = ''
    mockApi({ ...base, 'GET /profiles/1/meetings': { status: 200, body: [] } })
    renderApp()
    await user.click(await screen.findByRole('link', { name: 'Profile' }))
    expect(await screen.findByRole('heading', { name: 'Classes' })).toBeInTheDocument()
    expect(window.location.hash).toBe('#/profile')
    expect(screen.getByRole('link', { name: 'Profile' })).toHaveAttribute('aria-current', 'page')
  })
})

describe('profile', () => {
  it('shows the profile in words', async () => {
    mockApi({ ...base, 'GET /profiles/1/meetings': { status: 200, body: [] } })
    renderApp()
    const details = await screen.findByText('Weekly study target')
    expect(details.closest('dl')).toHaveTextContent('Senior')
    expect(details.closest('dl')).toHaveTextContent('Evening, 17:00–21:00')
    expect(details.closest('dl')).toHaveTextContent('Medium, mostly 45–90 minutes')
    expect(details.closest('dl')).toHaveTextContent('Longest session90 minutes')
  })

  it('saves only the changed fields and updates the header', async () => {
    const user = userEvent.setup()
    const { calls } = mockApi({
      ...base,
      'GET /profiles/1/meetings': { status: 200, body: [] },
      'PATCH /profiles/1': { status: 200, body: { ...PROFILE, study_hours_week: 12, major: 'Statistics' } },
    })
    renderApp()
    await user.click(await screen.findByRole('button', { name: 'Edit profile' }))
    await user.clear(screen.getByLabelText('Hours per week'))
    await user.type(screen.getByLabelText('Hours per week'), '12')
    await user.clear(screen.getByLabelText('Major'))
    await user.type(screen.getByLabelText('Major'), 'Statistics')
    await user.click(screen.getByRole('button', { name: 'Save changes' }))

    expect(await screen.findByText('Profile saved.')).toBeInTheDocument()
    expect(body(calls, 'PATCH /profiles/1')).toEqual({ study_hours_week: 12, major: 'Statistics' })
    expect(screen.getByText(/Statistics, Senior/)).toBeInTheDocument() // header
  })

  it('does not send anything when nothing changed', async () => {
    const user = userEvent.setup()
    const { calls } = mockApi({ ...base, 'GET /profiles/1/meetings': { status: 200, body: [] } })
    renderApp()
    await user.click(await screen.findByRole('button', { name: 'Edit profile' }))
    await user.click(screen.getByRole('button', { name: 'Save changes' }))
    expect(screen.getByRole('button', { name: 'Edit profile' })).toBeInTheDocument()
    expect(calls.some((c) => c.key.startsWith('PATCH'))).toBe(false)
  })

  it('shows a taken username under the field', async () => {
    const user = userEvent.setup()
    mockApi({
      ...base,
      'GET /profiles/1/meetings': { status: 200, body: [] },
      'PATCH /profiles/1': { status: 409, body: { detail: 'Username already taken' } },
    })
    renderApp()
    await user.click(await screen.findByRole('button', { name: 'Edit profile' }))
    await user.clear(screen.getByLabelText('Username'))
    await user.type(screen.getByLabelText('Username'), 'sean')
    await user.click(screen.getByRole('button', { name: 'Save changes' }))
    expect(await screen.findByText('That username is taken. Try another.')).toBeInTheDocument()
  })
})

describe('classes', () => {
  it('lists classes sorted by day and draws them on the timetable', async () => {
    const thu = { ...TUE, meeting_id: 8, meeting_day: 'Thu' as const }
    const mon = { ...TUE, meeting_id: 9, course_code: 'MATH 3080', course_name: null, meeting_day: 'Mon' as const,
      start_time: '17:30', end_time: '18:50' }
    mockApi({ ...base, 'GET /profiles/1/meetings': { status: 200, body: [thu, TUE, mon] } })
    const { container } = renderApp()
    const rows = within(await screen.findByRole('table')).getAllByRole('row').slice(1)
    expect(rows.map((r) => within(r).getAllByRole('cell')[0].textContent)).toEqual(['Mon', 'Tue', 'Thu'])
    expect(container.querySelectorAll('.week-block')).toHaveLength(3)
  })

  it('adds a class on several days in one request', async () => {
    const user = userEvent.setup()
    const { calls } = mockApi({
      ...base,
      'GET /profiles/1/meetings': { status: 200, body: [] },
      'POST /profiles/1/meetings': (init) => ({
        status: 201,
        body: JSON.parse(String(init.body)).map((m: object, i: number) => ({ ...m, meeting_id: 20 + i, profile_id: 1 })),
      }),
    })
    renderApp()
    await user.click(await screen.findByRole('button', { name: 'Add class' }))
    await user.type(screen.getByLabelText('Course code'), 'CIS 4626')
    await user.click(screen.getByLabelText('Tuesday'))
    await user.click(screen.getByLabelText('Thursday'))
    await user.type(screen.getByLabelText('Starts'), '12:30')
    await user.type(screen.getByLabelText('Ends'), '13:45')
    await user.click(within(screen.getByRole('heading', { name: 'Add a class' }).parentElement!).getByRole('button', { name: 'Add class' }))

    expect(await screen.findByRole('table')).toBeInTheDocument()
    expect(body(calls, 'POST /profiles/1/meetings')).toEqual([
      { course_code: 'CIS 4626', course_name: null, meeting_day: 'Tue', start_time: '12:30', end_time: '13:45' },
      { course_code: 'CIS 4626', course_name: null, meeting_day: 'Thu', start_time: '12:30', end_time: '13:45' },
    ])
    expect(screen.getAllByText('CIS 4626', { selector: '.course-code' })).toHaveLength(2)
  })

  it('checks the form before sending', async () => {
    const user = userEvent.setup()
    const { calls } = mockApi({ ...base, 'GET /profiles/1/meetings': { status: 200, body: [] } })
    renderApp()
    await user.click(await screen.findByRole('button', { name: 'Add class' }))
    await user.type(screen.getByLabelText('Starts'), '14:00')
    await user.type(screen.getByLabelText('Ends'), '13:00')
    await user.click(within(screen.getByRole('heading', { name: 'Add a class' }).parentElement!).getByRole('button', { name: 'Add class' }))
    expect(screen.getByText('Enter the course code, e.g. CIS 4626.')).toBeInTheDocument()
    expect(screen.getByText('Choose at least one day.')).toBeInTheDocument()
    expect(screen.getByText('The class must end after it starts.')).toBeInTheDocument()
    expect(calls.some((c) => c.key.startsWith('POST /profiles'))).toBe(false)
  })

  it('shows the backend’s overlap error in the form and adds nothing', async () => {
    const user = userEvent.setup()
    const overlap = 'MATH 3080 (Tue 13:00–14:00) overlaps CIS 4626 (Tue 12:30–13:45)'
    mockApi({
      ...base,
      'GET /profiles/1/meetings': { status: 200, body: [TUE] },
      'POST /profiles/1/meetings': { status: 409, body: { detail: overlap } },
    })
    renderApp()
    await user.click(await screen.findByRole('button', { name: 'Add class' }))
    await user.type(screen.getByLabelText('Course code'), 'MATH 3080')
    await user.click(screen.getByLabelText('Tuesday'))
    await user.type(screen.getByLabelText('Starts'), '13:00')
    await user.type(screen.getByLabelText('Ends'), '14:00')
    await user.click(within(screen.getByRole('heading', { name: 'Add a class' }).parentElement!).getByRole('button', { name: 'Add class' }))
    expect(await screen.findByText(overlap)).toBeInTheDocument()
    expect(screen.getAllByText(/CIS 4626|MATH 3080/, { selector: '.course-code' })).toHaveLength(1)
  })

  it('edits one meeting, sending only the change', async () => {
    const user = userEvent.setup()
    const { calls } = mockApi({
      ...base,
      'GET /profiles/1/meetings': { status: 200, body: [TUE] },
      'PATCH /meetings/7': { status: 200, body: { ...TUE, start_time: '12:00' } },
    })
    renderApp()
    await user.click(await screen.findByRole('button', { name: 'Edit CIS 4626 on Tuesday' }))
    const starts = screen.getByLabelText('Starts')
    await user.clear(starts)
    await user.type(starts, '12:00')
    await user.click(screen.getByRole('button', { name: 'Save' }))
    expect(await screen.findByText('12:00–13:45', { selector: 'td' })).toBeInTheDocument()
    expect(body(calls, 'PATCH /meetings/7')).toEqual({ start_time: '12:00' })
  })

  it('asks before deleting, and can keep the class', async () => {
    const user = userEvent.setup()
    const { calls } = mockApi({
      ...base,
      'GET /profiles/1/meetings': { status: 200, body: [TUE] },
      'DELETE /meetings/7': { status: 204 },
    })
    renderApp()
    await user.click(await screen.findByRole('button', { name: 'Delete CIS 4626 on Tuesday' }))
    expect(screen.getByText('Delete this class?')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Keep' }))
    expect(calls.some((c) => c.key.startsWith('DELETE'))).toBe(false)

    await user.click(screen.getByRole('button', { name: 'Delete CIS 4626 on Tuesday' }))
    await user.click(screen.getByRole('button', { name: 'Delete' }))
    expect(await screen.findByText(/No classes yet/)).toBeInTheDocument()
    expect(calls.some((c) => c.key === 'DELETE /meetings/7')).toBe(true)
  })
})

describe('exams', () => {
  const inDays = (n: number) => todayISO(new Date(Date.now() + n * 86_400_000))
  const exam = (over: Partial<Exam>): Exam => ({
    exam_id: 1, profile_id: 1, course_code: 'CIS 4626', title: 'Midterm 2', exam_date: inDays(5), ...over,
  })
  const withMeetings = { ...base, 'GET /profiles/1/meetings': { status: 200, body: [] } }

  it('lists exams soonest first, with how far away each is, and marks past ones as unused', async () => {
    mockApi({
      ...withMeetings,
      'GET /profiles/1/exams': { status: 200, body: [exam({ exam_id: 2, exam_date: inDays(-3), title: null }), exam({})] },
    })
    renderApp()
    const table = await screen.findByRole('table', { name: 'Your exams' })
    const rows = within(table).getAllByRole('row').slice(1)
    expect(rows[0]).toHaveTextContent('Passed (not used)')
    expect(rows[1]).toHaveTextContent('CIS 4626 Midterm 2')
    expect(rows[1]).toHaveTextContent('in 5 days')
  })

  it('adds an exam and shows it in date order', async () => {
    const user = userEvent.setup()
    const later = exam({ exam_id: 3, course_code: 'MATH 3080', title: 'Final', exam_date: inDays(20) })
    const { calls } = mockApi({
      ...withMeetings,
      'GET /profiles/1/exams': { status: 200, body: [later] },
      'POST /profiles/1/exams': (init) => ({ status: 201, body: { ...JSON.parse(String(init.body)), exam_id: 4, profile_id: 1 } }),
    })
    renderApp()
    await user.click(await screen.findByRole('button', { name: 'Add exam' }))
    await user.type(screen.getByLabelText('Course code'), ' CIS 4626 ')
    await user.type(screen.getByLabelText('What it is (optional)'), 'Midterm 2')
    fireEvent.change(screen.getByLabelText('Date'), { target: { value: inDays(4) } })
    await user.click(screen.getByRole('button', { name: 'Add exam' })) // the form's submit; the header button hides while adding

    expect(body(calls, 'POST /profiles/1/exams')).toEqual({ course_code: 'CIS 4626', title: 'Midterm 2', exam_date: inDays(4) })
    const rows = within(await screen.findByRole('table', { name: 'Your exams' })).getAllByRole('row').slice(1)
    expect(rows.map((r) => r.textContent)).toEqual([expect.stringContaining('CIS 4626'), expect.stringContaining('MATH 3080')])
  })

  it('refuses a date that has passed without sending anything', async () => {
    const user = userEvent.setup()
    const { calls } = mockApi(withMeetings)
    renderApp()
    await user.click(await screen.findByRole('button', { name: 'Add exam' }))
    await user.type(screen.getByLabelText('Course code'), 'CIS 4626')
    fireEvent.change(screen.getByLabelText('Date'), { target: { value: inDays(-1) } })
    await user.click(screen.getByRole('button', { name: 'Add exam' }))
    expect(screen.getByText('That date has passed. Choose today or later.')).toBeInTheDocument()
    expect(calls.some((c) => c.key === 'POST /profiles/1/exams')).toBe(false)
  })

  it('deletes an exam after confirming', async () => {
    const user = userEvent.setup()
    const { calls } = mockApi({
      ...withMeetings,
      'GET /profiles/1/exams': { status: 200, body: [exam({ exam_id: 9 })] },
      'DELETE /exams/9': { status: 204 },
    })
    renderApp()
    await user.click(await screen.findByRole('button', { name: /^Delete CIS 4626 Midterm 2 on / }))
    await user.click(screen.getByRole('button', { name: 'Delete' }))
    expect(await screen.findByText(/No exams yet/)).toBeInTheDocument()
    expect(calls.some((c) => c.key === 'DELETE /exams/9')).toBe(true)
  })
})

describe('deleting the account', () => {
  const withLists = { ...base, 'GET /profiles/1/meetings': { status: 200, body: [] } }

  it('asks for the username, deletes everything, and returns to the login screen', async () => {
    const user = userEvent.setup()
    const { calls } = mockApi({ ...withLists, 'DELETE /profiles/1': { status: 204 } })
    renderApp()
    await user.click(await screen.findByRole('button', { name: 'Delete account' }))

    const confirm = screen.getByRole('button', { name: 'Delete my account' })
    expect(confirm).toBeDisabled()
    await user.type(screen.getByLabelText('Username'), 'aide')
    expect(confirm).toBeDisabled() // only the exact username unlocks it
    await user.type(screen.getByLabelText('Username'), 'n')
    await user.click(confirm)

    expect(await screen.findByText('Your account and all of its data have been deleted.')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Log in' })).toBeInTheDocument()
    expect(calls.some((c) => c.key === 'DELETE /profiles/1')).toBe(true)
    expect(getToken()).toBeNull()
    expect(window.location.hash).toBe('#/') // the next login starts on the Study page
  })

  it('keeps you logged in and says so when the delete fails', async () => {
    const user = userEvent.setup()
    mockApi({ ...withLists, 'DELETE /profiles/1': { status: 500, body: { detail: 'Database is locked' } } })
    renderApp()
    await user.click(await screen.findByRole('button', { name: 'Delete account' }))
    await user.type(screen.getByLabelText('Username'), 'aiden')
    await user.click(screen.getByRole('button', { name: 'Delete my account' }))

    expect(await screen.findByText('Database is locked')).toHaveAttribute('role', 'alert')
    expect(getToken()).toBe('token-123')
    expect(screen.getByRole('heading', { name: 'Delete account' })).toBeInTheDocument()
  })

  it('cancelling closes the confirmation without sending anything', async () => {
    const user = userEvent.setup()
    const { calls } = mockApi(withLists)
    renderApp()
    await user.click(await screen.findByRole('button', { name: 'Delete account' }))
    await user.click(screen.getByRole('button', { name: 'Cancel' }))
    expect(screen.queryByRole('button', { name: 'Delete my account' })).not.toBeInTheDocument()
    expect(calls.some((c) => c.key.startsWith('DELETE'))).toBe(false)
  })
})
