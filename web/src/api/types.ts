// Shapes returned by the API (see app/schemas in the backend).

export interface Page<T> {
  items: T[]
  next_cursor: string | null
}

export interface Project {
  id: string
  organization_id: string
  name: string
  description: string | null
  is_archived: boolean
  created_by_id: string | null
  created_at: string
  updated_at: string
}

export type TaskStatus = 'todo' | 'in_progress' | 'done'
export type TaskPriority = 'low' | 'medium' | 'high'

export interface Task {
  id: string
  project_id: string
  title: string
  description: string | null
  status: TaskStatus
  priority: TaskPriority
  due_date: string | null
  assignee_id: string | null
  created_by_id: string | null
  version: number
  created_at: string
  updated_at: string
}
