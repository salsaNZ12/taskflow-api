import { useEffect, useState } from 'react'
import { Link, Navigate, Route, Routes } from 'react-router-dom'
import { logout, restoreSession, type User } from './api/auth'
import { onSessionExpired } from './api/client'
import { AuthForm } from './components/AuthForm'
import { Layout } from './components/Layout'
import { ProjectPage } from './pages/ProjectPage'
import { ProjectsPage } from './pages/ProjectsPage'
import { SessionContext } from './session'

export default function App() {
  const [user, setUser] = useState<User | null>(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    let active = true
    onSessionExpired(() => setUser(null))
    restoreSession().then((restored) => {
      if (!active) return
      setUser(restored)
      setLoading(false)
    })
    return () => {
      active = false
      onSessionExpired(null)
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
    <SessionContext.Provider value={user}>
      <Routes>
        <Route
          element={
            <Layout
              onSignOut={async () => {
                await logout()
                setUser(null)
              }}
            />
          }
        >
          <Route index element={<Navigate to="/projects" replace />} />
          <Route path="projects" element={<ProjectsPage />} />
          <Route path="projects/:projectId" element={<ProjectPage />} />
          <Route
            path="*"
            element={
              <p>
                Page not found. <Link to="/projects">Go to projects</Link>
              </p>
            }
          />
        </Route>
      </Routes>
    </SessionContext.Provider>
  )
}
