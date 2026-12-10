import { afterEach, describe, expect, it, vi } from 'vitest'
import { ApiError, getRefreshToken, request, setTokens } from './client'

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
