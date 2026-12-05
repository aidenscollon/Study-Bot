import { createContext } from 'react'
import type { Profile, ProfileCreate } from '../api/types'

export type AuthState =
  | { status: 'loading' }                              // checking a saved token
  | { status: 'anonymous'; notice: string | null }     // show the login screen
  | { status: 'authenticated'; profile: Profile }

export interface AuthContextValue {
  state: AuthState
  login: (username: string, password: string) => Promise<void>
  /** Create the account, then log in with it. */
  signUp: (data: ProfileCreate) => Promise<void>
  logout: () => Promise<void>
  /** Replace the stored profile after it is edited (step 3). */
  setProfile: (profile: Profile) => void
}

export const AuthContext = createContext<AuthContextValue | null>(null)
