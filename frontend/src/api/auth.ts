// Sign-up, login and logout calls (backend/auth.py and POST /profiles).
import { request, setToken } from './client'
import type { Profile, ProfileCreate, Token } from './types'

/** Create an account. Does not log in; call login() afterwards. */
export function signUp(data: ProfileCreate): Promise<Profile> {
  return request<Profile>('/profiles', { json: data })
}

/** Log in and store the token, so every later request is authenticated. */
export async function login(username: string, password: string): Promise<Token> {
  const token = await request<Token>('/auth/login', { form: { username, password } })
  setToken(token.access_token)
  return token
}

/** The logged-in student's profile. Rejects with ApiError(401) if the token is invalid. */
export function fetchMe(): Promise<Profile> {
  return request<Profile>('/auth/me')
}

/** Revoke the token on the server (best effort) and forget it locally. */
export async function logout(): Promise<void> {
  try {
    await request('/auth/logout', { method: 'POST' })
  } catch {
    // Already expired, or the server is down: either way, forget the token.
  } finally {
    setToken(null)
  }
}
