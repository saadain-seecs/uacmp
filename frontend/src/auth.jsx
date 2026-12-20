import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import { api, getToken, setToken, setUnauthorizedHandler } from './lib/api'

const Ctx = createContext(null)
export const useAuth = () => useContext(Ctx)

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null)
  const [ready, setReady] = useState(!getToken())

  const signOut = useCallback(() => { setToken(null); setUser(null) }, [])
  useEffect(() => { setUnauthorizedHandler(signOut) }, [signOut])
  useEffect(() => {
    if (!getToken()) return
    api.get('/api/v1/auth/me').then(setUser).catch(() => setToken(null)).finally(() => setReady(true))
  }, [])

  const signIn = useCallback(async (email, password, remember = true) => {
    const r = await api.post('/api/v1/auth/login', { email, password, remember })
    setToken(r.access_token, remember)
    const me = await api.get('/api/v1/auth/me')
    setUser(me)
    return me
  }, [])
  const refresh = useCallback(() => api.get('/api/v1/auth/me').then(setUser), [])

  const value = useMemo(() => ({ user, ready, signIn, signOut, refresh, isAdmin: user?.role === 'administrator', isViewer: user?.role === 'viewer', isStaff: user?.role !== 'member' && !!user }), [user, ready, signIn, signOut, refresh])
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>
}
