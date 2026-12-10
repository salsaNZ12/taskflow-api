// Small fetch wrapper. All calls go to /api/*, which the dev server (or a reverse proxy)
// forwards to the backend.
//
// Tokens: the access token lives only in memory. The refresh token is kept in
// sessionStorage so a page reload does not log you out, but closing the tab does.
// See docs/adr/0011-frontend.md for why this is not localStorage or a cookie (yet).

const REFRESH_KEY = 'taskflow.refresh_token'

let accessToken: string | null = null

export interface Tokens {
  access_token: string
  refresh_token: string
}

export function setTokens(tokens: Tokens | null): void {
  accessToken = tokens?.access_token ?? null
  try {
    if (tokens) sessionStorage.setItem(REFRESH_KEY, tokens.refresh_token)
    else sessionStorage.removeItem(REFRESH_KEY)
  } catch {
    // Storage can be blocked by browser settings; the user just has to log in again.
  }
}

export function getRefreshToken(): string | null {
  try {
    return sessionStorage.getItem(REFRESH_KEY)
  } catch {
    return null
  }
}

export class ApiError extends Error {
  readonly status: number

  constructor(status: number, message: string) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
}

// FastAPI answers errors as {"detail": "text"} or, for validation errors,
// {"detail": [{"msg": "..."}]}. Turn either into one readable sentence.
function messageFrom(body: unknown, fallback: string): string {
  if (body && typeof body === 'object' && 'detail' in body) {
    const detail = (body as { detail: unknown }).detail
    if (typeof detail === 'string') return detail
    if (Array.isArray(detail)) {
      const msgs = detail
        .map((d) => (d && typeof d === 'object' && 'msg' in d ? String(d.msg) : ''))
        .filter(Boolean)
      if (msgs.length > 0) return msgs.join('; ')
    }
  }
  return fallback
}

// Called when the session cannot be renewed any more (for example the refresh token expired
// or was revoked), so the app can show the sign-in page.
let sessionExpiredHandler: (() => void) | null = null

export function onSessionExpired(handler: (() => void) | null): void {
  sessionExpiredHandler = handler
}

async function send<T>(path: string, init: RequestInit, auth: boolean): Promise<T> {
  const finalHeaders = new Headers(init.headers)
  if (auth && accessToken) finalHeaders.set('Authorization', `Bearer ${accessToken}`)

  let response: Response
  try {
    response = await fetch(`/api${path}`, { ...init, headers: finalHeaders })
  } catch {
    throw new ApiError(0, 'Cannot reach the server. Is the API running?')
  }

  if (response.status === 204) return undefined as T

  let body: unknown = null
  try {
    body = await response.json()
  } catch {
    // Non-JSON body (for example a proxy error page); fall through to the fallback message.
  }

  if (!response.ok) {
    throw new ApiError(response.status, messageFrom(body, `Request failed (${response.status})`))
  }
  return body as T
}

// Access tokens last 15 minutes. A refresh token works only once (ADR-0004), so every caller
// that needs a new pair shares one in-flight call instead of each sending the same token.
let inFlightRefresh: Promise<boolean> | null = null

export function refreshAccessToken(): Promise<boolean> {
  inFlightRefresh ??= doRefresh().finally(() => {
    inFlightRefresh = null
  })
  return inFlightRefresh
}

async function doRefresh(): Promise<boolean> {
  const refreshToken = getRefreshToken()
  if (!refreshToken) return false
  try {
    const tokens = await send<Tokens>('/auth/refresh', jsonBody({ refresh_token: refreshToken }), false)
    setTokens(tokens)
    return true
  } catch (error) {
    // A network failure or a server error says nothing about the token: keep it and try later.
    const transient = error instanceof ApiError && (error.status === 0 || error.status >= 500)
    if (!transient) setTokens(null)
    return false
  }
}

export async function request<T>(
  path: string,
  init: RequestInit & { auth?: boolean } = {},
): Promise<T> {
  const { auth = false, ...rest } = init
  try {
    return await send<T>(path, rest, auth)
  } catch (error) {
    if (!auth || !(error instanceof ApiError) || error.status !== 401) throw error
    // The access token probably expired: renew once and repeat the request.
    if (await refreshAccessToken()) return send<T>(path, rest, auth)
    sessionExpiredHandler?.()
    throw error
  }
}

export function jsonBody(data: unknown): RequestInit {
  return {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data),
  }
}
