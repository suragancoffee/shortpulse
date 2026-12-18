import { createContext, type ReactNode, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import { api, tokenStore, UNAUTHORIZED_EVENT } from '../lib/api'
import type { TokenResponse, User } from '../lib/types'

export const DEMO_CREDENTIALS = { email: 'demo@shortpulse.dev', password: 'Demo1234!' } as const

interface AuthContextValue {
  user: User | null
  token: string | null
  /** True while restoring a session from localStorage on first load. */
  restoring: boolean
  login: (email: string, password: string) => Promise<void>
  register: (email: string, password: string, name: string) => Promise<void>
  logout: () => void
}

const AuthContext = createContext<AuthContextValue | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [token, setToken] = useState(tokenStore.get)
  const [user, setUser] = useState<User | null>(null)
  const [restoring, setRestoring] = useState(() => tokenStore.get() !== null)

  const logout = useCallback(() => {
    tokenStore.clear()
    setToken(null)
    setUser(null)
  }, [])

  useEffect(() => {
    if (!token || user) return
    api
      .me()
      .then(setUser)
      .catch(logout)
      .finally(() => setRestoring(false))
  }, [token, user, logout])

  useEffect(() => {
    window.addEventListener(UNAUTHORIZED_EVENT, logout)
    return () => window.removeEventListener(UNAUTHORIZED_EVENT, logout)
  }, [logout])

  const accept = useCallback((res: TokenResponse) => {
    tokenStore.set(res.access_token)
    setToken(res.access_token)
    setUser(res.user)
  }, [])

  const value = useMemo<AuthContextValue>(
    () => ({
      user,
      token,
      restoring,
      logout,
      login: async (email, password) => accept(await api.login(email, password)),
      register: async (email, password, name) => accept(await api.register(email, password, name)),
    }),
    [user, token, restoring, logout, accept],
  )
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used inside <AuthProvider>')
  return ctx
}
