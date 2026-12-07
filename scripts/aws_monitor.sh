#!/usr/bin/env bash
set -euo pipefail
project_root="$(cd "$(dirname "$0")/.." && pwd)"
if [[ -z "${AWS_PROFILE:-}" ]]; then
  printf '%s\n' 'Set AWS_PROFILE to the intended course account before opening a session.' >&2
  exit 2
fi
if ! command -v session-manager-plugin >/dev/null 2>&1; then
  printf '%s\n' 'Install the AWS Session Manager plugin locally, then retry. See infra/README.md.' >&2
  exit 127
fi
instance_id="$(terraform -chdir="$project_root/infra" output -raw instance_id)"
region="$(terraform -chdir="$project_root/infra" output -raw region)"
view="${1:-grafana}"
case "$view" in
  grafana) remote_port=3001; local_port="${2:-3001}" ;;
  prometheus) remote_port=9091; local_port="${2:-9091}" ;;
  shell)
    exec "$project_root/scripts/aws.sh" --region "$region" ssm start-session --target "$instance_id"
    ;;
  *) printf '%s\n' 'Usage: ./scripts/aws_monitor.sh {grafana|prometheus|shell} [local-port]' >&2; exit 2 ;;
esac
if [[ ! "$local_port" =~ ^[0-9]{1,5}$ ]] || (( 10#$local_port < 1024 || 10#$local_port > 65535 )); then
  printf '%s\n' 'Choose a local port from 1024 to 65535.' >&2
  exit 2
fi
printf 'Open http://127.0.0.1:%s while this session remains active.\n' "$local_port"
exec "$project_root/scripts/aws.sh" --region "$region" ssm start-session \
  --target "$instance_id" --document-name AWS-StartPortForwardingSession \
  --parameters "{\"portNumber\":[\"$remote_port\"],\"localPortNumber\":[\"$local_port\"]}"
