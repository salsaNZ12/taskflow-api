# ADR-0009: Structured logs with a correlation id

- Status: accepted
- Date: 2026-12-10

## Context
The container logs were free text, and one failing request could not be followed through them.

## Decision
- **One JSON object per line on stdout**, which ECS already ships to CloudWatch Logs.
- **Every request has an id**, returned in the `X-Request-ID` response header and added to every
  application log line written while handling it. A client-supplied id is kept only if it is at
  most 64 characters of letters, digits, `.`, `_` or `-`; otherwise a new one is generated.
- **One summary line per request** (method, path, status, duration) replaces uvicorn's access log.
  Successful `/health` checks are left out.
- **No query strings, headers or bodies** are logged, and SQLAlchemy is told to hide bound
  parameters in error messages.
- **Standard library only.**

## Alternatives considered
- `structlog` or `python-json-logger`: capable, but another dependency for a small need.
- uvicorn `--log-config` with a JSON formatter: formats lines but cannot attach a request id.
- OpenTelemetry tracing: more useful with several services; there is one.

## Consequences
- Local logs are less pleasant to read than plain text.
- Exception messages are logged as they are, so a database error could still quote a value
  (for example a duplicate key). Do not treat the logs as free of personal data.
