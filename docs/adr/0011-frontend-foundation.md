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
- Access tokens last 15 minutes. When a request answers 401, the client renews the tokens once
  and repeats the request; simultaneous requests share one renewal. If the renewal is rejected
  the app returns to the sign-in page. A network error during renewal keeps the session.
- Routing with React Router (needed for links such as `/projects/<id>` that survive a reload).
  No state library or UI kit: component state and `fetch` are enough for these screens.
- Screens: projects (list, create, show archived), project board (three columns by status, add,
  move, delete) and archive / unarchive for admins. Viewers and archived projects get no write
  controls; the API still enforces the rules.
- Moving a task sends the version that was read. On a stale version the UI does not retry and
  does not overwrite: it loads the current task and says that someone else changed it.
- Tests: Vitest and Testing Library, with `fetch` replaced by a fake. They cover the API client
  (including renewal), sign-in, the project list, the board and the project page.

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
- `web/Dockerfile` builds the static files and serves them with nginx (the unprivileged image,
  non-root, port 8080). The same nginx forwards `/api/*` to the API container and strips the
  prefix, so the browser still sees one origin and the API needs no CORS settings. It also sends
  a restrictive Content-Security-Policy, answers unknown paths with `index.html` (so `/projects/<id>`
  survives a reload) and hides `/metrics`. `docker compose up` starts it as the `web` service on
  http://localhost:8080.
- That container is for running the demo locally. It is not deployed to AWS, serves plain HTTP,
  and the `docker` CI job builds only the API image, so this Dockerfile is not built in CI yet.
- CI builds and tests `web/` in its own workflow (`web.yml`, job `web`): type check, lint,
  tests, build and `npm audit` of the runtime packages. It is only a required check once it is
  added to the branch protection rule of `main` in the repository settings.
- The board loads the first 100 tasks of a project and says so when there are more. There is no
  edit of title, priority or assignee, and no audit log screen yet.
- The 409 conflict message is told apart from the archived-project 409 by its text. That is
  fragile; a machine-readable error code in the API would be better.
