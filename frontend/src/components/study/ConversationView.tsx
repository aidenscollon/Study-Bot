import { useCallback, useEffect, useRef, useState, type FormEvent } from 'react'
import { ApiError } from '../../api/client'
import { deleteConversation, getConversation, renameConversation, sendMessage } from '../../api/conversations'
import { listMeetings } from '../../api/profile'
import { useAuth } from '../../auth/useAuth'
import type { Conversation, ConversationDetail } from '../../api/types'
import { formatFull, UNTITLED } from '../../lib/format'
import { LoadError } from '../LoadError'
import { Composer } from './Composer'
import { MessageThread, type PendingTurn } from './MessageThread'
import type { ScheduleContext } from './ScheduleView'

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

/** One conversation: its title (rename / delete), its messages, and the request box. */
export function ConversationView({ conversationId, onChanged, onDeleted }: Props) {
  const [load, setLoad] = useState<Load>({ status: 'loading' })
  const [draft, setDraft] = useState('')
  const [pending, setPending] = useState<PendingTurn | null>(null)
  const end = useRef<HTMLDivElement>(null)
  const inFlight = useRef<AbortController | null>(null)
  const { state: auth } = useAuth()
  const profile = auth.status === 'authenticated' ? auth.profile : null
  const [meetings, setMeetings] = useState<ScheduleContext['meetings']>([])
  const [attempt, setAttempt] = useState(0)

  // The student's classes, drawn faintly behind schedules for context. Optional: if
  // they can't be loaded, schedules are simply drawn without them.
  const profileId = profile?.profile_id
  useEffect(() => {
    if (profileId === undefined) return
    let cancelled = false
    listMeetings(profileId)
      .then((m) => !cancelled && setMeetings(m))
      .catch(() => undefined)
    return () => {
      cancelled = true
    }
  }, [profileId])
  const scheduleContext: ScheduleContext = { meetings, preferredTime: profile?.preferred_time ?? null }

  // Leaving the conversation mid-send: stop waiting. The server still finishes and
  // saves the reply, so it is there when the conversation is opened again.
  useEffect(() => () => inFlight.current?.abort(), [])

  // Keep the newest message in view.
  const messageCount = load.status === 'ready' ? load.conversation.messages.length : 0
  useEffect(() => {
    end.current?.scrollIntoView?.({ block: 'end', behavior: 'smooth' })
  }, [messageCount, pending?.status])

  const send = useCallback(
    async (text: string) => {
      if (load.status !== 'ready') return
      const conversation = load.conversation
      setPending({ text, status: 'sending' })
      setDraft('')
      const controller = new AbortController()
      inFlight.current = controller
      try {
        const turn = await sendMessage(conversation.conversation_id, text, controller.signal)
        setLoad({
          status: 'ready',
          conversation: { ...conversation, messages: [...conversation.messages, turn.user_message, turn.assistant_message] },
        })
        setPending(null)
        // The backend may have titled the conversation and moved it to the top: refresh it.
        getConversation(conversation.conversation_id)
          .then((fresh) => {
            setLoad((l) => (l.status === 'ready' ? { status: 'ready', conversation: { ...l.conversation, title: fresh.title } } : l))
            onChanged(fresh)
          })
          .catch(() => undefined)
      } catch (err) {
        if ((err as Error).name === 'AbortError') return
        setPending({
          text,
          status: 'failed',
          error: err instanceof ApiError ? err.message : 'The message could not be sent.',
        })
      } finally {
        if (inFlight.current === controller) inFlight.current = null
      }
    },
    [load, onChanged],
  )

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
  }, [conversationId, attempt])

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
      <section className="empty-state">
        <LoadError
          what="this conversation"
          message={load.message}
          onRetry={() => {
            setLoad({ status: 'loading' })
            setAttempt((n) => n + 1)
          }}
        />
      </section>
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
      <MessageThread
        messages={conversation.messages}
        pending={pending}
        scheduleContext={scheduleContext}
        onRetry={() => pending && void send(pending.text)}
        onEdit={() => {
          if (!pending) return
          setDraft(pending.text)
          setPending(null)
        }}
      />
      <div className="composer-dock">
        <Composer value={draft} onChange={setDraft} onSend={() => void send(draft.trim())} busy={pending?.status === 'sending'} />
      </div>
      {/* After the composer, not before it: scrolling this into view goes all the way down,
          so the newest message ends above the docked composer instead of behind it. */}
      <div ref={end} className="scroll-end" />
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
