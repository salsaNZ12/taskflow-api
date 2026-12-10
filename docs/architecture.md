# Architecture

The AWS deployment diagram is in the [README](../README.md#deployed-and-verified-on-aws);
the reasons behind it are in [ADR-0002](adr/0002-aws-ecs-fargate.md) and
[ADR-0008](adr/0008-terraform-infrastructure.md).

## Code layers

```mermaid
flowchart TD
    api["app/api: routes, authentication, role checks, HTTP errors"]
    services["app/services: business rules, tenant scoping, audit entries"]
    models["app/models: SQLAlchemy tables and constraints"]
    db[("PostgreSQL")]
    schemas["app/schemas: request and response shapes"]

    api --> services --> models --> db
    api --> schemas
    services --> schemas
```

## One request: updating a task

`PATCH /tasks/{id}` shows tenant isolation, roles, optimistic locking and auditing together.

```mermaid
sequenceDiagram
    participant C as Client
    participant A as API
    participant D as PostgreSQL
    C->>A: PATCH /tasks/{id} with token and version
    A->>D: Load the user from the token
    Note over A: Missing or inactive user: 401. Viewer: 403
    A->>D: Load the task, scoped to the user's organization
    Note over A: Not found or another tenant: 404
    Note over A: Archived project or stale version: 409
    A->>D: UPDATE task and INSERT audit log, one transaction
    Note over D: A concurrent write makes the version check fail: 409
    A-->>C: 200 with the new version
```

A request that changes nothing returns `200` without a new version or an audit entry.

## Data model

```mermaid
erDiagram
    ORGANIZATION ||--o{ USER : has
    ORGANIZATION ||--o{ PROJECT : owns
    ORGANIZATION ||--o{ AUDIT_LOG : records
    PROJECT ||--o{ TASK : contains
    USER |o--o{ TASK : "is assigned"
    USER |o--o{ AUDIT_LOG : "acts in"
    USER ||--o{ REFRESH_TOKEN : holds
```

Tasks have no `organization_id` of their own: their tenant comes from the project
([ADR-0003](adr/0003-data-model.md)).
