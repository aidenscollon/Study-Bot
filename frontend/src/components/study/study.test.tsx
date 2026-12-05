import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it } from 'vitest'
import { setToken } from '../../api/client'
import type { Conversation, ConversationDetail, Message } from '../../api/types'
import { mockApi, PROFILE } from '../../test/mockApi'
import { renderApp } from '../../test/renderApp'

const conv = (id: number, title: string | null, updated: string): Conversation => ({
  conversation_id: id, profile_id: 1, title, created_at: '2026-12-01T10:00:00Z', updated_at: updated,
})

const msg = (over: Partial<Message>): Message => ({
  message_id: 1, conversation_id: 5, role: 'user', content: 'Make me a study plan', created_at: '2026-12-04T14:00:00Z',
  route: null, router: null, search_query: null, prompt: null, is_schedule: false, schedule_version: null,
  model: null, input_tokens: null, output_tokens: null, thinking_tokens: null, truncated: false,
  grounding: null, sources: [], ...over,
})

const OLDER = conv(4, 'Explain LoRA', '2026-12-02T09:00:00Z')
const NEWER = conv(5, 'Week 1 plan', '2026-12-04T14:00:00Z')
const DETAIL: ConversationDetail = {
  ...NEWER,
  messages: [
    msg({ message_id: 1 }),
    msg({ message_id: 2, role: 'assistant', content: '## Assessment\nPlenty of evening time.', is_schedule: true, schedule_version: 1 }),
  ],
}

const base = {
  'GET /openapi.json': { status: 200, body: {} },
  'GET /auth/me': { status: 200, body: PROFILE },
  'GET /profiles/1/conversations': { status: 200, body: [NEWER, OLDER] },
}

const sidebar = () => within(screen.getByRole('navigation', { name: 'Your conversations' }))

beforeEach(() => setToken('token-123'))

describe('conversation list', () => {
  it('lists conversations, most recent first, with a home view when none is open', async () => {
    mockApi(base)
    renderApp()
    expect(await screen.findByRole('heading', { name: /What would you like to work on/ })).toBeInTheDocument()
    await screen.findByRole('navigation', { name: 'Your conversations' })
    expect(sidebar().getAllByRole('link').map((a) => a.textContent)).toEqual([
      expect.stringContaining('Week 1 plan'),
      expect.stringContaining('Explain LoRA'),
    ])
  })

  it('labels the example requests as examples, not saved conversations', async () => {
    mockApi(base)
    renderApp()
    const examples = await screen.findByRole('figure', { name: /Examples/ })
    expect(examples).toHaveTextContent('For illustration only. These aren’t saved conversations.')
    expect(within(examples).getByText('Explain LoRA.')).toBeInTheDocument()
    // examples are not links or buttons: they don't look like (or act like) real conversations
    expect(within(examples).queryAllByRole('link')).toHaveLength(0)
    expect(within(examples).queryAllByRole('button')).toHaveLength(0)
  })

  it('says so when there are none', async () => {
    mockApi({ ...base, 'GET /profiles/1/conversations': { status: 200, body: [] } })
    renderApp()
    expect(await screen.findByText('No conversations yet.')).toBeInTheDocument()
  })
})

describe('opening a conversation', () => {
  it('loads it from the URL (e.g. after a refresh) and marks it in the list', async () => {
    window.location.hash = '#/c/5'
    mockApi({ ...base, 'GET /conversations/5': { status: 200, body: DETAIL } })
    renderApp()
    expect(await screen.findByRole('heading', { name: 'Week 1 plan' })).toBeInTheDocument()
    expect(sidebar().getByRole('link', { name: /Week 1 plan/ })).toHaveAttribute('aria-current', 'page')
    expect(screen.getByText('Make me a study plan')).toBeInTheDocument()
    expect(screen.getByText('Schedule v1')).toBeInTheDocument()
    expect(screen.getByText(/2 messages/)).toBeInTheDocument()
  })

  it('opens another conversation when its link is clicked', async () => {
    const user = userEvent.setup()
    window.location.hash = '#/c/5'
    mockApi({
      ...base,
      'GET /conversations/5': { status: 200, body: DETAIL },
      'GET /conversations/4': { status: 200, body: { ...OLDER, messages: [] } },
    })
    renderApp()
    await screen.findByRole('heading', { name: 'Week 1 plan' })
    await user.click(sidebar().getByRole('link', { name: /Explain LoRA/ }))
    expect(await screen.findByRole('heading', { name: 'Explain LoRA' })).toBeInTheDocument()
    expect(screen.getByText(/No messages yet/)).toBeInTheDocument()
    expect(window.location.hash).toBe('#/c/4')
  })

  it('shows "not found" for a deleted or unknown conversation', async () => {
    window.location.hash = '#/c/99'
    mockApi({ ...base, 'GET /conversations/99': { status: 404, body: { detail: 'Conversation not found' } } })
    renderApp()
    expect(await screen.findByRole('heading', { name: 'Conversation not found' })).toBeInTheDocument()
  })
})

describe('managing conversations', () => {
  it('starts a new conversation, opens it and puts it at the top', async () => {
    const user = userEvent.setup()
    const created = conv(6, null, '2026-12-05T08:00:00Z')
    mockApi({
      ...base,
      'POST /profiles/1/conversations': { status: 201, body: created },
      'GET /conversations/6': { status: 200, body: { ...created, messages: [] } },
    })
    renderApp()
    // the sidebar's button (the home view has one too)
    const aside = within(await screen.findByRole('complementary', { name: 'Conversations' }))
    await user.click(aside.getByRole('button', { name: 'New conversation' }))
    await waitFor(() => expect(window.location.hash).toBe('#/c/6'))
    expect(await screen.findByText(/No messages yet/)).toBeInTheDocument()
    const links = sidebar().getAllByRole('link')
    expect(links[0]).toHaveTextContent('New conversation')
    expect(links[0]).toHaveAttribute('aria-current', 'page')
  })

  it('renames, updating the header and the list', async () => {
    const user = userEvent.setup()
    window.location.hash = '#/c/5'
    const { calls } = mockApi({
      ...base,
      'GET /conversations/5': { status: 200, body: DETAIL },
      'PATCH /conversations/5': { status: 200, body: { ...NEWER, title: 'Midterm week' } },
    })
    renderApp()
    await user.click(await screen.findByRole('button', { name: 'Rename' }))
    const input = screen.getByLabelText('Conversation title')
    await user.clear(input)
    await user.type(input, 'Midterm week{Enter}')
    expect(await screen.findByRole('heading', { name: 'Midterm week' })).toBeInTheDocument()
    expect(sidebar().getByRole('link', { name: /Midterm week/ })).toBeInTheDocument()
    expect(JSON.parse(String(calls.find((c) => c.key === 'PATCH /conversations/5')!.init.body))).toEqual({
      title: 'Midterm week',
    })
  })

  it('asks before deleting; deleting returns to the home view', async () => {
    const user = userEvent.setup()
    window.location.hash = '#/c/5'
    const { calls } = mockApi({
      ...base,
      'GET /conversations/5': { status: 200, body: DETAIL },
      'DELETE /conversations/5': { status: 204 },
    })
    renderApp()
    await user.click(await screen.findByRole('button', { name: 'Delete' }))
    await user.click(screen.getByRole('button', { name: 'Keep' }))
    expect(calls.some((c) => c.key.startsWith('DELETE'))).toBe(false)

    await user.click(screen.getByRole('button', { name: 'Delete' }))
    await user.click(screen.getByRole('button', { name: 'Delete' }))
    expect(await screen.findByRole('heading', { name: /What would you like to work on/ })).toBeInTheDocument()
    expect(window.location.hash).toBe('#/')
    expect(sidebar().queryByRole('link', { name: /Week 1 plan/ })).not.toBeInTheDocument()
  })
})

describe('blank conversations and load errors', () => {
  it('opens an existing blank conversation instead of creating another', async () => {
    const user = userEvent.setup()
    window.location.hash = '#/'
    const blank = conv(7, null, '2026-12-03T08:00:00Z') // untitled = no messages yet
    const { calls } = mockApi({
      ...base,
      'GET /profiles/1/conversations': { status: 200, body: [NEWER, blank, OLDER] },
      'GET /conversations/7': { status: 200, body: { ...blank, messages: [] } },
    })
    renderApp()
    const aside = within(await screen.findByRole('complementary', { name: 'Conversations' }))
    await screen.findByRole('navigation', { name: 'Your conversations' })
    await user.click(aside.getByRole('button', { name: 'New conversation' }))
    await waitFor(() => expect(window.location.hash).toBe('#/c/7'))
    expect(await screen.findByLabelText('Your message')).toHaveFocus()
    expect(calls.some((c) => c.key === 'POST /profiles/1/conversations')).toBe(false)
  })

  it('offers to try again when the list cannot be loaded', async () => {
    const user = userEvent.setup()
    window.location.hash = '#/'
    let fail = true
    mockApi({
      ...base,
      'GET /profiles/1/conversations': () =>
        fail ? { status: 500, body: { detail: 'Database is locked.' } } : { status: 200, body: [NEWER] },
    })
    renderApp()
    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent('Could not load your conversations. Database is locked.')
    fail = false
    await user.click(within(alert).getByRole('button', { name: 'Try again' }))
    expect(await screen.findByRole('link', { name: /Week 1 plan/ })).toBeInTheDocument()
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })

  it('offers to try again when a conversation cannot be loaded', async () => {
    const user = userEvent.setup()
    window.location.hash = '#/c/5'
    let fail = true
    mockApi({
      ...base,
      // a 502 with no body: Vite's proxy when the backend is down
      'GET /conversations/5': () => (fail ? { status: 502 } : { status: 200, body: DETAIL }),
    })
    renderApp()
    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent('Could not load this conversation. Cannot reach the server. Is the backend running?')
    fail = false
    await user.click(within(alert).getByRole('button', { name: 'Try again' }))
    expect(await screen.findByRole('heading', { name: 'Week 1 plan' })).toBeInTheDocument()
  })
})
