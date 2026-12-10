# Load test

[`tasks.js`](tasks.js) is a [k6](https://k6.io) script for the everyday workflow: list, create,
read and update tasks, with 20 virtual users and one second of think time.

## Run it

With Docker, from the repository root (PowerShell):

```powershell
docker compose up -d --build
docker run --rm -v "${PWD}/loadtest:/scripts" -e BASE_URL=http://host.docker.internal:8000 grafana/k6:2.4.0 run --no-usage-report /scripts/tasks.js
```

It takes about three minutes. Each run adds an organization and a few thousand tasks to the
local database.

Objectives and a measured run: [docs/slo.md](../docs/slo.md).

## What it does not measure

- **Not AWS.** The API, the database and k6 share one machine, so the numbers describe that
  machine only.
- **Not login or registration.** They run once, in the setup. Argon2 is deliberately slow and
  would need its own test.
- **Not the limit of the service.** The load is fixed and modest; it does not search for the
  breaking point.
- **Little data and one tenant.** Query performance with large tables is not covered.
