# Service level objectives

Targets for the everyday task workflow (list, create, read and update tasks), and one
measurement against them.

**Scope, stated plainly:** these are objectives for a demo service. Nothing collects metrics
continuously, so they are not monitored over time and there are no alerts or error budget
reviews. The measurement below comes from a laptop, **not from AWS**.

## Objectives

| Indicator | Objective |
|---|---|
| Successful requests | at least 99% of requests succeed |
| Latency, per operation | 95th percentile below 500 ms |

The load they apply to: 20 concurrent users with one second of think time, as defined in
[`loadtest/tasks.js`](../loadtest/tasks.js). The thresholds were written into the script before
the measurement.

## Measurement (2026-12-10)

One run of about 2 minutes 45 seconds with k6 2.4.0. The API (one process), PostgreSQL and k6
all ran in Docker Desktop on the same Windows 11 laptop.

8,351 requests (about 50 per second), **0 failed**, all checks passed.

| Operation | Median | p95 | p99 | Max |
|---|---|---|---|---|
| List tasks | 58 ms | 230 ms | 332 ms | 462 ms |
| Create task | 105 ms | 287 ms | 358 ms | 585 ms |
| Read task | 50 ms | 142 ms | 218 ms | 399 ms |
| Update task | 96 ms | 241 ms | 333 ms | 533 ms |
| All requests | 69 ms | 241 ms | 330 ms | 585 ms |

Both objectives were met in this run.

## What this does not show

- Performance on AWS (Fargate and RDS differ from a laptop, and add network hops).
- The capacity limit: the load was fixed and was not increased until something broke.
- Login and registration, which hash passwords with Argon2 and run only in the test setup.
- Behaviour with large tables, many tenants or long running periods.
- Repeatability: this is a single run.

## Measuring it on a running service

The indicators map to the metrics of [ADR-0010](adr/0010-metrics.md). These queries have not
been run against a Prometheus server, because there is none yet.

```promql
# Share of requests that did not fail with a server error
sum(rate(http_requests_total{status!~"5.."}[5m])) / sum(rate(http_requests_total[5m]))

# 95th percentile latency per route
histogram_quantile(0.95, sum by (le, method, route) (rate(http_request_duration_seconds_bucket[5m])))
```

The load test counts any `4xx` or `5xx` as a failure. On a live service only `5xx` should count
against the objective, since a `4xx` is usually the client's mistake.
