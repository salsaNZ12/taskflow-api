# Runbook

What to check when the deployed service misbehaves. Deploying and destroying the stack is
described in [infra/terraform/README.md](../infra/terraform/README.md).

**Scope, stated plainly:** this is a demo environment that is not left running. There are no
alarms or on-call, and the failure scenarios below were written from the code and Terraform,
not rehearsed.

Commands are for PowerShell, region `ap-southeast-2`.

## First checks

Run from `infra/terraform`:

```powershell
$URL = terraform output -raw app_url
curl.exe -i "$URL/health"   # process is up (also the load balancer health check)
curl.exe -i "$URL/ready"    # database is reachable
aws logs tail /ecs/taskflow-api --since 15m --region ap-southeast-2
aws ecs describe-services --cluster taskflow-cluster --services taskflow-api --region ap-southeast-2 --query "services[0].events[:10]"
```

`/ready` only runs `SELECT 1`. It can succeed while migrations are still missing.

## Follow one request

Every response has an `X-Request-ID` header. Search the logs for it:

```powershell
aws logs filter-log-events --log-group-name /ecs/taskflow-api --filter-pattern '"PASTE-THE-ID"' --region ap-southeast-2
```

## Symptoms

| Symptom | Likely cause | What to do |
|---|---|---|
| `503` from the load balancer | No healthy task | Read the service events and logs above |
| Task stops right after starting | Missing image, unreadable secret, or `JWT_SECRET` shorter than 32 characters | Check the stopped task reason in the ECS console; check that the image was pushed to ECR |
| `/health` is `200`, `/ready` is `503` | Database unreachable | Check the RDS status, the security groups, and that `DATABASE_URL` ends with `?ssl=require` |
| `/ready` is `200`, API calls answer `500` with "relation does not exist" in the logs | Migrations not applied | Run the migration task (below) |
| Many `429` on `/auth/*` | Rate limit: 10 requests per minute per client and path | Wait for `Retry-After`. If all users share one limit, check `RATE_LIMIT_TRUST_PROXY=true` |

## Run migrations

From `infra/terraform`, print the command, then run what it printed:

```powershell
terraform output -raw migrate_command
```

## Ship a new image

Build and push as in the deploy runbook, then restart the service so it pulls the image:

```powershell
aws ecs update-service --cluster taskflow-cluster --service taskflow-api --force-new-deployment --region ap-southeast-2
```

If the new version adds a migration, run it too. The service has the ECS deployment circuit
breaker with rollback enabled.

## Roll back by hand

Check out the last good commit, build and push it under its own tag (for example
`rollback-1`), then from `infra/terraform`:

```powershell
terraform apply -var "image_tag=rollback-1"
```

A later `apply` without `-var` goes back to `latest`. Rolling back the image does not undo
database migrations.

## Secrets

`DATABASE_URL` and `JWT_SECRET` are in Secrets Manager and are read when a task starts.
Changing `JWT_SECRET` invalidates all existing tokens, so every user must log in again.
Never paste secret values into issues, chats or commits.

## Stop the costs

```powershell
terraform destroy
```

Then follow the checks in the deploy runbook and delete the temporary IAM access key.
