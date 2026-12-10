import { useEffect, useState, type FormEvent } from 'react'
import { ApiError } from '../api/client'
import { createTask, deleteTask, getTask, listTasks, updateTaskStatus } from '../api/tasks'
import type { Task, TaskPriority, TaskStatus } from '../api/types'

const COLUMNS: { status: TaskStatus; label: string }[] = [
  { status: 'todo', label: 'To do' },
  { status: 'in_progress', label: 'In progress' },
  { status: 'done', label: 'Done' },
]

const PRIORITIES: TaskPriority[] = ['low', 'medium', 'high']

function errorText(error: unknown): string {
  return error instanceof ApiError ? error.message : 'Something went wrong. Please try again.'
}

// The API answers 409 both for a stale version and for an archived project.
function isVersionConflict(error: unknown): boolean {
  return error instanceof ApiError && error.status === 409 && /modified/i.test(error.message)
}

interface Props {
  projectId: string
  canWrite: boolean
}

export function TaskBoard({ projectId, canWrite }: Props) {
  const [tasks, setTasks] = useState<Task[]>([])
  const [hasMore, setHasMore] = useState(false)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [busyId, setBusyId] = useState<string | null>(null)

  const [title, setTitle] = useState('')
  const [priority, setPriority] = useState<TaskPriority>('medium')
  const [adding, setAdding] = useState(false)

  useEffect(() => {
    let active = true
    listTasks(projectId)
      .then((page) => {
        if (!active) return
        setTasks(page.items)
        setHasMore(page.next_cursor !== null)
      })
      .catch((err: unknown) => active && setError(errorText(err)))
      .finally(() => active && setLoading(false))
    return () => {
      active = false
    }
  }, [projectId])

  function replace(updated: Task) {
    setTasks((current) => current.map((t) => (t.id === updated.id ? updated : t)))
  }

  async function add(event: FormEvent) {
    event.preventDefault()
    setAdding(true)
    setError(null)
    setNotice(null)
    try {
      const created = await createTask(projectId, title, priority)
      setTasks((current) => [...current, created])
      setTitle('')
    } catch (err) {
      setError(errorText(err))
    } finally {
      setAdding(false)
    }
  }

  async function move(task: Task, status: TaskStatus) {
    setBusyId(task.id)
    setError(null)
    setNotice(null)
    try {
      replace(await updateTaskStatus(task, status))
    } catch (err) {
      if (isVersionConflict(err)) {
        // Someone else saved first. Show their version instead of silently overwriting it.
        try {
          replace(await getTask(task.id))
          setNotice(
            `"${task.title}" was changed by someone else at the same time, so your move was not saved. The latest version is shown.`,
          )
        } catch (reloadError) {
          setError(errorText(reloadError))
        }
      } else {
        setError(errorText(err))
      }
    } finally {
      setBusyId(null)
    }
  }

  async function remove(task: Task) {
    if (!window.confirm(`Delete "${task.title}"?`)) return
    setBusyId(task.id)
    setError(null)
    setNotice(null)
    try {
      await deleteTask(task.id)
      setTasks((current) => current.filter((t) => t.id !== task.id))
    } catch (err) {
      setError(errorText(err))
    } finally {
      setBusyId(null)
    }
  }

  return (
    <section aria-label="Tasks">
      {canWrite && (
        <form className="panel row" onSubmit={add} aria-label="New task">
          <label className="grow">
            Task title
            <input value={title} onChange={(e) => setTitle(e.target.value)} maxLength={200} required />
          </label>
          <label>
            Priority
            <select value={priority} onChange={(e) => setPriority(e.target.value as TaskPriority)}>
              {PRIORITIES.map((p) => (
                <option key={p} value={p}>
                  {p}
                </option>
              ))}
            </select>
          </label>
          <button type="submit" disabled={adding}>
            {adding ? 'Adding…' : 'Add task'}
          </button>
        </form>
      )}

      {notice && (
        <p role="status" className="notice">
          {notice}
        </p>
      )}
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
      {loading && <p>Loading tasks…</p>}
      {hasMore && (
        <p className="muted">Showing the first {tasks.length} tasks. Pagination in the board is not built yet.</p>
      )}

      {!loading && (
        <div className="board">
          {COLUMNS.map((column, index) => {
            const items = tasks.filter((t) => t.status === column.status)
            const previous = COLUMNS[index - 1]
            const next = COLUMNS[index + 1]
            return (
              <section key={column.status} className="column" aria-label={column.label}>
                <h3>
                  {column.label} <span className="count">{items.length}</span>
                </h3>
                {items.length === 0 && <p className="muted">Nothing here.</p>}
                {items.map((task) => (
                  <article key={task.id} className="task">
                    <p className="task-title">{task.title}</p>
                    <span className={`badge priority-${task.priority}`}>{task.priority}</span>
                    {canWrite && (
                      <div className="actions">
                        {previous && (
                          <button
                            type="button"
                            className="secondary"
                            disabled={busyId === task.id}
                            onClick={() => void move(task, previous.status)}
                            aria-label={`Move "${task.title}" to ${previous.label}`}
                          >
                            ← {previous.label}
                          </button>
                        )}
                        {next && (
                          <button
                            type="button"
                            className="secondary"
                            disabled={busyId === task.id}
                            onClick={() => void move(task, next.status)}
                            aria-label={`Move "${task.title}" to ${next.label}`}
                          >
                            {next.label} →
                          </button>
                        )}
                        <button
                          type="button"
                          className="danger"
                          disabled={busyId === task.id}
                          onClick={() => void remove(task)}
                          aria-label={`Delete "${task.title}"`}
                        >
                          Delete
                        </button>
                      </div>
                    )}
                  </article>
                ))}
              </section>
            )
          })}
        </div>
      )}
    </section>
  )
}
