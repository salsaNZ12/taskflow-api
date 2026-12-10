# TaskFlow web

Small web UI for the TaskFlow API. React, TypeScript (strict), Vite. Decisions:
[ADR-0011](../docs/adr/0011-frontend-foundation.md).

**Status:** sign in, register and sign out work. Projects, tasks and the audit log are not built
yet. It runs in development mode only and is not part of CI or Docker yet.

## Run it

Start the API first (from the repository root):

```
docker compose up -d --build
```

Then, in this folder:

```
npm install
npm run dev
```

Open http://localhost:5173. The dev server forwards `/api/*` to http://localhost:8000
(set `API_URL` to change the target).

## Checks

```
npm run lint
npx tsc -b
npm test
npm run build
```
