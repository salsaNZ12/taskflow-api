# Infrastructure (Terraform)

Creates the AWS environment described in [ADR-0002](../../docs/adr/0002-aws-ecs-fargate.md) and
[ADR-0008](../../docs/adr/0008-terraform-infrastructure.md):

```
internet -> ALB (:80) -> ECS Fargate task (:8000) -> RDS PostgreSQL 16 (:5432, private subnets)
                              |-> Secrets Manager (DATABASE_URL, JWT_SECRET)
                              |-> CloudWatch Logs
```

| File | Contents |
|---|---|
| `network.tf` | VPC, 2 public + 2 private subnets, internet gateway (no NAT gateway) |
| `security.tf` | Security groups: internet -> ALB -> tasks -> database |
| `database.tf` | RDS PostgreSQL, random password |
| `secrets.tf` | `DATABASE_URL` and `JWT_SECRET` in Secrets Manager |
| `ecr.tf` | Image repository (scan on push, keeps the last 5 images) |
| `alb.tf` | Load balancer, target group (`/health`), HTTP listener |
| `ecs.tf` | Cluster, task definition, service, IAM execution role, log group |
| `outputs.tf` | Application URL, ECR address, migration command |

## Verified deployment

Deployed on 2026-12-09 and torn down in the same session: the load balancer health checks
passed, the one-off task applied both Alembic migrations, and registering a user through
`/docs` returned `201` against the RDS database. `terraform destroy` then removed all
37 resources.

## Cost warning

The load balancer, the database and the Fargate task are billed **per hour while they exist**.
This stack is meant to be created, verified (screenshots, test run) and destroyed in the same
session. Do not leave it running overnight. Check the remaining credit on the Billing console's
Free Tier page after `apply` and again after `destroy`.

## Prerequisites

- Terraform >= 1.9, AWS CLI v2, Docker
- AWS credentials configured (`aws sts get-caller-identity` must work)

## Deploy

Run from the repository root unless stated otherwise.

```powershell
# 1. Create only the image repository
cd infra/terraform
terraform init
terraform apply '-target=aws_ecr_repository.app'   # quotes are required in PowerShell
cd ../..

# 2. Build and push the image
$REGISTRY = terraform -chdir=infra/terraform output -raw ecr_registry
$REPO     = terraform -chdir=infra/terraform output -raw ecr_repository_url
# PowerShell's pipe can corrupt the password (400 Bad Request), so use cmd for this one line
cmd /c "aws ecr get-login-password --region ap-southeast-2 | docker login --username AWS --password-stdin $REGISTRY"
docker build --platform linux/amd64 -t "${REPO}:latest" .
docker push "${REPO}:latest"

# 3. Create everything else (about 10 minutes, the database is the slow part)
cd infra/terraform
terraform plan
terraform apply

# 4. Apply the database migrations (prints a command; run it from this folder)
terraform output -raw migrate_command
```

Wait about a minute, then check the migration log:

```powershell
aws logs tail /ecs/taskflow-api --since 10m --region ap-southeast-2
```

Verify:

```powershell
$URL = terraform output -raw app_url
curl.exe "$URL/health"    # {"status":"ok"}
curl.exe "$URL/ready"     # {"status":"ready"}  (needs the database and the migrations)
# open $URL/docs in a browser
```

## Destroy

```powershell
terraform destroy
```

Afterwards check the AWS console (EC2 > Load Balancers, RDS, ECS, ECR, Secrets Manager) to be
sure nothing is left, then delete the IAM access key used by Terraform.

## Notes

- **State is local** (`terraform.tfstate`, git-ignored). It contains the generated secrets, so
  never commit or share it. A remote backend (S3 + locking) is the next step for team use.
- **HTTP only.** HTTPS needs a domain name and a certificate; out of scope for this demo.
- **Rate limiting is per container** (ADR-0006), so with `desired_count > 1` the effective
  limit is multiplied.
- `terraform.tfvars` is git-ignored; override variables with `-var` or such a file if needed.
