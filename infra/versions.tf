terraform {
  required_version = ">= 1.7.0, < 2.0.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "= 6.75.0"
    }
  }
}

provider "aws" {
  region              = var.aws_region
  allowed_account_ids = [var.expected_account_id]

  default_tags {
    tags = {
      Project   = var.project_name
      Course    = "CIS1912"
      ManagedBy = "Terraform"
    }
  }
}

# Some student roles allow CreateInstanceProfile but not TagInstanceProfile.
# Keep this alias limited to the instance profile; other resources retain tags.
provider "aws" {
  alias               = "untagged"
  region              = var.aws_region
  allowed_account_ids = [var.expected_account_id]
}
