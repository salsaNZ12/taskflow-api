import { useEffect, useState } from 'react'
import { logout, restoreSession, type User } from './api/auth'
import { AuthForm } from './components/AuthForm'

export default function App() {
  const [user, setUser] = useState<User | null>(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    let active = true
    restoreSession().then((restored) => {
      if (!active) return
      setUser(restored)
      setLoading(false)
    })
    return () => {
      active = false
    }
  }, [])

  if (loading) return <main className="center">Loading…</main>

  if (!user) {
    return (
      <main className="center">
        <AuthForm onSignedIn={setUser} />
      </main>
    )
  }

  return (
    <main className="center">
      <section className="card">
        <h1>Signed in</h1>
        <p>
          {user.full_name} ({user.email}), role: <strong>{user.role}</strong>
        </p>
        <p>Projects and tasks come in the next steps.</p>
        <button
          type="button"
          onClick={async () => {
            await logout()
            setUser(null)
          }}
        >
          Sign out
        </button>
      </section>
    </main>
  )
}
