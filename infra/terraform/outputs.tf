output "app_url" {
  description = "Public address of the API (open /docs for the interactive documentation)."
  value       = "http://${aws_lb.main.dns_name}"
}

output "ecr_repository_url" {
  description = "Where to push the container image."
  value       = aws_ecr_repository.app.repository_url
}

output "ecr_registry" {
  description = "Registry host used for `docker login`."
  value       = split("/", aws_ecr_repository.app.repository_url)[0]
}

output "migrate_command" {
  description = "One-off task that applies the database migrations. Run from infra/terraform."
  value = join(" ", [
    "aws ecs run-task",
    "--cluster ${aws_ecs_cluster.main.name}",
    "--task-definition ${aws_ecs_task_definition.app.family}",
    "--launch-type FARGATE",
    "--network-configuration \"awsvpcConfiguration={subnets=[${join(",", aws_subnet.public[*].id)}],securityGroups=[${aws_security_group.ecs.id}],assignPublicIp=ENABLED}\"",
    "--overrides file://migrate-overrides.json",
    "--region ${var.region}",
  ])
}
