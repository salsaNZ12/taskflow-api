import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { json, makeProject, makeTask, mockApi, renderAt } from '../test/helpers'
import { ProjectPage } from './ProjectPage'

afterEach(() => vi.unstubAllGlobals())

const open = (role: 'admin' | 'member' | 'viewer') =>
  renderAt(<ProjectPage />, '/projects/p1', role, '/projects/:projectId')

describe('ProjectPage', () => {
  it('shows the project with its tasks', async () => {
    mockApi({
      'GET /api/projects/p1/tasks': () => json({ items: [makeTask({ title: 'Alpha' })], next_cursor: null }),
      'GET /api/projects/p1': () => json(makeProject({ name: 'Website', description: 'The new site' })),
    })
    open('admin')

    expect(await screen.findByRole('heading', { name: /Website/ })).toBeInTheDocument()
    expect(screen.getByText('The new site')).toBeInTheDocument()
    expect(await screen.findByText('Alpha')).toBeInTheDocument()
  })

  it('answers "not found" for another tenant\'s or missing project', async () => {
    mockApi({ 'GET /api/projects/p1': () => json({ detail: 'Project not found' }, 404) })
    open('admin')
    expect(await screen.findByRole('alert')).toHaveTextContent('Project not found.')
  })

  it('makes an archived project read-only and lets an admin unarchive it', async () => {
    let archived = true
    const { calls } = mockApi({
      'GET /api/projects/p1/tasks': () => json({ items: [makeTask({ title: 'Alpha' })], next_cursor: null }),
      'PATCH /api/projects/p1': () => {
        archived = false
        return json(makeProject({ is_archived: archived }))
      },
      'GET /api/projects/p1': () => json(makeProject({ is_archived: archived })),
    })
    open('admin')

    expect(await screen.findByText('Archived projects are read-only.')).toBeInTheDocument()
    expect(screen.queryByRole('form', { name: 'New task' })).not.toBeInTheDocument()

    await userEvent.click(screen.getByRole('button', { name: 'Unarchive' }))

    expect(await screen.findByRole('form', { name: 'New task' })).toBeInTheDocument()
    const patch = calls.find((c) => c.key === 'PATCH /api/projects/p1')!
    expect(JSON.parse(patch.init.body as string)).toEqual({ is_archived: false })
  })

  it('shows no write controls to a viewer', async () => {
    mockApi({
      'GET /api/projects/p1/tasks': () => json({ items: [makeTask({ title: 'Alpha' })], next_cursor: null }),
      'GET /api/projects/p1': () => json(makeProject()),
    })
    open('viewer')

    expect(await screen.findByText('Alpha')).toBeInTheDocument()
    expect(screen.queryByRole('button')).not.toBeInTheDocument()
    expect(screen.queryByRole('form', { name: 'New task' })).not.toBeInTheDocument()
  })
})
