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
  it('warns that messages are saved and sent to Gemini, as part of the box’s description', async () => {
    mockApi(base())
    renderApp()
    const box = await screen.findByLabelText('Your message')
    expect(box).toHaveAccessibleDescription(/sent to Google’s Gemini API/)
    expect(box).toHaveAccessibleDescription(/don’t include personal details/)
  })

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
    // the schedule, laid out as a calendar + session list
    const schedule = await screen.findByRole('region', { name: 'Weekly schedule, version 1' })
    expect(within(schedule).getByRole('cell', { name: '18:00–19:30' })).toBeInTheDocument()
    expect(await screen.findByText('Evenings are open.')).toBeInTheDocument() // the Assessment text (loads lazily)
    expect(screen.getByText('Schedule v1')).toBeInTheDocument()
    expect(screen.queryByText(/Thinking…/)).not.toBeInTheDocument()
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

describe('schedule replies', () => {
  const PLAN = `## Assessment
You have time in the evenings.

## Weekly Schedule

| Day | Start | End | Minutes | Focus |
| --- | --- | --- | --- | --- |
| Mon | 18:00 | 19:30 | 90 | CIS 4626: retrieval practice on attention |
| Wed | 19:00 | 20:00 | 60 | MATH 3080: problem set |

Total: 2 h 30 min across 2 sessions.

## Rationale
- Evenings match your preference.

## Risk to Watch
Tiredness after class.`

  it('shows a calendar with sessions and your classes, then the list, then the text', async () => {
    const user = userEvent.setup()
    const tue = { meeting_id: 1, profile_id: 1, course_code: 'CIS 4626', course_name: 'Deep Learning',
      meeting_day: 'Tue' as const, start_time: '12:30', end_time: '13:45' }
    mockApi({
      ...base(),
      'GET /profiles/1/meetings': { status: 200, body: [tue] },
      'POST /conversations/5/messages': { status: 201,
        body: turn('Plan my week', PLAN, { is_schedule: true, schedule_version: 1 }) },
    })
    const { container } = renderApp()
    await user.type(await screen.findByLabelText('Your message'), 'Plan my week{Enter}')

    const schedule = await screen.findByRole('region', { name: 'Weekly schedule, version 1' })
    expect(schedule).toHaveTextContent('2 h 30 min across 2 sessions')
    expect(container.querySelectorAll('.week-block-session')).toHaveLength(2)
    expect(container.querySelectorAll('.week-block-class')).toHaveLength(1)
    const rows = within(schedule).getAllByRole('row').slice(1)
    expect(rows.map((r) => r.textContent)).toEqual([
      'Mon18:00–19:3090CIS 4626: retrieval practice on attention',
      'Wed19:00–20:0060MATH 3080: problem set',
    ])
    // the model's text comes after the schedule, without the raw table
    const assessment = screen.getByText('You have time in the evenings.')
    expect(schedule.compareDocumentPosition(assessment) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    expect(screen.getByText('Tiredness after class.')).toBeInTheDocument()
    expect(screen.queryByText(/\| Day \|/)).not.toBeInTheDocument()
  })

  it('draws a plan with no Focus column: sessions labelled "Study", no Focus column in the list', async () => {
    const user = userEvent.setup()
    const plan = `## Weekly Schedule

| Day | Start | End   | Minutes |
| --- | ----- | ----- | ------- |
| Mon | 18:00 | 19:30 | 90      |
| Wed | 19:00 | 19:45 | 45      |
| Thu | 18:00 | 19:00 | 60      |

Total: 3 h 15 min across 3 sessions.

## Risk to Watch
Tiredness after class.

What do you want to work on this week?`
    mockApi({ ...base(), 'POST /conversations/5/messages': { status: 201,
      body: turn('Plan my week', plan, { is_schedule: true, schedule_version: 1 }) } })
    const { container } = renderApp()
    await user.type(await screen.findByLabelText('Your message'), 'Plan my week{Enter}')

    const schedule = await screen.findByRole('region', { name: 'Weekly schedule, version 1' })
    const blocks = container.querySelectorAll('.week-block-session')
    expect(blocks).toHaveLength(3)
    expect([...blocks].map((b) => b.querySelector('.week-block-code')?.textContent)).toEqual(['Study', 'Study', 'Study'])
    expect(within(schedule).queryByRole('columnheader', { name: 'Focus' })).not.toBeInTheDocument()
    expect(within(schedule).getAllByRole('row').slice(1).map((r) => r.textContent)).toEqual([
      'Mon18:00–19:3090', 'Wed19:00–19:4545', 'Thu18:00–19:0060',
    ])
    expect(screen.getByText('What do you want to work on this week?')).toBeInTheDocument()
  })

  it('keeps the Focus column when some sessions are known and others "Open"', async () => {
    const user = userEvent.setup()
    const plan = '## Weekly Schedule\n\n| Day | Start | End | Minutes | Focus |\n| --- | --- | --- | --- | --- |\n' +
      '| Mon | 18:00 | 19:30 | 90 | CIS 4626: midterm prep |\n| Wed | 19:00 | 19:45 | 45 | Open |\n'
    mockApi({ ...base(), 'POST /conversations/5/messages': { status: 201,
      body: turn('Plan my week', plan, { is_schedule: true, schedule_version: 1 }) } })
    const { container } = renderApp()
    await user.type(await screen.findByLabelText('Your message'), 'Plan my week{Enter}')

    const schedule = await screen.findByRole('region', { name: 'Weekly schedule, version 1' })
    expect(within(schedule).getByRole('columnheader', { name: 'Focus' })).toBeInTheDocument()
    expect([...container.querySelectorAll('.week-block-session .week-block-code')].map((b) => b.textContent))
      .toEqual(['CIS 4626', 'Study'])
  })

  it('falls back to the reply as written when its table can’t be read', async () => {
    const user = userEvent.setup()
    mockApi({ ...base(), 'POST /conversations/5/messages': { status: 201,
      body: turn('Plan my week', '## Weekly Schedule\nMonday evening, then Wednesday.', { is_schedule: true, schedule_version: 1 }) } })
    renderApp()
    await user.type(await screen.findByLabelText('Your message'), 'Plan my week{Enter}')
    expect(await screen.findByText('Monday evening, then Wednesday.')).toBeInTheDocument()
    expect(screen.queryByRole('region', { name: /Weekly schedule/ })).not.toBeInTheDocument()
  })
})

describe('course answers: citations, sources, grounding', () => {
  const sources = [
    { n: 1, document_id: 3, filename: 'lora_notes.md', page: 1, course_code: 'CIS 4626', snippet: 'LoRA freezes W0…', relevance: 0.82 },
    { n: 2, document_id: 3, filename: 'lora_notes.md', page: 1, course_code: 'CIS 4626', snippet: 'Only A and B…', relevance: 0.74 },
  ]
  const grounding = (status: 'grounded' | 'weak_retrieval' | 'uncited' | 'invalid_citations', note: string, cited: number[] = []) =>
    ({ status, note, cited, invalid_citations: [], top_relevance: 0.82, threshold: 0.64 })

  async function ask(reply: string, over: Partial<Message>) {
    const user = userEvent.setup()
    mockApi({ ...base(), 'POST /conversations/5/messages': { status: 201, body: turn('explain lora', reply, over) } })
    const result = renderApp()
    await user.type(await screen.findByLabelText('Your message'), 'explain lora{Enter}')
    return { user, ...result }
  }

  it('turns [Source N] into markers that jump to the excerpt', async () => {
    const { user, container } = await ask('LoRA freezes the weights [Source 1] and trains A and B [Source 1, Source 2].',
      { sources, grounding: grounding('grounded', 'Based on your course materials.', [1, 2]) })
    const markers = await screen.findAllByRole('button', { name: /^Source \d$/ })
    expect(markers.map((m) => m.textContent)).toEqual(['1', '1', '2'])
    expect(screen.queryByText(/\[Source/)).not.toBeInTheDocument()

    await user.click(markers[2])
    expect(container.querySelector('[data-source="2"]')).toHaveClass('source-flash')
    expect(container.querySelector('[data-source="1"]')).not.toHaveClass('source-flash')
  })

  it('lists the sources with file, page, course and relevance', async () => {
    await ask('Answer [Source 1].', { sources, grounding: grounding('grounded', 'Based on your course materials.', [1]) })
    const list = within(await screen.findByRole('group', { name: 'Sources' }))
    expect(list.getByText('Based on your course materials')).toBeInTheDocument()
    expect(list.getAllByText('lora_notes.md')).toHaveLength(2)
    expect(list.getByText('relevance 0.82')).toBeInTheDocument()
    expect(list.getByText('not cited')).toBeInTheDocument() // source 2 was given but not cited
  })

  it('marks a citation to a source that does not exist', async () => {
    await ask('As shown [Source 7].', { sources,
      grounding: { ...grounding('invalid_citations', 'This answer cites a source that does not exist.', [7]), invalid_citations: [7] } })
    expect(await screen.findByRole('button', { name: 'Source 7 (no such source)' })).toHaveClass('cite-invalid')
    expect(screen.getByRole('note')).toHaveTextContent('cites a source that does not exist')
  })

  it('shows a weak-retrieval warning above the answer', async () => {
    await ask('Your notes do not cover this.', { sources,
      grounding: grounding('weak_retrieval', 'Your uploaded materials may not cover this question well.') })
    const note = await screen.findByRole('note')
    expect(note).toHaveTextContent('may not cover this question well')
    const answer = screen.getByText('Your notes do not cover this.')
    expect(note.compareDocumentPosition(answer) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  })

  it('shows no warning on a well-grounded answer', async () => {
    await ask('Answer [Source 1].', { sources, grounding: grounding('grounded', 'Based on your course materials.', [1]) })
    await screen.findByRole('group', { name: 'Sources' })
    expect(screen.queryByRole('note')).not.toBeInTheDocument()
  })
})

describe('sources when nothing is cited', () => {
  it('collapses the list to one line', async () => {
    const user = userEvent.setup()
    const sources = [{ n: 1, document_id: 3, filename: 'lora_notes.md', page: 1, course_code: null, snippet: 'x', relevance: 0.4 }]
    mockApi({ ...base(), 'POST /conversations/5/messages': { status: 201, body: turn('syllabus?', 'I do not have your syllabus.', {
      sources, grounding: { status: 'uncited', note: 'This answer does not cite your course materials.', cited: [],
        invalid_citations: [], top_relevance: 0.4, threshold: 0.64 } }) } })
    renderApp()
    await user.type(await screen.findByLabelText('Your message'), 'syllabus?{Enter}')
    const sourcesBox = await screen.findByRole('group', { name: 'Sources' })
    expect(sourcesBox).not.toHaveAttribute('open')
    expect(sourcesBox).toHaveTextContent('1 excerpt was given to the assistant; none were cited')
  })
})

describe('how this answer was made', () => {
  const question = () => [
    message({ content: 'why is lora cheap?', route: 'course_question', router: 'langchain',
      search_query: 'LoRA low-rank adaptation parameter cost', prompt: 'Question: why is lora cheap?\n\nExcerpts: ...' }),
    message({ role: 'assistant', content: 'Because the update is low rank [Source 1].', model: 'gemini-2.5-flash',
      input_tokens: 1200, output_tokens: 300, thinking_tokens: 500,
      grounding: { status: 'grounded', note: '', cited: [1], invalid_citations: [], top_relevance: 0.81, threshold: 0.64 },
      sources: [{ n: 1, document_id: 3, filename: 'lora_notes.md', course_code: 'CIS 4626', page: null,
        relevance: 0.81, snippet: 'LoRA freezes the weights.' }] }),
  ]

  it('traces routing, retrieval, the prompt sent and the tokens used', async () => {
    const user = userEvent.setup()
    mockApi(base(question()))
    renderApp()
    await user.click(await screen.findByText('How this answer was made'))
    const trace = document.querySelector('.trace') as HTMLElement
    expect(trace).toHaveTextContent('Course question, decided by LangChain router')
    expect(trace).toHaveTextContent('Searched your materials for LoRA low-rank adaptation parameter cost')
    expect(trace).toHaveTextContent('rewritten from your message by the router')
    expect(trace).toHaveTextContent('1 excerpt given to the model, best relevance 0.81')
    expect(trace).toHaveTextContent('gemini-2.5-flash')
    expect(trace).toHaveTextContent('grounded: cites only real sources')

    const tokens = within(trace).getByRole('table', { name: 'Tokens' })
    expect(within(tokens).getByRole('row', { name: 'Thinking 500' })).toBeInTheDocument()
    expect(within(tokens).getByRole('row', { name: 'Total 2,000' })).toBeInTheDocument()

    await user.click(within(trace).getByText(/^User prompt/))
    expect(within(trace).getByText(/Excerpts: \.\.\./)).toBeVisible()
  })

  it('fetches the system prompt only when it is opened', async () => {
    const user = userEvent.setup()
    const { calls } = mockApi({
      ...base(question()),
      'GET /profiles/1/system-prompt?route=course_question': { status: 200,
        body: { route: 'course_question', template: 'tutor.md', prompt: 'You are a patient tutor for a data science major.' } },
    })
    renderApp()
    await user.click(await screen.findByText('How this answer was made'))
    const key = 'GET /profiles/1/system-prompt?route=course_question'
    expect(calls.some((c) => c.key === key)).toBe(false)

    await user.click(screen.getByText(/^System prompt/))
    expect(await screen.findByText('You are a patient tutor for a data science major.')).toBeInTheDocument()
    expect(screen.getByText(/^System prompt/)).toHaveTextContent('tutor.md')
    expect(screen.getByText(/rebuilt for every message/)).toBeInTheDocument()
    expect(calls.filter((c) => c.key === key)).toHaveLength(1)
  })

  it('omits retrieval for routes that do not search, and says when the query was not rewritten', async () => {
    const user = userEvent.setup()
    mockApi(base([
      message({ content: 'how should I study?', route: 'study_advice', router: 'keyword', prompt: 'how should I study?' }),
      message({ role: 'assistant', content: 'Space it out.' }),
    ]))
    renderApp()
    await user.click(await screen.findByText('How this answer was made'))
    const trace = document.querySelector('.trace') as HTMLElement
    expect(trace).toHaveTextContent('Study advice, decided by keyword rules (no AI call)')
    expect(trace).not.toHaveTextContent('Retrieval')
    expect(within(trace).getByRole('row', { name: 'Total –' })).toBeInTheDocument()
  })
})
