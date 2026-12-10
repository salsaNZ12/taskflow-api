import { afterEach, describe, expect, it, vi } from 'vitest'
import { login, restoreSession } from './auth'
import { getRefreshToken, setTokens } from './client'

const user = {
  id: '1',
  organization_id: '2',
  email: 'a@example.com',
  full_name: 'Ada',
  role: 'admin',
  is_active: true,
  created_at: '2026-12-10T00:00:00Z',
}

const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })

afterEach(() => {
  vi.unstubAllGlobals()
  setTokens(null)
})

describe('login', () => {
  it('posts the email as "username" in a form body and then loads the user', async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(json({ access_token: 'acc', refresh_token: 'ref' }))
      .mockResolvedValueOnce(json(user))
    vi.stubGlobal('fetch', fetchMock)

    const result = await login('a@example.com', 'secret-password')

    expect(result.full_name).toBe('Ada')
    const [url, init] = fetchMock.mock.calls[0]
    expect(url).toBe('/api/auth/login')
    expect((init.body as URLSearchParams).get('username')).toBe('a@example.com')
    expect(getRefreshToken()).toBe('ref')
  })
})

describe('restoreSession', () => {
  it('returns null without calling the server when there is no stored token', async () => {
    const fetchMock = vi.fn()
    vi.stubGlobal('fetch', fetchMock)
    await expect(restoreSession()).resolves.toBeNull()
    expect(fetchMock).not.toHaveBeenCalled()
  })

  it('uses one refresh call even when called twice at once', async () => {
    setTokens({ access_token: 'old', refresh_token: 'ref-1' })
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(json({ access_token: 'new', refresh_token: 'ref-2' }))
      .mockResolvedValueOnce(json(user))
    vi.stubGlobal('fetch', fetchMock)

    const [a, b] = await Promise.all([restoreSession(), restoreSession()])

    expect(a).toEqual(user)
    expect(b).toEqual(user)
    expect(fetchMock).toHaveBeenCalledTimes(2) // one /auth/refresh + one /users/me
    expect(getRefreshToken()).toBe('ref-2')
  })

  it('clears the session when the refresh token is rejected', async () => {
    setTokens({ access_token: 'old', refresh_token: 'bad' })
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(json({ detail: 'Invalid refresh token' }, 401)))
    await expect(restoreSession()).resolves.toBeNull()
    expect(getRefreshToken()).toBeNull()
  })
})
