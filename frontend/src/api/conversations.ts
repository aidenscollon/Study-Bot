// Conversation calls (backend/conversations.py). Messages are sent in step 5.
import { request } from './client'
import type { Conversation, ConversationDetail } from './types'

/** Most recently active first. */
export function listConversations(profileId: number): Promise<Conversation[]> {
  return request<Conversation[]>(`/profiles/${profileId}/conversations`)
}

/** Untitled unless a title is given; the backend names it after the first message. */
export function createConversation(profileId: number, title?: string): Promise<Conversation> {
  return request<Conversation>(`/profiles/${profileId}/conversations`, { json: title ? { title } : {} })
}

export function getConversation(conversationId: number): Promise<ConversationDetail> {
  return request<ConversationDetail>(`/conversations/${conversationId}`)
}

export function renameConversation(conversationId: number, title: string): Promise<Conversation> {
  return request<Conversation>(`/conversations/${conversationId}`, { method: 'PATCH', json: { title } })
}

export function deleteConversation(conversationId: number): Promise<void> {
  return request<void>(`/conversations/${conversationId}`, { method: 'DELETE' })
}
