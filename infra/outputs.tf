output "account_id" {
  description = "Expected account captured in the reviewed plan."
  value       = var.expected_account_id
}

output "instance_id" {
  description = "EC2 managed node for Session Manager."
  value       = aws_instance.demo.id
}

output "app_url" {
  description = "HTTP-only synthetic-data course demo; address can change after stop/start."
  value       = "http://${aws_instance.demo.public_ip}"
}

output "region" {
  value = var.aws_region
}

output "grafana_url" {
  description = "Read-only Grafana when grafana_cidr enables ingress; null when private."
  value       = var.grafana_cidr == null ? null : "http://${aws_instance.demo.public_ip}:3001/d/arena-course"
}

output "ami_id" {
  description = "Record this AMI ID in tfvars for an exact OS-image replay."
  value       = aws_instance.demo.ami
}

output "artifact_sha256" {
  description = "Course source hash verified by the host before extraction."
  value       = local.artifact_sha256
}

output "grafana_tunnel" {
  description = "Run with your explicitly selected AWS_PROFILE and the Session Manager plugin installed."
  value       = "aws --region ${var.aws_region} ssm start-session --target ${aws_instance.demo.id} --document-name AWS-StartPortForwardingSession --parameters '{\"portNumber\":[\"3001\"],\"localPortNumber\":[\"3001\"]}'"
}
