import { jsonBody, request } from './client'
import type { Page, Project } from './types'

export function listProjects(includeArchived: boolean, cursor?: string): Promise<Page<Project>> {
  const params = new URLSearchParams()
  if (includeArchived) params.set('include_archived', 'true')
  if (cursor) params.set('cursor', cursor)
  const query = params.toString()
  return request<Page<Project>>(`/projects${query ? `?${query}` : ''}`, { auth: true })
}

export function getProject(id: string): Promise<Project> {
  return request<Project>(`/projects/${id}`, { auth: true })
}

export function createProject(name: string, description: string): Promise<Project> {
  return request<Project>('/projects', {
    ...jsonBody({ name, description: description.trim() || null }),
    auth: true,
  })
}

export function setArchived(id: string, isArchived: boolean): Promise<Project> {
  return request<Project>(`/projects/${id}`, {
    ...jsonBody({ is_archived: isArchived }),
    method: 'PATCH',
    auth: true,
  })
}
