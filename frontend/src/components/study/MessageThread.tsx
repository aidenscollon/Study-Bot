import type { Message } from '../../api/types'
import { formatWhen } from '../../lib/format'

/**
 * The conversation so far, oldest first. Plain text for now; step 5 renders replies
 * as Markdown (headings, tables) and adds the request box.
 */
export function MessageThread({ messages }: { messages: Message[] }) {
  if (!messages.length) {
    return (
      <p className="thread-empty muted">
        No messages yet. Ask for a study plan, or ask about something from your courses.
      </p>
    )
  }
  return (
    <ol className="thread">
      {messages.map((m) => (
        <li key={m.message_id} className={`message message-${m.role}`}>
          <div className="message-meta">
            <span className="message-author">{m.role === 'user' ? 'You' : 'Study Bot'}</span>
            <time dateTime={m.created_at}>{formatWhen(m.created_at)}</time>
            {m.schedule_version !== null && <span className="tag">Schedule v{m.schedule_version}</span>}
          </div>
          <div className="message-body">{m.content}</div>
        </li>
      ))}
    </ol>
  )
}
