# ADR-0010: Prometheus metrics

- Status: accepted
- Date: 2026-12-10

## Context
Logs (ADR-0009) explain one request. They do not readily answer how many requests fail or how
slow the service is overall, which a service level objective needs.

## Decision
- **`GET /metrics` in the Prometheus text format**, using `prometheus-client`.
- **A request counter** (method, route, status) and **a duration histogram** (method, route),
  plus the library's default process metrics.
- **Route templates as labels** (`/tasks/{task_id}`), never raw paths. Unknown paths and methods
  are grouped, so clients cannot create unlimited time series.
- **`/health` and `/metrics` are not counted.**
- **Not public by default.** Outside `local`/`test` the endpoint answers `404` unless
  `METRICS_TOKEN` is set, and then requires it as a Bearer token.

## Alternatives considered
- CloudWatch metrics from the load balancer: no code, but only on AWS, not usable in a local
  load test, and not split by route.
- OpenTelemetry metrics: vendor neutral, but needs a collector to be useful.
- Blocking `/metrics` at the load balancer: leaves it open wherever there is no such rule.

## Consequences
- Nothing scrapes or stores these metrics yet: there is no Prometheus server, dashboard or alert.
- Values are per process and reset on restart.
- The Terraform stack sets no token, so the endpoint is disabled on AWS.
