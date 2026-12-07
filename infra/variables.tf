variable "expected_account_id" {
  description = "The explicitly selected course account, captured into the saved plan to prevent cross-account apply. The helper resolves it with STS."
  type        = string
  nullable    = false

  validation {
    condition     = can(regex("^[0-9]{12}$", var.expected_account_id))
    error_message = "Use the 12-digit account ID shown by STS for your chosen course profile."
  }
}

variable "aws_region" {
  description = "Deployment region. AWS_PROFILE is selected externally; no account credentials are stored here."
  type        = string
  default     = "us-east-1"

  validation {
    condition     = can(regex("^[a-z]{2}(-[a-z]+)+-[0-9]+$", var.aws_region))
    error_message = "Use an AWS region identifier such as us-east-1."
  }
}

variable "project_name" {
  description = "Short, unique label for this disposable course deployment."
  type        = string
  default     = "cis1912-arena"

  validation {
    condition     = can(regex("^[a-z][a-z0-9-]{2,23}$", var.project_name))
    error_message = "Project name must be 3–24 lowercase letters, digits or hyphens, starting with a letter."
  }
}

variable "artifact_path" {
  description = "Local source archive made by scripts/package_course.py; uploaded privately before the instance launches."
  type        = string
  default     = "../artifacts/arena-course.tar.gz"
}

variable "ami_id" {
  description = "Optional pinned Amazon Linux 2023 x86_64 AMI in this region; null resolves AWS's current AL2023 standard image."
  type        = string
  default     = null

  validation {
    condition     = var.ami_id == null ? true : can(regex("^ami-[0-9a-f]{8,17}$", var.ami_id))
    error_message = "Use an AMI ID or leave null to resolve the current AL2023 image."
  }
}

variable "instance_type" {
  description = "Small x86_64 burstable instance; standard CPU credits avoid surplus credit charges."
  type        = string
  default     = "t3.small"

  validation {
    condition     = contains(["t3.small", "t3.medium", "t3a.small", "t3a.medium"], var.instance_type)
    error_message = "Choose a supported small/medium x86_64 T3 or T3a instance."
  }
}

variable "http_cidr" {
  description = "IPv4 clients allowed to view the HTTP course demo; public by default for grading."
  type        = string
  default     = "0.0.0.0/0"

  validation {
    condition     = can(cidrnetmask(var.http_cidr))
    error_message = "Use a valid IPv4 CIDR."
  }
}

variable "grafana_cidr" {
  description = "Optional IPv4 clients allowed to view anonymous read-only Grafana on port 3001. Null keeps it private; 0.0.0.0/0 permits public grading."
  type        = string
  default     = null

  validation {
    condition     = var.grafana_cidr == null ? true : can(cidrnetmask(var.grafana_cidr))
    error_message = "Use a valid IPv4 CIDR or null for private Grafana."
  }
}

variable "existing_subnet_id" {
  description = "Optional existing public subnet. Its VPC/routes are read only; null creates the dedicated course network."
  type        = string
  default     = null

  validation {
    condition     = var.existing_subnet_id == null ? true : can(regex("^subnet-[0-9a-f]{8,17}$", var.existing_subnet_id))
    error_message = "Use an existing public subnet ID or null for a dedicated network."
  }
}
