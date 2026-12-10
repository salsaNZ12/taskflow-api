import { useEffect, useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { ApiError } from '../api/client'
import { createProject, listProjects } from '../api/projects'
import type { Project } from '../api/types'
import { useUser } from '../session'

function errorText(error: unknown): string {
  return error instanceof ApiError ? error.message : 'Something went wrong. Please try again.'
}

export function ProjectsPage() {
  const user = useUser()
  const [projects, setProjects] = useState<Project[]>([])
  const [nextCursor, setNextCursor] = useState<string | null>(null)
  const [includeArchived, setIncludeArchived] = useState(false)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const [name, setName] = useState('')
  const [description, setDescription] = useState('')
  const [creating, setCreating] = useState(false)
  const [createError, setCreateError] = useState<string | null>(null)

  // Bumped to reload the first page after creating a project.
  const [reloadKey, setReloadKey] = useState(0)

  useEffect(() => {
    let active = true
    listProjects(includeArchived)
      .then((page) => {
        if (!active) return
        setProjects(page.items)
        setNextCursor(page.next_cursor)
        setError(null)
      })
      .catch((err: unknown) => active && setError(errorText(err)))
      .finally(() => active && setLoading(false))
    return () => {
      active = false
    }
  }, [includeArchived, reloadKey])

  async function loadMore() {
    if (!nextCursor) return
    try {
      const page = await listProjects(includeArchived, nextCursor)
      setProjects((current) => [...current, ...page.items])
      setNextCursor(page.next_cursor)
    } catch (err) {
      setError(errorText(err))
    }
  }

  async function create(event: FormEvent) {
    event.preventDefault()
    setCreating(true)
    setCreateError(null)
    try {
      await createProject(name, description)
      setName('')
      setDescription('')
      setLoading(true)
      setReloadKey((key) => key + 1)
    } catch (err) {
      setCreateError(errorText(err))
    } finally {
      setCreating(false)
    }
  }

  return (
    <>
      <h1>Projects</h1>

      {user.role === 'admin' && (
        <form className="panel" onSubmit={create} aria-label="New project">
          <h2>New project</h2>
          <label>
            Name
            <input value={name} onChange={(e) => setName(e.target.value)} maxLength={120} required />
          </label>
          <label>
            Description (optional)
            <input value={description} onChange={(e) => setDescription(e.target.value)} />
          </label>
          {createError && (
            <p role="alert" className="error">
              {createError}
            </p>
          )}
          <button type="submit" disabled={creating}>
            {creating ? 'Creating…' : 'Create project'}
          </button>
        </form>
      )}

      <label className="check">
        <input
          type="checkbox"
          checked={includeArchived}
          onChange={(e) => {
            setLoading(true)
            setIncludeArchived(e.target.checked)
          }}
        />
        Show archived projects
      </label>

      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
      {loading && <p>Loading…</p>}

      {!loading && !error && projects.length === 0 && (
        <p className="muted">
          No projects yet.
          {user.role === 'admin' ? ' Create the first one above.' : ' An admin has to create one.'}
        </p>
      )}

      <ul className="list">
        {projects.map((project) => (
          <li key={project.id}>
            <Link to={`/projects/${project.id}`}>{project.name}</Link>
            {project.is_archived && <span className="badge">archived</span>}
            {project.description && <p className="muted">{project.description}</p>}
          </li>
        ))}
      </ul>

      {nextCursor && (
        <button type="button" className="secondary" onClick={() => void loadMore()}>
          Load more
        </button>
      )}
    </>
  )
}
