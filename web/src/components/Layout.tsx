import { Link, Outlet } from 'react-router-dom'
import { useUser } from '../session'

interface Props {
  onSignOut: () => void
}

export function Layout({ onSignOut }: Props) {
  const user = useUser()
  return (
    <>
      <header className="app-header">
        <Link to="/projects" className="brand">
          TaskFlow
        </Link>
        <span className="who">
          {user.full_name} <span className="badge">{user.role}</span>
        </span>
        <button type="button" className="secondary" onClick={onSignOut}>
          Sign out
        </button>
      </header>
      <main className="page">
        <Outlet />
      </main>
    </>
  )
}
