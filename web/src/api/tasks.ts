import { jsonBody, request } from './client'
import type { Page, Task, TaskPriority, TaskStatus } from './types'

// The API allows at most 100 per page. The board shows the first page and says so when
// there are more (see the notice in TaskBoard).
export const TASK_PAGE_SIZE = 100

export function listTasks(projectId: string): Promise<Page<Task>> {
  return request<Page<Task>>(`/projects/${projectId}/tasks?limit=${TASK_PAGE_SIZE}`, { auth: true })
}

export function getTask(id: string): Promise<Task> {
  return request<Task>(`/tasks/${id}`, { auth: true })
}

export function createTask(projectId: string, title: string, priority: TaskPriority): Promise<Task> {
  return request<Task>(`/projects/${projectId}/tasks`, {
    ...jsonBody({ title, priority }),
    auth: true,
  })
}

// Optimistic locking: send the version you read. If someone else changed the task, the API
// answers 409 instead of overwriting their work (ADR-0003).
export function updateTaskStatus(task: Task, status: TaskStatus): Promise<Task> {
  return request<Task>(`/tasks/${task.id}`, {
    ...jsonBody({ version: task.version, status }),
    method: 'PATCH',
    auth: true,
  })
}

export function deleteTask(id: string): Promise<void> {
  return request<void>(`/tasks/${id}`, { method: 'DELETE', auth: true })
}
