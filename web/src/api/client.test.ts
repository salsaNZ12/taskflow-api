import { afterEach, describe, expect, it, vi } from 'vitest'
import { ApiError, getRefreshToken, onSessionExpired, request, setTokens } from './client'

function mockFetch(status: number, body: unknown) {
  const fn = vi.fn().mockResolvedValue(
    new Response(body === undefined ? null : JSON.stringify(body), {
      status,
      headers: { 'Content-Type': 'application/json' },
    }),
  )
  vi.stubGlobal('fetch', fn)
  return fn
}

afterEach(() => {
  vi.unstubAllGlobals()
  setTokens(null)
})

describe('request', () => {
  it('sends the access token only when auth is requested', async () => {
    setTokens({ access_token: 'abc', refresh_token: 'r1' })
    const fetchMock = mockFetch(200, { ok: true })

    await request('/public')
    await request('/private', { auth: true })

    const first = new Headers(fetchMock.mock.calls[0][1].headers)
    const second = new Headers(fetchMock.mock.calls[1][1].headers)
    expect(first.get('Authorization')).toBeNull()
    expect(second.get('Authorization')).toBe('Bearer abc')
  })

  it('prefixes paths with /api', async () => {
    const fetchMock = mockFetch(200, {})
    await request('/health')
    expect(fetchMock.mock.calls[0][0]).toBe('/api/health')
  })

  it('turns a string detail into the error message', async () => {
    mockFetch(401, { detail: 'Incorrect email or password' })
    await expect(request('/x')).rejects.toMatchObject({
      status: 401,
      message: 'Incorrect email or password',
    })
  })

  it('joins FastAPI validation messages', async () => {
    mockFetch(422, { detail: [{ msg: 'too short' }, { msg: 'bad email' }] })
    await expect(request('/x')).rejects.toThrow('too short; bad email')
  })

  it('falls back to a generic message when the body is not JSON', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response('<html>', { status: 502 })))
    await expect(request('/x')).rejects.toThrow('Request failed (502)')
  })

  it('reports an unreachable server as status 0', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('fail')))
    const error = await request('/x').catch((e: unknown) => e)
    expect(error).toBeInstanceOf(ApiError)
    expect((error as ApiError).status).toBe(0)
  })

  it('treats 204 as an empty success', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(null, { status: 204 })))
    await expect(request('/x')).resolves.toBeUndefined()
  })
})

describe('tokens', () => {
  it('keeps the refresh token in sessionStorage and clears it on logout', () => {
    setTokens({ access_token: 'a', refresh_token: 'r' })
    expect(getRefreshToken()).toBe('r')
    setTokens(null)
    expect(getRefreshToken()).toBeNull()
  })
})

describe('expired access token', () => {
  const ok = (body: unknown) =>
    new Response(JSON.stringify(body), { status: 200, headers: { 'Content-Type': 'application/json' } })
  const unauthorized = () =>
    new Response(JSON.stringify({ detail: 'Invalid token' }), { status: 401 })

  it('renews the tokens once and repeats the request', async () => {
    setTokens({ access_token: 'old', refresh_token: 'r1' })
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(unauthorized()) // GET /private with the expired token
      .mockResolvedValueOnce(ok({ access_token: 'new', refresh_token: 'r2' })) // /auth/refresh
      .mockResolvedValueOnce(ok({ hello: 'world' })) // GET /private again
    vi.stubGlobal('fetch', fetchMock)

    await expect(request('/private', { auth: true })).resolves.toEqual({ hello: 'world' })

    expect(fetchMock.mock.calls.map((c) => c[0])).toEqual(['/api/private', '/api/auth/refresh', '/api/private'])
    expect(new Headers(fetchMock.mock.calls[2][1].headers).get('Authorization')).toBe('Bearer new')
    expect(getRefreshToken()).toBe('r2')
  })

  it('shares one refresh between simultaneous requests', async () => {
    setTokens({ access_token: 'old', refresh_token: 'r1' })
    let refreshes = 0
    vi.stubGlobal(
      'fetch',
      vi.fn(async (url: string, init: RequestInit) => {
        if (url === '/api/auth/refresh') {
          refreshes += 1
          return ok({ access_token: 'new', refresh_token: 'r2' })
        }
        const header = new Headers(init.headers).get('Authorization')
        return header === 'Bearer new' ? ok({ ok: true }) : unauthorized()
      }),
    )

    await Promise.all([request('/a', { auth: true }), request('/b', { auth: true })])

    expect(refreshes).toBe(1)
  })

  it('signals the app when the session cannot be renewed', async () => {
    setTokens({ access_token: 'old', refresh_token: 'revoked' })
    vi.stubGlobal(
      'fetch',
      vi.fn(async (url: string) =>
        url === '/api/auth/refresh' ? new Response(JSON.stringify({ detail: 'Invalid refresh token' }), { status: 401 }) : unauthorized(),
      ),
    )
    const handler = vi.fn()
    onSessionExpired(handler)

    await expect(request('/private', { auth: true })).rejects.toMatchObject({ status: 401 })

    expect(handler).toHaveBeenCalledTimes(1)
    expect(getRefreshToken()).toBeNull()
    onSessionExpired(null)
  })

  it('keeps the session when the refresh fails only because the server is unreachable', async () => {
    setTokens({ access_token: 'old', refresh_token: 'r1' })
    vi.stubGlobal(
      'fetch',
      vi.fn(async (url: string) => {
        if (url === '/api/auth/refresh') throw new TypeError('offline')
        return unauthorized()
      }),
    )
    await expect(request('/private', { auth: true })).rejects.toMatchObject({ status: 401 })
    expect(getRefreshToken()).toBe('r1')
  })

  it('does not try to refresh a failed login', async () => {
    const fetchMock = vi.fn().mockResolvedValue(unauthorized())
    vi.stubGlobal('fetch', fetchMock)
    await expect(request('/auth/login', { method: 'POST' })).rejects.toMatchObject({ status: 401 })
    expect(fetchMock).toHaveBeenCalledTimes(1)
  })
})
