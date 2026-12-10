import { createContext, useContext } from 'react'
import type { User } from './api/auth'

export const SessionContext = createContext<User | null>(null)

export function useUser(): User {
  const user = useContext(SessionContext)
  if (!user) throw new Error('useUser must be used inside a signed-in session')
  return user
}
