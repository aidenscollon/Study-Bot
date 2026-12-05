import { useState } from 'react'
import { getSystemPrompt, type SystemPromptInfo } from '../../api/conversations'
import type { Message, Route, RouterName } from '../../api/types'
import { useAuth } from '../../auth/useAuth'

const ROUTE_LABELS: Record<Route, string> = {
  schedule: 'Schedule',
  course_question: 'Course question',
  study_advice: 'Study advice',
}

const ROUTE_PIPELINE: Record<Route, string> = {
  schedule: 'schedule system prompt, class times and the worked example; no retrieval',
  course_question: 'tutor system prompt and excerpts retrieved from your course materials',
  study_advice: 'study-coach system prompt; no retrieval',
}

const ROUTER_LABELS: Record<RouterName, string> = {
  langchain: 'LangChain router (an LLM call that classifies the message)',
  keyword: 'keyword rules (no AI call)',
  fallback: 'keyword rules, because the LangChain router failed',
}

const GROUNDING_LABELS: Record<string, string> = {
  grounded: 'grounded: cites only real sources, and retrieval found relevant material',
  weak_retrieval: 'weak retrieval: the best excerpt was only loosely related',
  uncited: 'uncited: excerpts were given but none were cited',
  invalid_citations: 'invalid citations: cites a source that was not given',
}

const n = (x: number | null) => (x === null ? '–' : x.toLocaleString())

/**
 * "How this answer was made": the pipeline behind one reply, step by step. For the
 * demo and the report (showing prompt construction), and for curious students.
 */
export function Inspector({ request, reply }: { request: Message | undefined; reply: Message }) {
  const route = request?.route ?? null
  const totalTokens = [reply.input_tokens, reply.output_tokens, reply.thinking_tokens].every((x) => x === null)
    ? null
    : (reply.input_tokens ?? 0) + (reply.output_tokens ?? 0) + (reply.thinking_tokens ?? 0)
  const topRelevance = reply.sources.reduce<number | null>(
    (best, s) => (s.relevance !== null && (best === null || s.relevance > best) ? s.relevance : best),
    null,
  )

  return (
    <details className="inspector">
      <summary>How this answer was made</summary>
      <ol className="trace">
        <li>
          <span className="trace-step">Routing</span>
          <div>
            {route ? (
              <>
                <strong>{ROUTE_LABELS[route]}</strong>
                {request?.router && <span className="muted">, decided by {ROUTER_LABELS[request.router]}</span>}
                <p className="muted">Uses the {ROUTE_PIPELINE[route]}.</p>
              </>
            ) : (
              <span className="muted">Not recorded.</span>
            )}
          </div>
        </li>

        {route === 'course_question' && (
          <li>
            <span className="trace-step">Retrieval</span>
            <div>
              {request?.search_query && (
                <p>
                  Searched your materials for <q>{request.search_query}</q>
                  {request.search_query.trim().toLowerCase() !== request.content.trim().toLowerCase() && (
                    <span className="muted"> (rewritten from your message by the router)</span>
                  )}
                </p>
              )}
              <p className="muted">
                {reply.sources.length
                  ? `${reply.sources.length} ${reply.sources.length === 1 ? 'excerpt' : 'excerpts'} given to the model` +
                    (topRelevance !== null ? `, best relevance ${topRelevance.toFixed(2)}` : '')
                  : 'No excerpts: nothing uploaded, or the search was unavailable.'}
              </p>
            </div>
          </li>
        )}

        <li>
          <span className="trace-step">Prompts</span>
          <div className="trace-prompts">
            {route && <SystemPromptView route={route} />}
            {request?.prompt ? (
              <details className="prompt-box">
                <summary>
                  User prompt <span className="muted">(exactly as sent, {request.prompt.length.toLocaleString()} characters)</span>
                </summary>
                <pre>{request.prompt}</pre>
              </details>
            ) : (
              <span className="muted">User prompt not recorded.</span>
            )}
          </div>
        </li>

        <li>
          <span className="trace-step">Model</span>
          <div>
            <p>{reply.model ?? <span className="muted">Not recorded.</span>}</p>
            <table className="token-table">
              <caption className="visually-hidden">Tokens</caption>
              <tbody>
                <tr><th scope="row">Input</th><td className="num">{n(reply.input_tokens)}</td></tr>
                <tr><th scope="row">Output</th><td className="num">{n(reply.output_tokens)}</td></tr>
                <tr><th scope="row">Thinking</th><td className="num">{n(reply.thinking_tokens)}</td></tr>
                <tr className="token-total"><th scope="row">Total</th><td className="num">{n(totalTokens)}</td></tr>
              </tbody>
            </table>
          </div>
        </li>

        {reply.grounding && (
          <li>
            <span className="trace-step">Checks</span>
            <p>{GROUNDING_LABELS[reply.grounding.status] ?? reply.grounding.status}</p>
          </li>
        )}
      </ol>
    </details>
  )
}

/** Fetched when opened: system prompts are rebuilt per message, not stored. */
function SystemPromptView({ route }: { route: Route }) {
  const { state } = useAuth()
  const [info, setInfo] = useState<SystemPromptInfo | null>(null)
  const [error, setError] = useState<string | null>(null)

  function load(open: boolean) {
    if (!open || info || state.status !== 'authenticated') return
    getSystemPrompt(state.profile.profile_id, route)
      .then(setInfo)
      .catch((err: Error) => setError(err.message))
  }

  return (
    <details className="prompt-box" onToggle={(e) => load((e.currentTarget as HTMLDetailsElement).open)}>
      <summary>
        System prompt <span className="muted">({info ? info.template : `${ROUTE_LABELS[route].toLowerCase()} route`})</span>
      </summary>
      {info && (
        <>
          <p className="muted prompt-note">
            Built from your profile and classes as they are now. It is rebuilt for every message, so if you
            edited your profile since, this message used the earlier values.
          </p>
          <pre>{info.prompt}</pre>
        </>
      )}
      {!info && !error && <p className="muted prompt-note">Loading…</p>}
      {error && (
        <p className="form-error prompt-note" role="alert">
          {error}
        </p>
      )}
    </details>
  )
}
