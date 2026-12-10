# Changelog

Grouped by project phase. No versions have been tagged or released yet; the package version
is `0.1.0`.

## Unreleased

### Added
- Architecture diagrams, operations runbook and this changelog.
- JSON logs with a correlation id per request, returned as `X-Request-ID` (ADR-0009).
- Prometheus metrics on `/metrics`, disabled outside local unless a token is set (ADR-0010).
- k6 load test of the task workflow (`loadtest/`).
- Service level objectives with one measured run (`docs/slo.md`).
- Web UI in `web/` (React, TypeScript, Vite): sign in, register, projects, and a task board
  with add, move and delete. Conflicting edits are shown, not overwritten (ADR-0011). The audit
  log screen is not built yet.
- The web UI runs with `docker compose up` (nginx serves the build and forwards `/api/*` to the
  API) on http://localhost:8080. Local demo only; not deployed to AWS.
- CI workflow for the web UI: type check, lint, tests, build and a dependency audit; Dependabot
  also watches `web/`.

### Fixed
- Two simultaneous requests with the same refresh token could both succeed, bypassing reuse
  detection.

### Changed
- ADR-0002 now states that deployment is manual and that there is no NAT gateway.
- The package description no longer says "Production-grade".

## Phase 3: AWS deployment (2026-12-08 to 2026-12-09)

### Added
- Terraform for ECS Fargate, RDS, ECR, load balancer and Secrets Manager (ADR-0008).
- Deployed on 2026-12-09, verified, then destroyed.

## Phase 2: hardening (2026-12-07)

### Added
- Rate limiting on authentication endpoints and password change (ADR-0006).
- Member management, password change and audit log API (ADR-0007).
- CodeQL, Dependabot and branch protection.

## Phase 1: core API (2026-12-07)

### Added
- Multi-tenant schema with Alembic migrations (ADR-0003).
- Registration, login, JWT access tokens and rotating refresh tokens (ADR-0004).
- Role-based access, project and task CRUD, optimistic locking, audit log (ADR-0005).
- Integration tests on a real PostgreSQL.

## Phase 0: foundation (2026-12-06)

### Added
- Repository, tooling, CI skeleton and first ADRs (ADR-0001, ADR-0002).
