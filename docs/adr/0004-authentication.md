# ADR-0004: Authentication with Argon2, short-lived JWTs and rotating refresh tokens

- Status: accepted
- Date: 2026-12-07

## Context
The API needs login for several tenants, safe handling of credentials, and a way to end sessions. Access tokens must be cheap to verify on every request, but a stolen long-lived token must not give lasting access.

## Decision
- **Passwords:** hashed with Argon2id (`argon2-cffi`, library defaults). Hashes are upgraded transparently on login when the parameters change. Minimum length 10, maximum 128 (no composition rules; length matters more).
- **Access token:** JWT (HS256), 15 minutes, carries `sub`, `org`, `role`, `iss`, `iat`, `exp`, `jti`, `type`. Verified without a database lookup of the token itself; the user row is still loaded so deactivated users are rejected immediately.
- **Refresh token:** JWT, 7 days, with `type=refresh`. Only its `jti` is stored in `refresh_tokens`; the token itself is never stored.
- **Rotation and reuse detection:** every refresh revokes the presented token and issues a new pair. Presenting an already-revoked token is treated as theft: all active refresh tokens of that user are revoked. Refreshes of one user are serialized with a row lock (`SELECT ... FOR NO KEY UPDATE`), so two simultaneous requests with the same token cannot both succeed.
- **Logout:** revokes the refresh token; idempotent.
- **Token type checks:** a refresh token cannot be used as an access token and vice versa.
- **No user enumeration:** unknown email and wrong password return the same 401 body, and an unknown email still spends one Argon2 verification so response time does not reveal it.
- **Secrets:** the app refuses to start outside `local`/`test` with a default or shorter-than-32-character `JWT_SECRET`. In AWS the value comes from Secrets Manager.
- **Registration** creates a new organization and its first user as `admin`. Joining an existing organization will be an admin invitation flow (later).

## Alternatives considered
- Opaque server-side sessions: simpler revocation, but every request hits the store and it scales less cleanly across containers.
- RS256/EdDSA asymmetric signing: better when other services verify tokens; unnecessary for a single API, and easy to switch to later.
- Storing refresh tokens in an HttpOnly cookie: better for browsers; the API currently targets generic clients, so tokens are returned in the body.

## Consequences
- A client that sends the same refresh token twice at once (for example two browser tabs) is treated as reuse and has to log in again.
- One extra table and a write on every login and refresh.
- A leaked access token stays valid for up to 15 minutes; this is the accepted trade-off of stateless access tokens.
- Rate limiting on `/auth/*` is still needed to slow password guessing; it is planned for Phase 2.
