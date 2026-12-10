import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { json, makeProject, mockApi, renderAt } from '../test/helpers'
import { ProjectsPage } from './ProjectsPage'

afterEach(() => vi.unstubAllGlobals())

describe('ProjectsPage', () => {
  it('lists projects and marks archived ones', async () => {
    mockApi({
      'GET /api/projects': () =>
        json({
          items: [makeProject({ name: 'Website' }), makeProject({ id: 'p2', name: 'Old', is_archived: true })],
          next_cursor: null,
        }),
    })
    renderAt(<ProjectsPage />, '/projects')

    expect(await screen.findByRole('link', { name: 'Website' })).toHaveAttribute('href', '/projects/p1')
    expect(screen.getByRole('link', { name: 'Old' })).toBeInTheDocument()
    expect(screen.getByText('archived')).toBeInTheDocument()
  })

  it('hides the create form from members and explains the empty list', async () => {
    mockApi({ 'GET /api/projects': () => json({ items: [], next_cursor: null }) })
    renderAt(<ProjectsPage />, '/projects', 'member')

    expect(await screen.findByText(/An admin has to create one/)).toBeInTheDocument()
    expect(screen.queryByRole('form', { name: 'New project' })).not.toBeInTheDocument()
  })

  it('lets an admin create a project and then shows it', async () => {
    let created = false
    const { calls } = mockApi({
      'GET /api/projects': () =>
        json({ items: created ? [makeProject({ name: 'Launch' })] : [], next_cursor: null }),
      'POST /api/projects': () => {
        created = true
        return json(makeProject({ name: 'Launch' }), 201)
      },
    })
    renderAt(<ProjectsPage />, '/projects')

    await userEvent.type(await screen.findByLabelText('Name'), 'Launch')
    await userEvent.click(screen.getByRole('button', { name: 'Create project' }))

    expect(await screen.findByRole('link', { name: 'Launch' })).toBeInTheDocument()
    const post = calls.find((c) => c.key === 'POST /api/projects')!
    expect(JSON.parse(post.init.body as string)).toEqual({ name: 'Launch', description: null })
  })

  it('asks the API for archived projects when the box is ticked', async () => {
    const { calls } = mockApi({ 'GET /api/projects': () => json({ items: [], next_cursor: null }) })
    renderAt(<ProjectsPage />, '/projects')

    await userEvent.click(await screen.findByLabelText('Show archived projects'))

    await waitFor(() =>
      expect(calls.some((c) => c.key === 'GET /api/projects?include_archived=true')).toBe(true),
    )
  })

  it('loads the next page with the cursor', async () => {
    const { calls } = mockApi({
      'GET /api/projects?cursor=abc': () => json({ items: [makeProject({ id: 'p2', name: 'Second' })], next_cursor: null }),
      'GET /api/projects': () => json({ items: [makeProject({ name: 'First' })], next_cursor: 'abc' }),
    })
    renderAt(<ProjectsPage />, '/projects')

    await userEvent.click(await screen.findByRole('button', { name: 'Load more' }))

    expect(await screen.findByRole('link', { name: 'Second' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'First' })).toBeInTheDocument()
    expect(calls.some((c) => c.key === 'GET /api/projects?cursor=abc')).toBe(true)
    expect(screen.queryByRole('button', { name: 'Load more' })).not.toBeInTheDocument()
  })

  it('shows the error message when loading fails', async () => {
    mockApi({ 'GET /api/projects': () => json({ detail: 'Invalid cursor' }, 400) })
    renderAt(<ProjectsPage />, '/projects')
    expect(await screen.findByRole('alert')).toHaveTextContent('Invalid cursor')
  })
})
