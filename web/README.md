# TaskFlow web

Small web UI for the TaskFlow API. React, TypeScript (strict), Vite. Decisions:
[ADR-0011](../docs/adr/0011-frontend-foundation.md).

**Status:** sign in, register, projects (list, create, archive) and a task board (add, move
between To do / In progress / Done, delete) work. A conflicting edit is detected and shown instead
of being overwritten. Not built yet: editing a task, the audit log screen, members. It also runs
through `docker compose up` (see below). CI checks it in `.github/workflows/web.yml`, but does
not build its Docker image.

## Run it with Docker

From the repository root:

```
docker compose up --build
```

Open http://localhost:8080. nginx serves the built UI and forwards `/api/*` to the API
container. Swagger stays at http://localhost:8000/docs.

## Run it in development mode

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
