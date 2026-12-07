# TaskFlow API

![CI](https://github.com/<your-username>/taskflow-api/actions/workflows/ci.yml/badge.svg)

A task management backend built to production standards: containerized, tested, scanned in CI, and deployed to AWS with Terraform.

> Status: Phase 1 complete (schema, auth, RBAC, Project/Task API, integration tests). Next: Phase 2 (security hardening, image push). See the roadmap below.

## Problem
Teams need a small, reliable API to manage projects and tasks with role-based access. This project exists to demonstrate engineering practice end to end: design decisions (ADRs), automated quality gates, security scanning, infrastructure as code and observability.

## Tech stack
- Python 3.12, FastAPI, SQLAlchemy 2 (async), PostgreSQL 16, Alembic
- Testing: pytest with an 80% coverage gate
- CI: GitHub Actions (lint, type check, tests, pip-audit, Trivy)
- Deployment: Docker, AWS ECS Fargate, RDS, Terraform (see `docs/adr/`)

## Run locally
```bash
cp .env.example .env
docker compose up --build
# API:     http://localhost:8000/health
# Swagger: http://localhost:8000/docs
```

`docker compose up` first runs the `migrate` job (Alembic), then starts the API.

## Develop
```bash
python -m venv .venv && source .venv/bin/activate
make install
make lint typecheck test
```

Database tests need a PostgreSQL. Point `TEST_DATABASE_URL` at an empty test database
(they are skipped when it is not set; CI runs them against a service container):
```bash
docker compose up -d db
export TEST_DATABASE_URL=postgresql+asyncpg://taskflow:taskflow@localhost:5432/taskflow_test
pytest
```
Create the test database once: `docker compose exec db createdb -U taskflow taskflow_test`.

## Authentication
| Method | Path | Purpose |
|---|---|---|
| POST | `/auth/register` | Create an organization and its first admin user |
| POST | `/auth/login` | OAuth2 password flow (email in `username`), returns access + refresh token |
| POST | `/auth/refresh` | Rotate the refresh token (the old one stops working) |
| POST | `/auth/logout` | Revoke a refresh token |
| GET | `/users/me` | The authenticated user (requires `Authorization: Bearer <access_token>`) |

In Swagger (`/docs`) use the **Authorize** button to log in. Design notes: [ADR-0004](docs/adr/0004-authentication.md).

## API
All routes except `/health`, `/auth/register`, `/auth/login` and `/auth/refresh` need a Bearer token.

| Method | Path | Roles | Purpose |
|---|---|---|---|
| GET | `/projects` | any | List projects (`include_archived`, `limit`, `cursor`) |
| POST | `/projects` | admin | Create a project |
| GET | `/projects/{id}` | any | Read a project |
| PATCH | `/projects/{id}` | admin | Rename, edit, archive / unarchive |
| GET | `/projects/{id}/tasks` | any | List tasks (`status`, `priority`, `assignee_id`, `limit`, `cursor`) |
| POST | `/projects/{id}/tasks` | admin, member | Create a task |
| GET | `/tasks/{id}` | any | Read a task |
| PATCH | `/tasks/{id}` | admin, member | Update a task; send the `version` you read (409 if stale) |
| DELETE | `/tasks/{id}` | admin, member | Soft-delete a task |
| GET | `/members` | admin | List members of your organization |
| POST | `/members` | admin | Create an account (email, name, role, initial password) |
| PATCH | `/members/{id}` | admin | Change role, deactivate / reactivate (not yourself) |
| POST | `/users/me/password` | any | Change your password (revokes your refresh tokens) |
| GET | `/audit-logs` | admin | Who changed what and when (`entity_type`, `entity_id`, `actor_id`, `cursor`) |

Other tenants' data answers 404. Archived projects are read-only (409). Every change writes an
audit log entry in the same transaction. Design notes: [ADR-0005](docs/adr/0005-authorization-and-api-conventions.md), [ADR-0007](docs/adr/0007-member-management.md).

## Rate limiting
`/auth/*` and `/users/me/password` allow 10 requests per minute per client and path, then answer
429 with `Retry-After`. It is on whenever `ENVIRONMENT` is not `local`/`test`. Settings:
`RATE_LIMIT_ENABLED`, `RATE_LIMIT_AUTH_REQUESTS`, `RATE_LIMIT_WINDOW_SECONDS`,
`RATE_LIMIT_TRUST_PROXY` (set to `true` only behind your own load balancer).
Design notes: [ADR-0006](docs/adr/0006-rate-limiting.md).

## Migrations
```bash
alembic upgrade head                          # apply
alembic revision --autogenerate -m "message"  # new migration after changing a model
alembic downgrade -1                          # roll back one step
```

## Roadmap
- [x] Phase 0: repo, tooling, CI skeleton, ADRs
- [x] Phase 1: schema + migrations, JWT auth, RBAC, Task/Project CRUD, audit log, integration tests on real PostgreSQL
- [ ] Phase 2: rate limiting (done), member management + audit log API (done), CodeQL + Dependabot (done), image push to ECR
- [ ] Phase 3: Terraform for ECS Fargate + RDS (staging, production), OIDC deploy
- [ ] Phase 4: structured logging, metrics, tracing, k6 load test
- [ ] Phase 5: architecture diagram, runbook, final README with real results

## Architecture decisions
See [`docs/adr/`](docs/adr/).
