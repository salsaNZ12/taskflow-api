import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { AuthForm } from './AuthForm'

const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })

const user = {
  id: '1',
  organization_id: '2',
  email: 'a@example.com',
  full_name: 'Ada',
  role: 'admin',
  is_active: true,
  created_at: '2026-12-10T00:00:00Z',
}

afterEach(() => vi.unstubAllGlobals())

describe('AuthForm', () => {
  it('signs in and reports the user', async () => {
    vi.stubGlobal(
      'fetch',
      vi
        .fn()
        .mockResolvedValueOnce(json({ access_token: 'a', refresh_token: 'r' }))
        .mockResolvedValueOnce(json(user)),
    )
    const onSignedIn = vi.fn()
    render(<AuthForm onSignedIn={onSignedIn} />)

    await userEvent.type(screen.getByLabelText('Email'), 'a@example.com')
    await userEvent.type(screen.getByLabelText('Password'), 'secret-password')
    await userEvent.click(screen.getByRole('button', { name: 'Sign in' }))

    await waitFor(() => expect(onSignedIn).toHaveBeenCalledWith(user))
  })

  it('shows the server message for wrong credentials', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(json({ detail: 'Incorrect email or password' }, 401)),
    )
    const onSignedIn = vi.fn()
    render(<AuthForm onSignedIn={onSignedIn} />)

    await userEvent.type(screen.getByLabelText('Email'), 'a@example.com')
    await userEvent.type(screen.getByLabelText('Password'), 'wrong-password')
    await userEvent.click(screen.getByRole('button', { name: 'Sign in' }))

    expect(await screen.findByRole('alert')).toHaveTextContent('Incorrect email or password')
    expect(onSignedIn).not.toHaveBeenCalled()
  })

  it('registers first, then signs in', async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(json(user, 201))
      .mockResolvedValueOnce(json({ access_token: 'a', refresh_token: 'r' }))
      .mockResolvedValueOnce(json(user))
    vi.stubGlobal('fetch', fetchMock)
    const onSignedIn = vi.fn()
    render(<AuthForm onSignedIn={onSignedIn} />)

    await userEvent.click(screen.getByRole('button', { name: 'Create an organization' }))
    await userEvent.type(screen.getByLabelText('Organization name'), 'Acme')
    await userEvent.type(screen.getByLabelText('Your name'), 'Ada')
    await userEvent.type(screen.getByLabelText('Email'), 'a@example.com')
    await userEvent.type(screen.getByLabelText(/^Password/), 'long-enough-password')
    await userEvent.click(screen.getByRole('button', { name: 'Create account' }))

    await waitFor(() => expect(onSignedIn).toHaveBeenCalled())
    expect(fetchMock.mock.calls[0][0]).toBe('/api/auth/register')
    expect(fetchMock.mock.calls[1][0]).toBe('/api/auth/login')
  })
})
