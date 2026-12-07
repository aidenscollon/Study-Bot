import { useCallback, useEffect, useMemo, useState, type ReactNode } from 'react'
import * as api from '../api/auth'
import { getToken, onUnauthorized } from '../api/client'
import { RETRY_MS } from '../hooks/useBackendStatus'
import { navigate } from '../hooks/useHashRoute'
import type { Profile, ProfileCreate } from '../api/types'
import { AuthContext, type AuthState } from './context'

export const SESSION_EXPIRED = 'Your session has expired. Please log in again.'
export const ACCOUNT_DELETED = 'Your account and all of its data have been deleted.'

/**
 * Holds who is logged in. On first load, a saved token is checked with GET /auth/me,
 * so a page refresh keeps the student logged in (the project's "profile persists
 * across sessions" requirement). Any later 401 returns to the login screen.
 */
export function AuthProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<AuthState>(() =>
    getToken() ? { status: 'loading' } : { status: 'anonymous', notice: null },
  )

  useEffect(
    () => onUnauthorized(() => setState({ status: 'anonymous', notice: SESSION_EXPIRED })),
    [],
  )

  useEffect(() => {
    if (state.status !== 'loading') return
    let cancelled = false
    api
      .fetchMe()
      .then((profile) => !cancelled && setState({ status: 'authenticated', profile }))
      .catch((err: Error) => {
        // 401 is handled by onUnauthorized above. Anything else (backend down, a server
        // error) says nothing about the token, so keep it and try again rather than
        // sending the student back to the login screen.
        if (!cancelled) setState((s) => (s.status === 'loading' ? { status: 'unreachable', message: err.message } : s))
      })
    return () => {
      cancelled = true
    }
  }, [state.status])

  // While unreachable, keep checking quietly, so the app resumes once the backend is back.
  useEffect(() => {
    if (state.status !== 'unreachable') return
    const timer = setInterval(() => {
      api
        .fetchMe()
        .then((profile) => setState((s) => (s.status === 'unreachable' ? { status: 'authenticated', profile } : s)))
        .catch(() => undefined)
    }, RETRY_MS)
    return () => clearInterval(timer)
  }, [state.status])

  const retry = useCallback(() => {
    setState((s) => (s.status === 'unreachable' ? { status: 'loading' } : s))
  }, [])

  const login = useCallback(async (username: string, password: string) => {
    await api.login(username, password)
    const profile = await api.fetchMe()
    setState({ status: 'authenticated', profile })
  }, [])

  const signUp = useCallback(
    async (data: ProfileCreate) => {
      await api.signUp(data)
      await login(data.username, data.password)
    },
    [login],
  )

  const logout = useCallback(async () => {
    await api.logout()
    setState({ status: 'anonymous', notice: null })
  }, [])

  const deleteAccount = useCallback(async (profileId: number) => {
    await api.deleteAccount(profileId) // throws (and keeps the session) if the server refuses
    navigate('#/') // so the next login starts on the Study page, not this account's old view
    setState({ status: 'anonymous', notice: ACCOUNT_DELETED })
  }, [])

  const setProfile = useCallback((profile: Profile) => {
    setState({ status: 'authenticated', profile })
  }, [])

  const value = useMemo(
    () => ({ state, login, signUp, logout, deleteAccount, setProfile, retry }),
    [state, login, signUp, logout, deleteAccount, setProfile, retry],
  )
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}
