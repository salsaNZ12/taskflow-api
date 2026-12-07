# ADR-0001: FastAPI + PostgreSQL + SQLAlchemy (async)

- Status: accepted
- Date: 2026-12-06

## Context
We need a task management API that is easy to test, self-documenting, and realistic for production.

## Decision
Python 3.12 with FastAPI, SQLAlchemy 2.0 (async) and PostgreSQL 16. Schema changes go through Alembic migrations.

## Alternatives considered
- Django REST Framework: batteries included, but heavier and less natural for async I/O.
- Node/NestJS: strong option, but the author's primary language is Python.
- SQLite: simpler, but hides real-world concerns (concurrency, migrations, indexing).

## Consequences
- OpenAPI/Swagger docs come for free.
- Async stack needs care in tests (pytest-asyncio, a real Postgres via Testcontainers for integration tests).
