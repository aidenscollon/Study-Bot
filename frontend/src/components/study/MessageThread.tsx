import { lazy, Suspense, useEffect, useState, type ReactNode } from 'react'
import type { Message } from '../../api/types'
import { formatWhen } from '../../lib/format'
import { splitWhatChanged } from '../../lib/reply'
import { parseScheduleReply } from '../../lib/schedule'
import { ScheduleView, type ScheduleContext } from './ScheduleView'

// The Markdown + KaTeX code is large, so it is loaded the first time a reply is shown,
// not with the rest of the app: the login and profile pages stay light.
const Markdown = lazy(() => import('./Markdown').then((m) => ({ default: m.Markdown })))

/** While the renderer loads (a moment, once), show the text as-is. */
function Rendered({ children }: { children: string }) {
  return (
    <Suspense fallback={<div className="md md-loading">{children}</div>}>
      <Markdown>{children}</Markdown>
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
      {messages.map((m) => (
        <li key={m.message_id} className={`message message-${m.role}`}>
          <MessageMeta author={m.role === 'user' ? 'You' : 'Study Bot'} at={m.created_at}>
            {m.schedule_version !== null && <span className="tag">Schedule v{m.schedule_version}</span>}
          </MessageMeta>
          {m.role === 'user' ? (
            <div className="message-body">{m.content}</div>
          ) : (
            <AssistantBody message={m} scheduleContext={scheduleContext} />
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
  return (
    <div className="message-body message-body-md">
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
          <Rendered>{schedule.text}</Rendered>
        </>
      ) : (
        <Rendered>{body}</Rendered>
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
