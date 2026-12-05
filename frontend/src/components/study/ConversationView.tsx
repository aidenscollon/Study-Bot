import { useEffect, useRef, useState, type FormEvent } from 'react'
import { ApiError } from '../../api/client'
import { deleteConversation, getConversation, renameConversation } from '../../api/conversations'
import type { Conversation, ConversationDetail } from '../../api/types'
import { formatFull, UNTITLED } from '../../lib/format'
import { MessageThread } from './MessageThread'

type Load =
  | { status: 'loading' }
  | { status: 'missing' }
  | { status: 'error'; message: string }
  | { status: 'ready'; conversation: ConversationDetail }

interface Props {
  conversationId: number
  onChanged: (c: Conversation) => void
  onDeleted: (id: number) => void
}

/** One conversation: its title (rename / delete) and its messages. */
export function ConversationView({ conversationId, onChanged, onDeleted }: Props) {
  const [load, setLoad] = useState<Load>({ status: 'loading' })

  useEffect(() => {
    let cancelled = false
    getConversation(conversationId)
      .then((conversation) => !cancelled && setLoad({ status: 'ready', conversation }))
      .catch((err: Error) => {
        if (cancelled) return
        // 404 = deleted, or someone else's (the backend doesn't say which, on purpose).
        if (err instanceof ApiError && err.status === 404) setLoad({ status: 'missing' })
        else setLoad({ status: 'error', message: err.message })
      })
    return () => {
      cancelled = true
    }
  }, [conversationId])

  if (load.status === 'loading') return <p className="muted">Loading conversation…</p>
  if (load.status === 'missing') {
    return (
      <section className="empty-state">
        <h2>Conversation not found</h2>
        <p className="muted">It may have been deleted.</p>
        <a href="#/">Back to your conversations</a>
      </section>
    )
  }
  if (load.status === 'error') {
    return (
      <p className="form-error" role="alert">
        Could not load this conversation: {load.message}
      </p>
    )
  }

  const conversation = load.conversation
  return (
    <div className="conversation">
      <ConversationHeader
        conversation={conversation}
        onRenamed={(c) => {
          setLoad({ status: 'ready', conversation: { ...conversation, ...c } })
          onChanged(c)
        }}
        onDeleted={() => onDeleted(conversation.conversation_id)}
      />
      <MessageThread messages={conversation.messages} />
    </div>
  )
}

function ConversationHeader({
  conversation,
  onRenamed,
  onDeleted,
}: {
  conversation: ConversationDetail
  onRenamed: (c: Conversation) => void
  onDeleted: () => void
}) {
  const [mode, setMode] = useState<'view' | 'rename' | 'confirm-delete'>('view')
  const [title, setTitle] = useState(conversation.title ?? '')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const input = useRef<HTMLInputElement>(null)

  useEffect(() => {
    if (mode === 'rename') input.current?.select()
  }, [mode])

  async function rename(e: FormEvent) {
    e.preventDefault()
    const next = title.trim()
    if (!next) return setError('Enter a title.')
    if (next === conversation.title) return setMode('view')
    setBusy(true)
    setError(null)
    try {
      onRenamed(await renameConversation(conversation.conversation_id, next))
      setMode('view')
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not rename the conversation.')
    } finally {
      setBusy(false)
    }
  }

  async function remove() {
    setBusy(true)
    setError(null)
    try {
      await deleteConversation(conversation.conversation_id)
      onDeleted()
    } catch (err) {
      setBusy(false)
      setError(err instanceof ApiError ? err.message : 'Could not delete the conversation.')
    }
  }

  const count = conversation.messages.length

  return (
    <header className="conversation-head">
      {mode === 'rename' ? (
        <form className="rename-form" onSubmit={rename}>
          <label htmlFor="rename-title" className="visually-hidden">
            Conversation title
          </label>
          <input
            id="rename-title"
            ref={input}
            maxLength={100}
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            onKeyDown={(e) => e.key === 'Escape' && setMode('view')}
          />
          <button className="button button-primary" type="submit" disabled={busy}>
            Save
          </button>
          <button className="button" type="button" onClick={() => setMode('view')} disabled={busy}>
            Cancel
          </button>
        </form>
      ) : (
        <div className="conversation-title-row">
          <h2 className={conversation.title ? undefined : 'muted'}>{conversation.title ?? UNTITLED}</h2>
          <div className="row-actions">
            {mode === 'confirm-delete' ? (
              <>
                <span className="muted">Delete this conversation and its messages?</span>
                <button className="button-quiet danger" onClick={() => void remove()} disabled={busy}>
                  Delete
                </button>
                <button className="button-quiet" onClick={() => setMode('view')} disabled={busy}>
                  Keep
                </button>
              </>
            ) : (
              <>
                <button
                  className="button-quiet"
                  onClick={() => {
                    setTitle(conversation.title ?? '')
                    setError(null)
                    setMode('rename')
                  }}
                >
                  Rename
                </button>
                <button className="button-quiet" onClick={() => setMode('confirm-delete')}>
                  Delete
                </button>
              </>
            )}
          </div>
        </div>
      )}
      <p className="conversation-meta muted">
        Started {formatFull(conversation.created_at)} · {count} {count === 1 ? 'message' : 'messages'}
      </p>
      {error && (
        <p className="form-error" role="alert">
          {error}
        </p>
      )}
    </header>
  )
}
