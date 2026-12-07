# ADR-0006: Rate limiting on authentication endpoints

- Status: accepted
- Date: 2026-12-07

## Context
ADR-0004 left password guessing unbounded. `/auth/login`, `/auth/register`, `/auth/refresh` and
`/users/me/password` (which also verifies a password) must slow down brute force and abuse.

## Decision
- **Limit:** at most 10 requests per 60 seconds per client address and path
  (`RATE_LIMIT_AUTH_REQUESTS`, `RATE_LIMIT_WINDOW_SECONDS`). Over the limit: **429** with a
  `Retry-After` header.
- **Algorithm:** sliding window log, held in process memory. Simple, exact, no extra service.
  Counters of idle clients are swept when the table grows past 10,000 keys.
- **Applied at router level** in `create_app()`, so the auth routes themselves are unchanged.
- **Secure by default outside local development:** enabled whenever `ENVIRONMENT` is not
  `local` or `test`; `RATE_LIMIT_ENABLED=true|false` overrides. Local development and the
  test-suite are therefore not throttled.
- **Client address:** the socket peer by default. Behind a load balancer set
  `RATE_LIMIT_TRUST_PROXY=true`; the *last* `X-Forwarded-For` entry is then used, because that
  is the one the trusted proxy appended. Earlier entries are client-supplied and ignored.

## Alternatives considered
- Redis-backed limiter (or API gateway / WAF rules): correct across many containers, but adds
  infrastructure that is not justified yet.
- Limiting per email address in addition to per IP: protects one account from a distributed
  attack, but lets an attacker lock a victim out. Left for later, with account lockout design.
- Third-party library (e.g. slowapi): more features, but another dependency for a small need.

## Consequences
- Counters are per container: with N containers the real limit is up to N x 10 per minute.
  Acceptable for now; revisit when more than one task runs (Phase 3) or if abuse appears.
- Counters reset on restart or deployment.
- A shared NAT (office, campus) shares one budget; the limit is generous enough for normal use.
