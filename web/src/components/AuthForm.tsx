import { useState, type FormEvent } from 'react'
import { ApiError } from '../api/client'
import { login, register, type User } from '../api/auth'

type Mode = 'login' | 'register'

interface Props {
  onSignedIn: (user: User) => void
}

export function AuthForm({ onSignedIn }: Props) {
  const [mode, setMode] = useState<Mode>('login')
  const [organization, setOrganization] = useState('')
  const [fullName, setFullName] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  async function submit(event: FormEvent) {
    event.preventDefault()
    setError(null)
    setBusy(true)
    try {
      if (mode === 'register') {
        await register({
          organization_name: organization,
          full_name: fullName,
          email,
          password,
        })
      }
      onSignedIn(await login(email, password))
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Something went wrong. Please try again.')
    } finally {
      setBusy(false)
    }
  }

  const registering = mode === 'register'

  return (
    <form className="card" onSubmit={submit} aria-labelledby="auth-title">
      <h1 id="auth-title">{registering ? 'Create your organization' : 'Sign in to TaskFlow'}</h1>

      {registering && (
        <>
          <label>
            Organization name
            <input
              value={organization}
              onChange={(e) => setOrganization(e.target.value)}
              minLength={2}
              maxLength={120}
              required
            />
          </label>
          <label>
            Your name
            <input
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              maxLength={120}
              autoComplete="name"
              required
            />
          </label>
        </>
      )}

      <label>
        Email
        <input
          type="email"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          autoComplete="email"
          required
        />
      </label>
      <label>
        Password
        <input
          type="password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          minLength={registering ? 10 : undefined}
          autoComplete={registering ? 'new-password' : 'current-password'}
          required
        />
        {registering && <small>At least 10 characters.</small>}
      </label>

      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}

      <button type="submit" disabled={busy}>
        {busy ? 'Please wait…' : registering ? 'Create account' : 'Sign in'}
      </button>

      <p className="switch">
        {registering ? 'Already have an account? ' : 'New here? '}
        <button
          type="button"
          className="link"
          onClick={() => {
            setMode(registering ? 'login' : 'register')
            setError(null)
          }}
        >
          {registering ? 'Sign in' : 'Create an organization'}
        </button>
      </p>
    </form>
  )
}
