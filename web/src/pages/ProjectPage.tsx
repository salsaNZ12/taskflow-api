import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { ApiError } from '../api/client'
import { getProject, setArchived } from '../api/projects'
import type { Project } from '../api/types'
import { TaskBoard } from '../components/TaskBoard'
import { useUser } from '../session'

export function ProjectPage() {
  const { projectId = '' } = useParams()
  const user = useUser()
  const [project, setProject] = useState<Project | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)

  useEffect(() => {
    let active = true
    getProject(projectId)
      .then((loaded) => active && setProject(loaded))
      .catch((err: unknown) => {
        if (!active) return
        setError(
          err instanceof ApiError && err.status === 404
            ? 'Project not found.'
            : err instanceof ApiError
              ? err.message
              : 'Something went wrong. Please try again.',
        )
      })
    return () => {
      active = false
    }
  }, [projectId])

  async function toggleArchived() {
    if (!project) return
    setSaving(true)
    setError(null)
    try {
      setProject(await setArchived(project.id, !project.is_archived))
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Something went wrong. Please try again.')
    } finally {
      setSaving(false)
    }
  }

  if (!project) {
    return (
      <>
        <p>
          <Link to="/projects">← Projects</Link>
        </p>
        {error ? (
          <p role="alert" className="error">
            {error}
          </p>
        ) : (
          <p>Loading…</p>
        )}
      </>
    )
  }

  const canWrite = user.role !== 'viewer' && !project.is_archived

  return (
    <>
      <p>
        <Link to="/projects">← Projects</Link>
      </p>
      <div className="row between">
        <h1>
          {project.name} {project.is_archived && <span className="badge">archived</span>}
        </h1>
        {user.role === 'admin' && (
          <button type="button" className="secondary" disabled={saving} onClick={() => void toggleArchived()}>
            {project.is_archived ? 'Unarchive' : 'Archive'}
          </button>
        )}
      </div>
      {project.description && <p className="muted">{project.description}</p>}
      {project.is_archived && <p className="muted">Archived projects are read-only.</p>}
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
      <TaskBoard projectId={project.id} canWrite={canWrite} />
    </>
  )
}
