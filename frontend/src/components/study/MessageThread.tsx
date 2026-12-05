import { lazy, Suspense, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import type { Message } from '../../api/types'
import { formatWhen } from '../../lib/format'
import { splitWhatChanged } from '../../lib/reply'
import { parseScheduleReply } from '../../lib/schedule'
import { Inspector } from './Inspector'
import type { Citations } from './Markdown'
import { ScheduleView, type ScheduleContext } from './ScheduleView'
import { GroundingNote, SourcesList } from './Sources'

// The Markdown + KaTeX code is large, so it is loaded the first time a reply is shown,
// not with the rest of the app: the login and profile pages stay light.
const Markdown = lazy(() => import('./Markdown').then((m) => ({ default: m.Markdown })))

/** While the renderer loads (a moment, once), show the text as-is. */
function Rendered({ children, citations }: { children: string; citations?: Citations }) {
  return (
    <Suspense fallback={<div className="md md-loading">{children}</div>}>
      <Markdown citations={citations}>{children}</Markdown>
    </Suspense>
  )
}

/** A message that has been typed and sent, but has no saved reply yet. */
export interface PendingTurn {
  text: string
  status: 'sending' | 'failed'
  error?: string
}

interface Props {
  messages: Message[]
  pending: PendingTurn | null
  scheduleContext: ScheduleContext
  onRetry: () => void
  onEdit: () => void
}

/** The conversation as a transcript, oldest first, plus the turn being sent. */
export function MessageThread({ messages, pending, scheduleContext, onRetry, onEdit }: Props) {
  if (!messages.length && !pending) {
    return (
      <p className="thread-empty muted">
        No messages yet. Ask for a study plan, or ask about something from your courses.
      </p>
    )
  }
  return (
    <ol className="thread" aria-label="Messages">
      {messages.map((m, i) => (
        <li key={m.message_id} className={`message message-${m.role}`}>
          <MessageMeta author={m.role === 'user' ? 'You' : 'Study Bot'} at={m.created_at}>
            {m.schedule_version !== null && <span className="tag">Schedule v{m.schedule_version}</span>}
          </MessageMeta>
          {m.role === 'user' ? (
            <div className="message-body">{m.content}</div>
          ) : (
            <>
              <AssistantBody message={m} scheduleContext={scheduleContext} />
              <Inspector request={messages[i - 1]?.role === 'user' ? messages[i - 1] : undefined} reply={m} />
            </>
          )}
        </li>
      ))}
      {pending && (
        <>
          <li className="message message-user message-pending">
            <MessageMeta author="You" />
            <div className="message-body">{pending.text}</div>
          </li>
          <li className="message message-assistant" aria-live="polite">
            <MessageMeta author="Study Bot" />
            {pending.status === 'sending' ? (
              <Thinking />
            ) : (
              <div className="send-error" role="alert">
                <p>{pending.error ?? 'The message could not be sent.'}</p>
                <p className="muted">Nothing was saved. You can try again, or edit the message first.</p>
                <div className="form-actions">
                  <button className="button button-primary" onClick={onRetry}>
                    Try again
                  </button>
                  <button className="button" onClick={onEdit}>
                    Edit message
                  </button>
                </div>
              </div>
            )}
          </li>
        </>
      )}
    </ol>
  )
}

function MessageMeta({ author, at, children }: { author: string; at?: string; children?: ReactNode }) {
  return (
    <div className="message-meta">
      <span className="message-author">{author}</span>
      {at && <time dateTime={at}>{formatWhen(at)}</time>}
      {children}
    </div>
  )
}

/**
 * Replies are Markdown. A schedule reply is laid out as: what changed (refinements),
 * the schedule as a calendar and session list, then the model's text (Assessment,
 * Rationale, Risk to Watch). If its table can't be read, it is shown as written.
 */
function AssistantBody({ message, scheduleContext }: { message: Message; scheduleContext: ScheduleContext }) {
  const { changes, body } = splitWhatChanged(message.content)
  const schedule = message.is_schedule ? parseScheduleReply(body) : null
  const sourcesBox = useRef<HTMLDivElement>(null)
  const [highlighted, setHighlighted] = useState<number | null>(null)

  // Clicking [Source N] scrolls to that excerpt and highlights it briefly.
  const citations = useMemo<Citations>(
    () => ({
      valid: message.sources.map((s) => s.n),
      onCite: (n) => {
        sourcesBox.current
          ?.querySelector(`[data-source="${n}"]`)
          ?.scrollIntoView?.({ block: 'nearest', behavior: 'smooth' })
        setHighlighted(n)
      },
    }),
    [message.sources],
  )
  useEffect(() => {
    if (highlighted === null) return
    const t = setTimeout(() => setHighlighted(null), 1800)
    return () => clearTimeout(t)
  }, [highlighted])

  return (
    <div className="message-body message-body-md">
      {message.grounding && <GroundingNote grounding={message.grounding} />}
      {changes && (
        <div className="what-changed">
          <span className="what-changed-label">What changed</span>
          <Rendered>{changes}</Rendered>
        </div>
      )}
      {schedule ? (
        <>
          <ScheduleView
            sessions={schedule.sessions}
            total={schedule.total}
            version={message.schedule_version}
            context={scheduleContext}
          />
          <Rendered citations={citations}>{schedule.text}</Rendered>
        </>
      ) : (
        <Rendered citations={citations}>{body}</Rendered>
      )}
      {message.sources.length > 0 && (
        <div ref={sourcesBox}>
          <SourcesList sources={message.sources} grounding={message.grounding} highlighted={highlighted} />
        </div>
      )}
    </div>
  )
}

/** Replies take several seconds (the model reasons first), so show that it's working. */
function Thinking() {
  const [seconds, setSeconds] = useState(0)
  useEffect(() => {
    const started = Date.now()
    const timer = setInterval(() => setSeconds(Math.floor((Date.now() - started) / 1000)), 1000)
    return () => clearInterval(timer)
  }, [])
  return (
    <div className="thinking" role="status">
      <span>
        Thinking… <span className="num muted">{seconds} s</span>
      </span>
      <span className="thinking-line" aria-hidden="true" />
    </div>
  )
}
