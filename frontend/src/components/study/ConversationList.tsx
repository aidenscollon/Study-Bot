import type { Conversation } from '../../api/types'
import { conversationHref } from '../../hooks/useHashRoute'
import { formatWhen, UNTITLED } from '../../lib/format'

/** Plain links, most recent first; the open conversation is marked with aria-current. */
export function ConversationList({ items, activeId }: { items: Conversation[]; activeId: number | null }) {
  if (!items.length) {
    return <p className="muted sidebar-note">No conversations yet.</p>
  }
  return (
    <nav aria-label="Your conversations">
      <ul className="conv-list">
        {items.map((c) => (
          <li key={c.conversation_id}>
            <a
              className="conv-link"
              href={conversationHref(c.conversation_id)}
              aria-current={c.conversation_id === activeId ? 'page' : undefined}
            >
              <span className={`conv-title${c.title ? '' : ' muted'}`}>{c.title ?? UNTITLED}</span>
              <time className="conv-when" dateTime={c.updated_at}>
                {formatWhen(c.updated_at)}
              </time>
            </a>
          </li>
        ))}
      </ul>
    </nav>
  )
}
