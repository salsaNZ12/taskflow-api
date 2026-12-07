# ADR-0005: Authorization (RBAC), tenant isolation and API conventions

- Status: accepted
- Date: 2026-12-07

## Context
With authentication in place (ADR-0004), the API needs to decide who may do what, keep tenants
apart, let several people edit the same task safely, and expose lists that stay fast and
correct as data grows.

## Decision
- **RBAC with three roles**, enforced by a FastAPI dependency (`require_roles`) on each route:

  | Action | viewer | member | admin |
  |---|---|---|---|
  | Read projects and tasks | yes | yes | yes |
  | Create / edit / delete tasks | no | yes | yes |
  | Create / rename / archive projects | no | no | yes |

  The role is read from the database on every request, not from the token, so a demotion or
  deactivation applies immediately instead of when the 15-minute access token expires.
- **Tenant isolation in the service layer.** Every query is scoped by the caller's
  `organization_id` (tasks through their project). A resource of another tenant answers
  **404, not 403**, so the API never confirms that an id exists elsewhere.
- **Optimistic locking.** `PATCH /tasks/{id}` requires the `version` the client last read.
  A mismatch returns **409**. A write that slips in between our read and our commit is also
  caught by SQLAlchemy's `version_id_col` (`StaleDataError`) and mapped to the same 409.
  A PATCH that changes nothing does not bump the version or write an audit entry.
- **Audit log in the same transaction** as the change: `project.create/update`,
  `task.create/update/delete`, with a `{field: {from, to}}` diff. Either both are stored or neither.
- **Keyset (cursor) pagination**, newest first, ordered by `(created_at, id)`. The cursor is
  opaque to clients. `limit` is 1-100 (default 20).
- **Archived projects are read-only**: creating, editing or deleting their tasks returns 409.
  Tasks are soft-deleted (`deleted_at`).
- **Partial updates** use `PATCH` semantics: omitted fields are untouched, nullable fields can
  be cleared with an explicit `null`, required fields reject `null` (422).

## Alternatives considered
- Roles inside the JWT: one fewer query per request, but stale for up to 15 minutes.
- Offset pagination: simpler, but slower on deep pages and unstable when rows are inserted.
- `If-Match` / ETag header for versioning: more standard HTTP, but a body field is easier to
  use from Swagger and to test. Can be added later without breaking clients.
- PostgreSQL row-level security for tenant isolation: stronger guarantee, deferred (see ADR-0003).

## Consequences
- One extra primary-key lookup per request (the user row), already needed to reject deactivated users.
- Clients must keep the `version` and handle 409 by reloading and retrying.
- There is no endpoint yet to read the audit log, to list members or to change roles; these
  need an admin invitation flow and come later.
