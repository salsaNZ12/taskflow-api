# ADR-0011: Web UI foundation

- Status: accepted
- Date: 2026-12-10

## Context

The API can be tried only through Swagger. A small web UI lets someone see tenant isolation,
roles and the 409 conflict handling working, without reading code. The author is a backend
developer, so the frontend must stay small enough to be understood and explained in full.

## Decision

- A single-page app in `web/`, built with React, TypeScript (strict) and Vite. It is a separate
  folder with its own `package.json`; the backend is not touched.
- In development, the browser calls `/api/*` on the Vite dev server, which forwards to the API
  and strips the `/api` prefix. Same origin means the backend needs no CORS configuration.
- The access token is kept in memory. The refresh token is kept in `sessionStorage`, so a page
  reload keeps the session and closing the tab ends it.
- `restoreSession` shares one in-flight call. A refresh token works only once (ADR-0004
  revokes every session on reuse), and React in development mounts components twice, which would
  otherwise replay the same token.
- No router, state library or UI kit yet. They are added when a screen needs them.
- Tests: Vitest and Testing Library. The API client and the sign-in form are covered.

## Alternatives considered

- **Server-rendered pages (HTMX or Jinja) inside FastAPI.** Fewer moving parts, but it mixes UI
  into the API service and shows less about how the API behaves as a separate client.
- **Next.js.** Server-side rendering and routing are not needed for a signed-in task board, and
  it brings a second server to run and explain.
- **Refresh token in `localStorage`.** Survives closing the tab, but is readable by any script
  that runs on the page and lives forever. `sessionStorage` has the same script exposure and is
  only shorter-lived.
- **Refresh token in an `HttpOnly` cookie.** Better against script theft, but needs backend
  changes (cookie issuing, CSRF protection, CORS or a shared origin). Recorded as the next step.

## Consequences

- Any script injected into the page could read the refresh token. There is no user-generated
  HTML rendering yet; React escapes text by default. Moving to an `HttpOnly` cookie would remove
  this exposure.
- Production serving is not decided. The plan is a static build behind the same origin as the
  API (a reverse proxy), which keeps the no-CORS property. Until then the UI runs in development
  mode only.
- CI does not build or test `web/` yet.
