import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it } from 'vitest'
import { setToken } from '../../api/client'
import type { Conversation, Message } from '../../api/types'
import { mockApi, PROFILE } from '../../test/mockApi'
import { renderApp } from '../../test/renderApp'

const CONV: Conversation = { conversation_id: 5, profile_id: 1, title: null,
  created_at: '2026-12-04T14:00:00Z', updated_at: '2026-12-04T14:00:00Z' }

let nextId = 100
const message = (over: Partial<Message>): Message => ({
  message_id: nextId++, conversation_id: 5, role: 'user', content: '', created_at: '2026-12-04T14:01:00Z',
  route: null, router: null, search_query: null, prompt: null, is_schedule: false, schedule_version: null,
  model: null, input_tokens: null, output_tokens: null, thinking_tokens: null, truncated: false,
  grounding: null, sources: [], ...over,
})

const SCHEDULE = `## Assessment
Evenings are open.

## Weekly Schedule

| Day | Start | End | Minutes | Focus |
| --- | ----- | --- | ------- | ----- |
| Mon | 18:00 | 19:30 | 90 | CIS 4626: review |

Total: 1 h 30 min across 1 sessions.`

function turn(text: string, reply: string, over: Partial<Message> = {}) {
  return { user_message: message({ content: text }), assistant_message: message({ role: 'assistant', content: reply, ...over }) }
}

const base = (messages: Message[] = []) => ({
  'GET /openapi.json': { status: 200, body: {} },
  'GET /auth/me': { status: 200, body: PROFILE },
  'GET /profiles/1/conversations': { status: 200, body: [CONV] },
  'GET /conversations/5': { status: 200, body: { ...CONV, messages } },
})

const box = () => screen.getByLabelText('Your message')

beforeEach(() => {
  setToken('token-123')
  window.location.hash = '#/c/5'
})

describe('request box', () => {
  it('counts characters against the limit and estimates tokens', async () => {
    const user = userEvent.setup()
    mockApi(base())
    renderApp()
    await user.type(await screen.findByLabelText('Your message'), 'Make me a study plan')
    expect(screen.getByText(/characters/)).toHaveTextContent('20 / 2,000 characters')
    expect(screen.getByText(/tokens/)).toHaveTextContent('≈ 5 tokens')
  })

  it('refuses text over the limit before sending', async () => {
    const user = userEvent.setup()
    const { calls } = mockApi(base())
    renderApp()
    await screen.findByLabelText('Your message')
    await user.click(box())
    await user.paste('x'.repeat(2001))
    expect(screen.getByText(/too long/)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Send' })).toBeDisabled()
    await user.keyboard('{Enter}')
    expect(calls.some((c) => c.key.includes('/messages'))).toBe(false)
  })

  it('Shift+Enter adds a line; Enter sends', async () => {
    const user = userEvent.setup()
    const { calls } = mockApi({ ...base(), 'POST /conversations/5/messages': { status: 201, body: turn('a\nb', 'ok') } })
    renderApp()
    await user.type(await screen.findByLabelText('Your message'), 'a{Shift>}{Enter}{/Shift}b')
    expect(box()).toHaveValue('a\nb')
    await user.keyboard('{Enter}')
    await waitFor(() => expect(calls.some((c) => c.key === 'POST /conversations/5/messages')).toBe(true))
    expect(JSON.parse(String(calls.find((c) => c.key.includes('/messages'))!.init.body))).toEqual({ content: 'a\nb' })
  })
})

describe('sending', () => {
  it('shows the message at once, a thinking state, then the rendered reply', async () => {
    const user = userEvent.setup()
    let release!: () => void
    const replied = new Promise<void>((r) => (release = r))
    mockApi({
      ...base(),
      'POST /conversations/5/messages': async () => {
        await replied
        return { status: 201, body: turn('Plan my week', SCHEDULE, { is_schedule: true, schedule_version: 1 }) }
      },
    })
    renderApp()
    await user.type(await screen.findByLabelText('Your message'), 'Plan my week{Enter}')

    const thread = within(screen.getByRole('list', { name: 'Messages' }))
    expect(thread.getByText('Plan my week')).toBeInTheDocument()
    expect(thread.getByRole('status')).toHaveTextContent(/Thinking/)
    expect(box()).toHaveValue('')
    expect(screen.getByRole('button', { name: 'Sending…' })).toBeDisabled()

    release()
    expect(await screen.findByRole('table')).toBeInTheDocument() // the schedule, rendered as a table
    expect(screen.getByRole('cell', { name: '18:00' })).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Weekly Schedule' })).toBeInTheDocument()
    expect(screen.getByText('Schedule v1')).toBeInTheDocument()
    expect(screen.queryByText(/Thinking/)).not.toBeInTheDocument()
  })

  it('renders math with KaTeX', async () => {
    const user = userEvent.setup()
    mockApi({ ...base(), 'POST /conversations/5/messages': { status: 201,
      body: turn('explain lora', 'LoRA learns $\\Delta W = BA$ instead.\n\n$$W = W_0 + \\Delta W$$') } })
    const { container } = renderApp()
    await user.type(await screen.findByLabelText('Your message'), 'explain lora{Enter}')
    await waitFor(() => expect(container.querySelectorAll('.katex').length).toBeGreaterThanOrEqual(2))
    expect(container.querySelector('.katex-display')).not.toBeNull()
    expect(screen.queryByText(/\$\\Delta/)).not.toBeInTheDocument() // no raw LaTeX left
  })

  it('never renders HTML from a reply', async () => {
    const user = userEvent.setup()
    mockApi({ ...base(), 'POST /conversations/5/messages': { status: 201,
      body: turn('hi', 'Hello <img src="x" onerror="alert(1)"> <script>alert(2)</script>') } })
    const { container } = renderApp()
    await user.type(await screen.findByLabelText('Your message'), 'hi{Enter}')
    await screen.findByText(/Hello/)
    expect(container.querySelector('.md img')).toBeNull()
    expect(container.querySelector('.md script')).toBeNull()
  })

  it('shows What changed as a summary above the revised plan', async () => {
    const user = userEvent.setup()
    mockApi({ ...base(), 'POST /conversations/5/messages': { status: 201,
      body: turn('make Monday later', `**What changed:** Moved Monday to 19:00.\n\n${SCHEDULE}`, { is_schedule: true, schedule_version: 2 }) } })
    const { container } = renderApp()
    await user.type(await screen.findByLabelText('Your message'), 'make Monday later{Enter}')
    await screen.findByText('Moved Monday to 19:00.')
    expect(container.querySelector('.what-changed')).toHaveTextContent('What changedMoved Monday to 19:00.')
    expect(screen.getByText('Schedule v2')).toBeInTheDocument()
  })

  it('picks up the title the backend gives the conversation', async () => {
    const user = userEvent.setup()
    let sent = false
    mockApi({
      ...base(),
      'POST /conversations/5/messages': () => {
        sent = true
        return { status: 201, body: turn('Plan my week', 'ok') }
      },
      'GET /conversations/5': () => ({ status: 200, body: { ...CONV, title: sent ? 'Plan my week' : null,
        updated_at: '2026-12-04T15:00:00Z', messages: [] } }),
    })
    renderApp()
    await user.type(await screen.findByLabelText('Your message'), 'Plan my week{Enter}')
    expect(await screen.findByRole('heading', { name: 'Plan my week' })).toBeInTheDocument()
    const sidebar = within(screen.getByRole('navigation', { name: 'Your conversations' }))
    expect(sidebar.getByRole('link', { name: /Plan my week/ })).toBeInTheDocument()
  })
})

describe('when sending fails', () => {
  it('explains, keeps the message, and Try again resends it', async () => {
    const user = userEvent.setup()
    let attempts = 0
    const { calls } = mockApi({
      ...base(),
      'POST /conversations/5/messages': () =>
        ++attempts === 1
          ? { status: 429, body: { detail: 'The AI service is busy right now. Please wait a moment and try again.' } }
          : { status: 201, body: turn('Plan my week', 'Here is your plan.') },
    })
    renderApp()
    await user.type(await screen.findByLabelText('Your message'), 'Plan my week{Enter}')
    expect(await screen.findByText(/busy right now/)).toBeInTheDocument()
    expect(screen.getByText(/Nothing was saved/)).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Try again' }))
    expect(await screen.findByText('Here is your plan.')).toBeInTheDocument()
    expect(calls.filter((c) => c.key.includes('/messages')).map((c) => JSON.parse(String(c.init.body)).content))
      .toEqual(['Plan my week', 'Plan my week'])
  })

  it('Edit message puts the text back in the box', async () => {
    const user = userEvent.setup()
    mockApi({ ...base(), 'POST /conversations/5/messages': { status: 502, body: { detail: 'The reply was too long and got cut off.' } } })
    renderApp()
    await user.type(await screen.findByLabelText('Your message'), 'Plan my whole semester{Enter}')
    await user.click(await screen.findByRole('button', { name: 'Edit message' }))
    expect(box()).toHaveValue('Plan my whole semester')
    expect(screen.queryByText(/cut off/)).not.toBeInTheDocument()
  })
})
