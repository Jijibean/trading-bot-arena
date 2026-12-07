mock_provider "aws" {
  mock_data "aws_availability_zones" {
    defaults = { names = ["us-east-1a"] }
  }
  mock_data "aws_partition" {
    defaults = { partition = "aws" }
  }
  mock_data "aws_iam_policy_document" {
    # The mock provider does not run this otherwise-local JSON builder.
    defaults = { json = "{\"Version\":\"2012-10-17\",\"Statement\":[]}" }
  }
  mock_data "aws_subnet" {
    defaults = { vpc_id = "vpc-0123456789abcdef0" }
  }
  mock_data "aws_vpc" {
    defaults = { cidr_block = "172.31.0.0/16" }
  }
}

mock_provider "aws" {
  alias = "untagged"
}

run "course_plan_is_one_hardened_demo" {
  command = plan
  providers = {
    aws          = aws
    aws.untagged = aws.untagged
  }
  variables {
    aws_region          = "us-east-1"
    expected_account_id = "123456789012"
    ami_id              = "ami-0123456789abcdef0"
    artifact_path       = "tests/fixture.txt"
    existing_subnet_id  = null
    grafana_cidr        = null
  }

  assert {
    condition     = aws_instance.demo.instance_type == "t3.small" && aws_instance.demo.credit_specification[0].cpu_credits == "standard"
    error_message = "The course default must be a small instance with standard CPU credits."
  }
  assert {
    condition     = aws_instance.demo.metadata_options[0].http_tokens == "required" && aws_instance.demo.metadata_options[0].http_put_response_hop_limit == 1
    error_message = "Host credentials need IMDSv2; bridged app containers must not inherit them."
  }
  assert {
    condition     = aws_instance.demo.root_block_device[0].encrypted && aws_instance.demo.root_block_device[0].delete_on_termination
    error_message = "The disposable root disk must be encrypted and removed on teardown."
  }
  assert {
    condition     = aws_vpc_security_group_ingress_rule.http.from_port == 80 && aws_vpc_security_group_ingress_rule.http.to_port == 80
    error_message = "The app must use HTTP; SSM handles management."
  }
  assert {
    condition     = length(aws_vpc_security_group_ingress_rule.grafana) == 0
    error_message = "Grafana must remain private without an explicit CIDR opt-in."
  }
  assert {
    condition     = aws_s3_bucket_public_access_block.artifact.block_public_acls && aws_s3_bucket_public_access_block.artifact.block_public_policy && aws_s3_bucket_public_access_block.artifact.ignore_public_acls && aws_s3_bucket_public_access_block.artifact.restrict_public_buckets
    error_message = "The source bucket must block all public access."
  }
  assert {
    condition     = aws_s3_object.source.key == "releases/${filesha256("tests/fixture.txt")}/arena-course.tar.gz"
    error_message = "Source releases must be addressed by the content SHA256."
  }
  assert {
    condition     = length(aws_vpc.arena) == 1 && length(aws_subnet.public) == 1 && length(aws_internet_gateway.arena) == 1 && length(aws_route_table.public) == 1 && length(aws_route_table_association.public) == 1
    error_message = "Default mode must still create the dedicated network."
  }
  assert {
    condition     = aws_vpc_security_group_egress_rule.dns_udp.cidr_ipv4 == "10.42.0.2/32" && aws_vpc_security_group_egress_rule.dns_tcp.cidr_ipv4 == "10.42.0.2/32"
    error_message = "The dedicated VPC DNS resolver must match its CIDR."
  }
}

run "public_dashboard_is_opt_in" {
  command = plan
  providers = {
    aws          = aws
    aws.untagged = aws.untagged
  }
  variables {
    expected_account_id = "123456789012"
    ami_id              = "ami-0123456789abcdef0"
    artifact_path       = "tests/fixture.txt"
    existing_subnet_id  = "subnet-0123456789abcdef0"
    grafana_cidr        = "0.0.0.0/0"
  }
  assert {
    condition     = length(aws_vpc_security_group_ingress_rule.grafana) == 1 && aws_vpc_security_group_ingress_rule.grafana[0].cidr_ipv4 == "0.0.0.0/0" && aws_vpc_security_group_ingress_rule.grafana[0].from_port == 3001 && aws_vpc_security_group_ingress_rule.grafana[0].to_port == 3001
    error_message = "The explicit public opt-in must expose only Grafana's port."
  }
}

run "existing_network_is_read_only" {
  command = plan
  providers = {
    aws          = aws
    aws.untagged = aws.untagged
  }
  variables {
    aws_region          = "us-east-1"
    expected_account_id = "123456789012"
    ami_id              = "ami-0123456789abcdef0"
    artifact_path       = "tests/fixture.txt"
    existing_subnet_id  = "subnet-0123456789abcdef0"
  }

  assert {
    condition     = length(aws_vpc.arena) == 0 && length(aws_subnet.public) == 0 && length(aws_internet_gateway.arena) == 0 && length(aws_route_table.public) == 0 && length(aws_route_table_association.public) == 0
    error_message = "Existing subnet mode must not create or manage a VPC, subnet, gateway or route table."
  }
  assert {
    condition     = aws_instance.demo.subnet_id == "subnet-0123456789abcdef0" && aws_security_group.arena.vpc_id == "vpc-0123456789abcdef0"
    error_message = "Only the demo instance and its new security group should use the selected existing network."
  }
  assert {
    condition     = aws_vpc_security_group_egress_rule.dns_udp.cidr_ipv4 == "172.31.0.2/32" && aws_vpc_security_group_egress_rule.dns_tcp.cidr_ipv4 == "172.31.0.2/32"
    error_message = "DNS egress must derive from the selected VPC rather than the dedicated network's hardcoded CIDR."
  }
}
