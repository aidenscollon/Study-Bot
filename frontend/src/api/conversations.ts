// Conversation calls (backend/conversations.py).
import { request } from './client'
import type { Conversation, ConversationDetail, Route, TurnResponse } from './types'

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

/**
 * Send the student's message and get the saved request plus the reply. Slow (the
 * model reasons first): often 5-20 seconds. On any error nothing is saved, so the
 * same text can simply be sent again.
 */
export function sendMessage(conversationId: number, content: string, signal?: AbortSignal): Promise<TurnResponse> {
  return request<TurnResponse>(`/conversations/${conversationId}/messages`, { json: { content }, signal })
}

export interface SystemPromptInfo {
  route: Route
  template: string // the prompts/*.md file
  prompt: string
}

/** A route's system prompt, built from the profile as it is now (not stored per message). */
export function getSystemPrompt(profileId: number, route: Route): Promise<SystemPromptInfo> {
  return request<SystemPromptInfo>(`/profiles/${profileId}/system-prompt?route=${route}`)
}
