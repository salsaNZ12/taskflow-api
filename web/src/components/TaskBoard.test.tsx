import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { json, makeTask, mockApi } from '../test/helpers'
import { TaskBoard } from './TaskBoard'

afterEach(() => vi.unstubAllGlobals())

const listOf = (...items: ReturnType<typeof makeTask>[]) => () => json({ items, next_cursor: null })

describe('TaskBoard', () => {
  it('puts each task in the column of its status', async () => {
    mockApi({
      'GET /api/projects/p1/tasks': listOf(
        makeTask({ id: 'a', title: 'Alpha', status: 'todo' }),
        makeTask({ id: 'b', title: 'Beta', status: 'done' }),
      ),
    })
    render(<TaskBoard projectId="p1" canWrite />)

    const todo = await screen.findByRole('region', { name: 'To do' })
    const done = screen.getByRole('region', { name: 'Done' })
    expect(within(todo).getByText('Alpha')).toBeInTheDocument()
    expect(within(done).getByText('Beta')).toBeInTheDocument()
    expect(within(screen.getByRole('region', { name: 'In progress' })).getByText('Nothing here.')).toBeInTheDocument()
  })

  it('moves a task and sends the version it read', async () => {
    const { calls } = mockApi({
      'GET /api/projects/p1/tasks': listOf(makeTask({ title: 'Alpha', version: 3 })),
      'PATCH /api/tasks/t1': () => json(makeTask({ title: 'Alpha', status: 'in_progress', version: 4 })),
    })
    render(<TaskBoard projectId="p1" canWrite />)

    await userEvent.click(await screen.findByRole('button', { name: 'Move "Alpha" to In progress' }))

    const inProgress = screen.getByRole('region', { name: 'In progress' })
    expect(await within(inProgress).findByText('Alpha')).toBeInTheDocument()
    const patch = calls.find((c) => c.key === 'PATCH /api/tasks/t1')!
    expect(JSON.parse(patch.init.body as string)).toEqual({ version: 3, status: 'in_progress' })
  })

  it('on a stale version: does not overwrite, reloads the task and says so', async () => {
    mockApi({
      'GET /api/projects/p1/tasks': listOf(makeTask({ title: 'Alpha', version: 1 })),
      'PATCH /api/tasks/t1': () =>
        json({ detail: 'Task was modified by someone else; reload it and retry' }, 409),
      // Meanwhile someone else moved it to Done (version 2).
      'GET /api/tasks/t1': () => json(makeTask({ title: 'Alpha', status: 'done', version: 2 })),
    })
    render(<TaskBoard projectId="p1" canWrite />)

    await userEvent.click(await screen.findByRole('button', { name: 'Move "Alpha" to In progress' }))

    expect(await screen.findByRole('status')).toHaveTextContent('was changed by someone else')
    expect(within(screen.getByRole('region', { name: 'Done' })).getByText('Alpha')).toBeInTheDocument()
    expect(within(screen.getByRole('region', { name: 'In progress' })).queryByText('Alpha')).not.toBeInTheDocument()
  })

  it('shows other errors as an alert and keeps the task where it was', async () => {
    mockApi({
      'GET /api/projects/p1/tasks': listOf(makeTask({ title: 'Alpha' })),
      'PATCH /api/tasks/t1': () => json({ detail: 'Project is archived (read-only)' }, 409),
    })
    render(<TaskBoard projectId="p1" canWrite />)

    await userEvent.click(await screen.findByRole('button', { name: 'Move "Alpha" to In progress' }))

    expect(await screen.findByRole('alert')).toHaveTextContent('Project is archived (read-only)')
    expect(within(screen.getByRole('region', { name: 'To do' })).getByText('Alpha')).toBeInTheDocument()
  })

  it('adds a task', async () => {
    const { calls } = mockApi({
      'GET /api/projects/p1/tasks': listOf(),
      'POST /api/projects/p1/tasks': () => json(makeTask({ id: 'n', title: 'Fresh', priority: 'high' }), 201),
    })
    render(<TaskBoard projectId="p1" canWrite />)

    await userEvent.type(await screen.findByLabelText('Task title'), 'Fresh')
    await userEvent.selectOptions(screen.getByLabelText('Priority'), 'high')
    await userEvent.click(screen.getByRole('button', { name: 'Add task' }))

    expect(await screen.findByText('Fresh')).toBeInTheDocument()
    const post = calls.find((c) => c.key === 'POST /api/projects/p1/tasks')!
    expect(JSON.parse(post.init.body as string)).toEqual({ title: 'Fresh', priority: 'high' })
  })

  it('deletes a task after confirmation, and not when cancelled', async () => {
    mockApi({
      'GET /api/projects/p1/tasks': listOf(makeTask({ title: 'Alpha' })),
      'DELETE /api/tasks/t1': () => new Response(null, { status: 204 }),
    })
    const confirm = vi.spyOn(window, 'confirm').mockReturnValueOnce(false).mockReturnValueOnce(true)
    render(<TaskBoard projectId="p1" canWrite />)

    const button = await screen.findByRole('button', { name: 'Delete "Alpha"' })
    await userEvent.click(button)
    expect(screen.getByText('Alpha')).toBeInTheDocument()

    await userEvent.click(button)
    await vi.waitFor(() => expect(screen.queryByText('Alpha')).not.toBeInTheDocument())
    expect(confirm).toHaveBeenCalledTimes(2)
  })

  it('is read-only without write access', async () => {
    mockApi({ 'GET /api/projects/p1/tasks': listOf(makeTask({ title: 'Alpha' })) })
    render(<TaskBoard projectId="p1" canWrite={false} />)

    expect(await screen.findByText('Alpha')).toBeInTheDocument()
    expect(screen.queryByRole('button')).not.toBeInTheDocument()
    expect(screen.queryByRole('form', { name: 'New task' })).not.toBeInTheDocument()
  })

  it('says when there are more tasks than the board shows', async () => {
    mockApi({
      'GET /api/projects/p1/tasks': () => json({ items: [makeTask()], next_cursor: 'more' }),
    })
    render(<TaskBoard projectId="p1" canWrite />)
    expect(await screen.findByText(/Showing the first 1 tasks/)).toBeInTheDocument()
  })
})
