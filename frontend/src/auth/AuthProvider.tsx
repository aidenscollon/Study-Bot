import { useCallback, useEffect, useMemo, useState, type ReactNode } from 'react'
import * as api from '../api/auth'
import { getToken, onUnauthorized } from '../api/client'
import type { Profile, ProfileCreate } from '../api/types'
import { AuthContext, type AuthState } from './context'

export const SESSION_EXPIRED = 'Your session has expired. Please log in again.'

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
      .catch(() => {
        // 401 is handled by onUnauthorized above; anything else (e.g. backend down)
        // falls back to the login screen without a misleading "expired" message.
        if (!cancelled) setState((s) => (s.status === 'loading' ? { status: 'anonymous', notice: null } : s))
      })
    return () => {
      cancelled = true
    }
  }, [state.status])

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

  const setProfile = useCallback((profile: Profile) => {
    setState({ status: 'authenticated', profile })
  }, [])

  const value = useMemo(
    () => ({ state, login, signUp, logout, setProfile }),
    [state, login, signUp, logout, setProfile],
  )
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}
