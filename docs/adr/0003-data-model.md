# ADR-0003: Multi-tenant data model

- Status: accepted
- Date: 2026-12-07

## Context
The API serves several organisations from one database. We need tenant isolation, safe concurrent edits, an audit trail and a schema that is easy to evolve.

## Decision
- **Tenancy:** shared database, shared schema. `users` and `projects` carry `organization_id`. A task has no tenant column of its own: its tenant is derived through `project.organization_id`, which keeps the schema normalised and avoids two sources of truth.
- **Primary keys:** UUID v4 for entities exposed through the API (not guessable or enumerable). `audit_logs` uses a `BIGINT` identity because it is append-only and internal.
- **Enums as VARCHAR + CHECK:** roles, status and priority are stored as text with a CHECK constraint, not native PostgreSQL ENUM types, because adding or renaming values in a native ENUM needs awkward migrations.
- **Integrity in the database:** foreign keys with explicit `ON DELETE` rules (CASCADE for tenant-owned data, SET NULL for user references), a unique `(organization_id, name)` on projects, lowercase-only emails, non-empty task titles.
- **Optimistic locking:** `tasks.version` is managed by SQLAlchemy (`version_id_col`); a concurrent writer gets `StaleDataError`, which the API will map to HTTP 409.
- **Soft delete for tasks:** `deleted_at` plus a partial index on `(project_id, status) WHERE deleted_at IS NULL`, so the common "live tasks of a project" query stays fast.
- **Audit log:** `audit_logs` records actor, action, entity and a JSONB diff, indexed by `(organization_id, created_at)` and `(entity_type, entity_id)`.
- **Migrations:** Alembic with a deterministic constraint naming convention. A test fails if a model changes without a migration (schema drift check), and another proves downgrade/upgrade round-trips.

## Alternatives considered
- Schema-per-tenant or database-per-tenant: stronger isolation but much more operational overhead for this scale.
- PostgreSQL row-level security: a good later hardening step; deferred to keep the first version understandable.
- Hard delete everywhere: simpler, but loses recoverability for tasks.

## Consequences
- Every query on tenant data must filter by organisation. The service layer (next step) will enforce this in one place instead of in each endpoint.
- Integration tests need a real PostgreSQL (a service container in CI, any local instance via `TEST_DATABASE_URL`).
