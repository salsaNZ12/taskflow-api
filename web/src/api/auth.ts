import { getRefreshToken, jsonBody, request, setTokens, type Tokens } from './client'

export interface User {
  id: string
  organization_id: string
  email: string
  full_name: string
  role: 'admin' | 'member' | 'viewer'
  is_active: boolean
  created_at: string
}

export interface RegisterInput {
  organization_name: string
  full_name: string
  email: string
  password: string
}

export function register(input: RegisterInput): Promise<User> {
  return request<User>('/auth/register', jsonBody(input))
}

// The backend uses the OAuth2 password flow: form-encoded, with the email in "username".
export async function login(email: string, password: string): Promise<User> {
  const tokens = await request<Tokens>('/auth/login', {
    method: 'POST',
    headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
    body: new URLSearchParams({ username: email, password }),
  })
  setTokens(tokens)
  return currentUser()
}

export function currentUser(): Promise<User> {
  return request<User>('/users/me', { auth: true })
}

// Called on page load: trade the stored refresh token for a fresh pair.
// Returns null when there is no session (or it expired), never throws for that case.
//
// A refresh token works only once (the backend revokes every session if one is reused), and
// React in development mounts components twice. Sharing one in-flight call keeps the second
// mount from replaying the same token.
let inFlightRestore: Promise<User | null> | null = null

export function restoreSession(): Promise<User | null> {
  inFlightRestore ??= doRestore().finally(() => {
    inFlightRestore = null
  })
  return inFlightRestore
}

async function doRestore(): Promise<User | null> {
  const refreshToken = getRefreshToken()
  if (!refreshToken) return null
  try {
    const tokens = await request<Tokens>('/auth/refresh', jsonBody({ refresh_token: refreshToken }))
    setTokens(tokens)
    return await currentUser()
  } catch {
    setTokens(null)
    return null
  }
}

export async function logout(): Promise<void> {
  const refreshToken = getRefreshToken()
  setTokens(null)
  if (!refreshToken) return
  try {
    await request<void>('/auth/logout', jsonBody({ refresh_token: refreshToken }))
  } catch {
    // The local session is already gone; a failed revoke only means the token expires on its own.
  }
}
