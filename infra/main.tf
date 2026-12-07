locals {
  artifact_path      = abspath(var.artifact_path)
  artifact_exists    = fileexists(local.artifact_path)
  artifact_sha256    = local.artifact_exists ? filesha256(local.artifact_path) : strrepeat("0", 64)
  artifact_key       = "releases/${local.artifact_sha256}/arena-course.tar.gz"
  compose_version    = "v2.40.3"
  compose_sha256     = "dba9d98e1ba5bfe11d88c99b9bd32fc4a0624a30fafe68eea34d61a3e42fd372"
  buildx_version     = "v0.19.3"
  buildx_sha256      = "32ed111e941e385c2fb8261eba06a4056915718fd606f8278834ac1931d261a2"
  create_network     = var.existing_subnet_id == null
  selected_vpc_id    = local.create_network ? aws_vpc.arena[0].id : data.aws_vpc.existing[0].id
  selected_subnet_id = local.create_network ? aws_subnet.public[0].id : data.aws_subnet.existing[0].id
  selected_vpc_cidr  = local.create_network ? aws_vpc.arena[0].cidr_block : data.aws_vpc.existing[0].cidr_block
  dns_resolver_cidr  = "${cidrhost(local.selected_vpc_cidr, 2)}/32"
}

data "aws_partition" "current" {}

data "aws_availability_zones" "available" {
  count = local.create_network ? 1 : 0
  state = "available"
  filter {
    name   = "opt-in-status"
    values = ["opt-in-not-required", "opted-in"]
  }
}

data "aws_subnet" "existing" {
  count = local.create_network ? 0 : 1
  id    = var.existing_subnet_id
}

data "aws_vpc" "existing" {
  count = local.create_network ? 0 : 1
  id    = data.aws_subnet.existing[0].vpc_id
}

data "aws_ssm_parameter" "al2023" {
  count = var.ami_id == null ? 1 : 0
  name  = "/aws/service/ami-amazon-linux-latest/al2023-ami-kernel-default-x86_64"
}

resource "aws_vpc" "arena" {
  count                = local.create_network ? 1 : 0
  cidr_block           = "10.42.0.0/16"
  enable_dns_support   = true
  enable_dns_hostnames = true
  tags                 = { Name = var.project_name }
}

resource "aws_subnet" "public" {
  count                   = local.create_network ? 1 : 0
  vpc_id                  = aws_vpc.arena[0].id
  cidr_block              = "10.42.1.0/24"
  availability_zone       = data.aws_availability_zones.available[0].names[0]
  map_public_ip_on_launch = true
  tags                    = { Name = "${var.project_name}-public" }
}

resource "aws_internet_gateway" "arena" {
  count  = local.create_network ? 1 : 0
  vpc_id = aws_vpc.arena[0].id
  tags   = { Name = var.project_name }
}

resource "aws_route_table" "public" {
  count  = local.create_network ? 1 : 0
  vpc_id = aws_vpc.arena[0].id
  route {
    cidr_block = "0.0.0.0/0"
    gateway_id = aws_internet_gateway.arena[0].id
  }
  tags = { Name = "${var.project_name}-public" }
}

resource "aws_route_table_association" "public" {
  count          = local.create_network ? 1 : 0
  subnet_id      = aws_subnet.public[0].id
  route_table_id = aws_route_table.public[0].id
}

resource "aws_security_group" "arena" {
  name_prefix = "${var.project_name}-"
  description = "Public HTTP course demo; management and dashboards use outbound SSM sessions."
  vpc_id      = local.selected_vpc_id
  tags        = { Name = var.project_name }
}

resource "aws_vpc_security_group_ingress_rule" "http" {
  security_group_id = aws_security_group.arena.id
  description       = "Synthetic-data demo for course grading."
  cidr_ipv4         = var.http_cidr
  ip_protocol       = "tcp"
  from_port         = 80
  to_port           = 80
}

resource "aws_vpc_security_group_ingress_rule" "grafana" {
  count             = var.grafana_cidr == null ? 0 : 1
  security_group_id = aws_security_group.arena.id
  description       = "Anonymous Viewer dashboard for course grading."
  cidr_ipv4         = var.grafana_cidr
  ip_protocol       = "tcp"
  from_port         = 3001
  to_port           = 3001
}

resource "aws_vpc_security_group_egress_rule" "https" {
  security_group_id = aws_security_group.arena.id
  description       = "AWS APIs, SSM, package repositories and pinned container downloads."
  cidr_ipv4         = "0.0.0.0/0"
  ip_protocol       = "tcp"
  from_port         = 443
  to_port           = 443
}

resource "aws_vpc_security_group_egress_rule" "http" {
  security_group_id = aws_security_group.arena.id
  description       = "OS package repository downloads."
  cidr_ipv4         = "0.0.0.0/0"
  ip_protocol       = "tcp"
  from_port         = 80
  to_port           = 80
}

resource "aws_vpc_security_group_egress_rule" "dns_udp" {
  security_group_id = aws_security_group.arena.id
  description       = "VPC DNS resolver."
  cidr_ipv4         = local.dns_resolver_cidr
  ip_protocol       = "udp"
  from_port         = 53
  to_port           = 53
}

resource "aws_vpc_security_group_egress_rule" "dns_tcp" {
  security_group_id = aws_security_group.arena.id
  description       = "VPC DNS resolver TCP fallback."
  cidr_ipv4         = local.dns_resolver_cidr
  ip_protocol       = "tcp"
  from_port         = 53
  to_port           = 53
}

resource "aws_s3_bucket" "artifact" {
  bucket_prefix = "${var.project_name}-artifacts-"
  force_destroy = true # Disposable source artifacts; teardown intentionally removes this dedicated bucket.
}

resource "aws_s3_bucket_public_access_block" "artifact" {
  bucket                  = aws_s3_bucket.artifact.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_ownership_controls" "artifact" {
  bucket = aws_s3_bucket.artifact.id
  rule {
    object_ownership = "BucketOwnerEnforced"
  }
}

resource "aws_s3_bucket_server_side_encryption_configuration" "artifact" {
  bucket = aws_s3_bucket.artifact.id
  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

data "aws_iam_policy_document" "artifact_tls" {
  statement {
    sid       = "DenyInsecureTransport"
    effect    = "Deny"
    actions   = ["s3:*"]
    resources = [aws_s3_bucket.artifact.arn, "${aws_s3_bucket.artifact.arn}/*"]
    principals {
      type        = "*"
      identifiers = ["*"]
    }
    condition {
      test     = "Bool"
      variable = "aws:SecureTransport"
      values   = ["false"]
    }
  }
}

resource "aws_s3_bucket_policy" "artifact" {
  bucket = aws_s3_bucket.artifact.id
  policy = data.aws_iam_policy_document.artifact_tls.json
}

resource "aws_s3_object" "source" {
  bucket                 = aws_s3_bucket.artifact.id
  key                    = local.artifact_key
  source                 = local.artifact_path
  source_hash            = local.artifact_sha256
  content_type           = "application/gzip"
  server_side_encryption = "AES256"
  checksum_algorithm     = "SHA256"

  depends_on = [aws_s3_bucket_public_access_block.artifact,
    aws_s3_bucket_ownership_controls.artifact,
    aws_s3_bucket_server_side_encryption_configuration.artifact,
  aws_s3_bucket_policy.artifact]

  lifecycle {
    precondition {
      condition     = local.artifact_exists
      error_message = "Build the course archive first: python3 scripts/package_course.py (from the project root)."
    }
  }
}

data "aws_iam_policy_document" "ec2_trust" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["ec2.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "instance" {
  name_prefix        = "${var.project_name}-instance-"
  assume_role_policy = data.aws_iam_policy_document.ec2_trust.json
}

data "aws_iam_policy_document" "artifact_read" {
  statement {
    sid       = "ReadOnlyThisCourseRelease"
    actions   = ["s3:GetObject"]
    resources = ["${aws_s3_bucket.artifact.arn}/${local.artifact_key}"]
  }
}

resource "aws_iam_role_policy" "artifact_read" {
  name   = "read-course-release"
  role   = aws_iam_role.instance.id
  policy = data.aws_iam_policy_document.artifact_read.json
}

resource "aws_iam_role_policy_attachment" "ssm" {
  role       = aws_iam_role.instance.name
  policy_arn = "arn:${data.aws_partition.current.partition}:iam::aws:policy/AmazonSSMManagedInstanceCore"
}

resource "aws_iam_instance_profile" "arena" {
  provider    = aws.untagged
  name_prefix = "${var.project_name}-"
  role        = aws_iam_role.instance.name
}

resource "aws_instance" "demo" {
  ami                         = var.ami_id != null ? var.ami_id : nonsensitive(data.aws_ssm_parameter.al2023[0].value)
  instance_type               = var.instance_type
  subnet_id                   = local.selected_subnet_id
  vpc_security_group_ids      = [aws_security_group.arena.id]
  associate_public_ip_address = true
  iam_instance_profile        = aws_iam_instance_profile.arena.name
  user_data_replace_on_change = true

  user_data = templatefile("${path.module}/bootstrap.sh.tftpl", {
    region          = var.aws_region
    artifact_bucket = aws_s3_bucket.artifact.id
    artifact_key    = aws_s3_object.source.key
    artifact_sha256 = local.artifact_sha256
    compose_version = local.compose_version
    compose_sha256  = local.compose_sha256
    buildx_version  = local.buildx_version
    buildx_sha256   = local.buildx_sha256
    grafana_bind    = var.grafana_cidr == null ? "127.0.0.1" : "0.0.0.0"
  })

  metadata_options {
    http_endpoint               = "enabled"
    http_tokens                 = "required"
    http_put_response_hop_limit = 1 # Only host bootstrap/SSM need credentials; bridged containers intentionally do not.
    instance_metadata_tags      = "disabled"
  }

  credit_specification {
    cpu_credits = "standard"
  }

  root_block_device {
    volume_size           = 16
    volume_type           = "gp3"
    encrypted             = true
    delete_on_termination = true
  }

  tags = { Name = var.project_name }

  depends_on = [aws_s3_object.source, aws_iam_role_policy.artifact_read,
    aws_iam_role_policy_attachment.ssm, aws_route_table_association.public,
    aws_vpc_security_group_egress_rule.https, aws_vpc_security_group_egress_rule.http,
  aws_vpc_security_group_egress_rule.dns_udp, aws_vpc_security_group_egress_rule.dns_tcp]
}
