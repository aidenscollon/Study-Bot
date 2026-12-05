import { useCallback, useEffect, useState } from 'react'
import { createConversation, listConversations } from '../../api/conversations'
import { ApiError } from '../../api/client'
import type { Conversation, Profile } from '../../api/types'
import { conversationHref, navigate } from '../../hooks/useHashRoute'
import { ConversationList } from './ConversationList'
import { ConversationView } from './ConversationView'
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

  useEffect(() => {
    let cancelled = false
    listConversations(profile.profile_id)
      .then((items) => !cancelled && setList({ status: 'ready', items }))
      .catch((err: Error) => !cancelled && setList({ status: 'error', message: err.message }))
    return () => {
      cancelled = true
    }
  }, [profile.profile_id])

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
      <aside className="sidebar" aria-label="Conversations">
        <button className="button button-primary sidebar-new" onClick={() => void startNew()} disabled={creating}>
          {creating ? 'Starting…' : 'New conversation'}
        </button>
        {createError && (
          <p className="form-error" role="alert">
            {createError}
          </p>
        )}
        {list.status === 'loading' && <p className="muted sidebar-note">Loading…</p>}
        {list.status === 'error' && (
          <p className="form-error sidebar-note" role="alert">
            Could not load conversations: {list.message}
          </p>
        )}
        {list.status === 'ready' && <ConversationList items={list.items} activeId={conversationId} />}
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
