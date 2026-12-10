import { render } from '@testing-library/react'
import type { ReactElement } from 'react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import type { User } from '../api/auth'
import type { Project, Task } from '../api/types'
import { SessionContext } from '../session'
import { vi } from 'vitest'

export function makeUser(role: User['role'] = 'admin'): User {
  return {
    id: 'u1',
    organization_id: 'o1',
    email: 'ada@example.com',
    full_name: 'Ada',
    role,
    is_active: true,
    created_at: '2026-12-10T00:00:00Z',
  }
}

export function makeProject(overrides: Partial<Project> = {}): Project {
  return {
    id: 'p1',
    organization_id: 'o1',
    name: 'Website',
    description: null,
    is_archived: false,
    created_by_id: 'u1',
    created_at: '2026-12-10T00:00:00Z',
    updated_at: '2026-12-10T00:00:00Z',
    ...overrides,
  }
}

export function makeTask(overrides: Partial<Task> = {}): Task {
  return {
    id: 't1',
    project_id: 'p1',
    title: 'Write docs',
    description: null,
    status: 'todo',
    priority: 'medium',
    due_date: null,
    assignee_id: null,
    created_by_id: 'u1',
    version: 1,
    created_at: '2026-12-10T00:00:00Z',
    updated_at: '2026-12-10T00:00:00Z',
    ...overrides,
  }
}

export function json(body: unknown, status = 200): Response {
  return new Response(body === undefined ? null : JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })
}

type Handler = (init: RequestInit) => Response | Promise<Response>

// Routes are keyed "METHOD /api/path"; the longest matching prefix wins.
export function mockApi(routes: Record<string, Handler>) {
  const calls: { key: string; init: RequestInit }[] = []
  const fn = vi.fn(async (url: string, init: RequestInit = {}) => {
    const key = `${init.method ?? 'GET'} ${url}`
    calls.push({ key, init })
    const match = Object.keys(routes)
      .filter((pattern) => key.startsWith(pattern))
      .sort((a, b) => b.length - a.length)[0]
    if (!match) throw new Error(`Unmocked request: ${key}`)
    return routes[match](init)
  })
  vi.stubGlobal('fetch', fn)
  return { calls, fn }
}

export function renderAt(ui: ReactElement, path: string, role: User['role'] = 'admin', route = '*') {
  return render(
    <SessionContext.Provider value={makeUser(role)}>
      <MemoryRouter initialEntries={[path]}>
        <Routes>
          <Route path={route} element={ui} />
        </Routes>
      </MemoryRouter>
    </SessionContext.Provider>,
  )
}
