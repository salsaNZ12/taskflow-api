# ADR-0002: Deploy to AWS ECS on Fargate

- Status: accepted
- Date: 2026-12-06
- Updated: 2026-12-10, to match what was built (see ADR-0008)

## Context
The goal is a deployment that resembles what companies run in production, using only infrastructure defined as code.

## Decision
Run the container on ECS Fargate behind an Application Load Balancer, with RDS PostgreSQL, Secrets Manager for credentials and Terraform for all resources. Images are stored in ECR.

Deployment is currently manual: the image is built and pushed from a developer machine, and Terraform runs there with a temporary IAM access key that is deleted afterwards. Deploying from GitHub Actions with OIDC (no long-lived AWS keys) was part of the original plan and is **not implemented yet**.

## Alternatives considered
- GCP Cloud Run: cheaper and simpler, with a real always-free tier. Kept as a possible second target.
- EC2 + docker compose: simplest, but does not demonstrate orchestration or IaC practices.

## Consequences
- Not free: the ALB, RDS and Fargate are billed per hour and use up the promotional credit. There is no NAT gateway, to avoid another hourly charge (ADR-0008). The stack is designed to be created and destroyed with `terraform apply` / `terraform destroy`, and a budget alert is mandatory.
- Higher setup complexity than Cloud Run, accepted for the learning and portfolio value.
