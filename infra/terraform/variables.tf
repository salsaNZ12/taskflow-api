variable "region" {
  description = "AWS region for every resource."
  type        = string
  default     = "ap-southeast-2"
}

variable "project" {
  description = "Prefix used in resource names."
  type        = string
  default     = "taskflow"
}

variable "image_tag" {
  description = "Tag of the container image in ECR that the service runs."
  type        = string
  default     = "latest"
}

variable "desired_count" {
  description = "Number of API tasks. Set to 0 to pause the service without destroying it."
  type        = number
  default     = 1
}

variable "db_instance_class" {
  description = "RDS instance class. Kept small: this stack is a demo, not production."
  type        = string
  default     = "db.t3.micro"
}

locals {
  # Must match EXPOSE / the uvicorn --port in the Dockerfile.
  container_port = 8000
}
