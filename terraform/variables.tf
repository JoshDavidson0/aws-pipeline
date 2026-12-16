variable "aws_region" {
  description = "AWS region to deploy into"
  type        = string
  default     = "us-east-1"
}

variable "project_name" {
  description = "Prefix used for naming AWS resources"
  type        = string
  default     = "image-pipeline"
}

variable "daily_upload_limit" {
  description = "Maximum number of uploads allowed per UTC day"
  type        = number
  default     = 50
}
