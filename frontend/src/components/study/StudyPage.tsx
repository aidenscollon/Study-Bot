import { useCallback, useEffect, useState } from 'react'
import { createConversation, listConversations } from '../../api/conversations'
import { ApiError } from '../../api/client'
import type { Conversation, Profile } from '../../api/types'
import { conversationHref, navigate } from '../../hooks/useHashRoute'
import { LoadError } from '../LoadError'
import { ConversationList } from './ConversationList'
import { ConversationView } from './ConversationView'
import { preloadMarkdown } from './markdownLoader'
import { StudyHome } from './StudyHome'

type ListState = { status: 'loading' } | { status: 'error'; message: string } | { status: 'ready'; items: Conversation[] }

function byRecent(a: Conversation, b: Conversation): number {
  return b.updated_at.localeCompare(a.updated_at) || b.conversation_id - a.conversation_id
}

/** The Study page: conversation list on the left, the open conversation on the right. */
export function StudyPage({ profile, conversationId }: { profile: Profile; conversationId: number | null }) {
  const [list, setList] = useState<ListState>({ status: 'loading' })
  const [creating, setCreating] = useState(false)
  const [createError, setCreateError] = useState<string | null>(null)
  const [attempt, setAttempt] = useState(0)

  useEffect(preloadMarkdown, [])

  useEffect(() => {
    let cancelled = false
    listConversations(profile.profile_id)
      .then((items) => !cancelled && setList({ status: 'ready', items }))
      .catch((err: Error) => !cancelled && setList({ status: 'error', message: err.message }))
    return () => {
      cancelled = true
    }
  }, [profile.profile_id, attempt])

  const update = useCallback((fn: (items: Conversation[]) => Conversation[]) => {
    setList((l) => (l.status === 'ready' ? { status: 'ready', items: fn(l.items).sort(byRecent) } : l))
  }, [])

  /** A conversation changed (renamed, or a message was sent): replace it, keep the order fresh. */
  const upsert = useCallback(
    (c: Conversation) => update((items) => [c, ...items.filter((i) => i.conversation_id !== c.conversation_id)]),
    [update],
  )

  const remove = useCallback(
    (id: number) => update((items) => items.filter((i) => i.conversation_id !== id)),
    [update],
  )

  async function startNew() {
    // An untitled conversation has no messages yet (the first message titles it), so
    // open that one instead of piling up blank conversations.
    const blank = list.status === 'ready' ? list.items.find((c) => c.title === null) : undefined
    if (blank) {
      setCreateError(null)
      navigate(conversationHref(blank.conversation_id))
      focusComposer() // already open: nothing else would visibly happen
      return
    }
    setCreating(true)
    setCreateError(null)
    try {
      const created = await createConversation(profile.profile_id)
      upsert(created)
      navigate(conversationHref(created.conversation_id))
    } catch (err) {
      setCreateError(err instanceof ApiError ? err.message : 'Could not start a conversation.')
    } finally {
      setCreating(false)
    }
  }

  return (
    <div className="app-body">
      <aside className={`sidebar${conversationId === null ? '' : ' sidebar-conversation-open'}`} aria-label="Conversations">
        <div className="sidebar-actions">
          <button className="button button-primary sidebar-new" onClick={() => void startNew()} disabled={creating}>
            {creating ? 'Starting…' : 'New conversation'}
          </button>
          {/* Phones only (see CSS): the list is hidden while a conversation is open. */}
          <a className="sidebar-all" href="#/">
            All conversations{list.status === 'ready' && <span className="num muted"> ({list.items.length})</span>}
          </a>
        </div>
        {createError && (
          <p className="form-error" role="alert">
            {createError}
          </p>
        )}
        <div className="sidebar-list">
          {list.status === 'loading' && <p className="muted sidebar-note">Loading…</p>}
          {list.status === 'error' && (
            <LoadError
              what="your conversations"
              message={list.message}
              onRetry={() => {
                setList({ status: 'loading' })
                setAttempt((n) => n + 1)
              }}
            />
          )}
          {list.status === 'ready' && <ConversationList items={list.items} activeId={conversationId} />}
        </div>
      </aside>

      <main className="main main-study">
        {conversationId === null ? (
          <StudyHome profile={profile} onStart={() => void startNew()} starting={creating} />
        ) : (
          <ConversationView
            key={conversationId}
            conversationId={conversationId}
            onChanged={upsert}
            onDeleted={(id) => {
              remove(id)
              navigate('#/')
            }}
          />
        )}
      </main>
    </div>
  )
}

function focusComposer() {
  document.getElementById('composer-input')?.focus()
}
