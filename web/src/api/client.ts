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

export async function request<T>(
  path: string,
  init: RequestInit & { auth?: boolean } = {},
): Promise<T> {
  const { auth = false, headers, ...rest } = init
  const finalHeaders = new Headers(headers)
  if (auth && accessToken) finalHeaders.set('Authorization', `Bearer ${accessToken}`)

  let response: Response
  try {
    response = await fetch(`/api${path}`, { ...rest, headers: finalHeaders })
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

export function jsonBody(data: unknown): RequestInit {
  return {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data),
  }
}
