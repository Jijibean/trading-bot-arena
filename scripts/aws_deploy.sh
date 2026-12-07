#!/usr/bin/env bash
# Preparation is safe by default. Cloud changes require an explicit apply/destroy.
set -euo pipefail
umask 077
project_root="$(cd "$(dirname "$0")/.." && pwd)"
infra_dir="$project_root/infra"
artifact="$project_root/artifacts/arena-course.tar.gz"
plan_file="$infra_dir/course.tfplan"
action="${1:-plan}"
region="${AWS_REGION:-${AWS_DEFAULT_REGION:-us-east-1}}"

need_profile() {
  if [[ -z "${AWS_PROFILE:-}" ]]; then
    printf '%s\n' 'Select the intended account explicitly: export AWS_PROFILE=your-course-profile' >&2
    printf '%s\n' 'This helper never selects a work account or starts sign-in automatically.' >&2
    exit 2
  fi
  identity="$("$project_root/scripts/aws.sh" --region "$region" sts get-caller-identity \
    --query '{Account:Account,Arn:Arn}' --output json)"
  printf '%s\n' "$identity"
  selected_account="$(python3 -c 'import json,sys; print(json.load(sys.stdin)["Account"])' <<< "$identity")"
}

package() {
  python3 "$project_root/scripts/package_course.py"
  test -s "$artifact" || { printf 'Expected source archive not found: %s\n' "$artifact" >&2; exit 1; }
}

init() {
  terraform -chdir="$infra_dir" init -input=false
}

case "$action" in
  package)
    package
    ;;
  init)
    init
    ;;
  validate)
    terraform -chdir="$infra_dir" init -backend=false -input=false
    terraform -chdir="$infra_dir" fmt -check -recursive
    terraform -chdir="$infra_dir" validate
    terraform -chdir="$infra_dir" test
    ;;
  plan)
    package
    init
    need_profile
    terraform -chdir="$infra_dir" plan -input=false -out="$plan_file" \
      -var="aws_region=$region" -var="artifact_path=$artifact" -var="expected_account_id=$selected_account"
    chmod 0600 "$plan_file"
    printf '\n%s\n' 'Plan saved only. Review it; nothing has been deployed.'
    printf '%s\n' 'To apply this reviewed plan explicitly: ./scripts/aws_deploy.sh apply'
    ;;
  apply)
    need_profile
    test -f "$plan_file" || { printf '%s\n' 'No saved plan. Run ./scripts/aws_deploy.sh plan and review it first.' >&2; exit 2; }
    terraform -chdir="$infra_dir" apply "$plan_file"
    printf '%s\n' 'Deployment submitted. Verify bootstrap: ./scripts/aws_deploy.sh verify'
    ;;
  destroy)
    # Use the recorded deployment region even if the operator's shell changed.
    region="$(terraform -chdir="$infra_dir" output -raw region)"
    need_profile
    deployed_account="$(terraform -chdir="$infra_dir" output -raw account_id)"
    [[ "$selected_account" == "$deployed_account" ]] || { printf '%s\n' 'Selected profile does not match the account in this deployment state.' >&2; exit 2; }
    printf '%s\n' 'Terraform will ask for confirmation. Destroy removes this demo and its remote SQLite/monitoring data.' >&2
    terraform -chdir="$infra_dir" destroy -var="aws_region=$region" -var="artifact_path=$artifact" -var="expected_account_id=$deployed_account"
    ;;
  verify)
    need_profile
    instance_id="$(terraform -chdir="$infra_dir" output -raw instance_id)"
    region="$(terraform -chdir="$infra_dir" output -raw region)"
    app_url="$(terraform -chdir="$infra_dir" output -raw app_url)"
    printf 'Waiting for SSM on %s\n' "$instance_id"
    online=0
    for attempt in $(seq 1 40); do
      if ! ping="$("$project_root/scripts/aws.sh" --region "$region" ssm describe-instance-information \
        --filters "Key=InstanceIds,Values=$instance_id" --query 'InstanceInformationList[0].PingStatus' --output text 2> "$project_root/artifacts/aws-ssm-status.log")"; then
        printf '%s\n' 'The selected user cannot inspect SSM status; continuing with independent public HTTP checks. Private management is not verified.'
        break
      fi
      if [[ "$ping" == Online ]]; then online=1; break; fi
      sleep 5
    done
    if [[ "$online" != 1 ]]; then
      printf '%s\n' 'SSM has not been verified. This does not imply the public app is unhealthy.'
    fi
    mkdir -p "$project_root/artifacts"
    # First boot installs Docker and extracts images on a standard-credit T3.
    curl --fail --silent --show-error --retry 180 --retry-all-errors --retry-delay 5 --max-time 5 \
      "$app_url/healthz" -o "$project_root/artifacts/aws-health.json"
    python3 "$project_root/scripts/check_stack.py" --app-only --app-url "$app_url" \
      --report "$project_root/artifacts/aws-workspace-checks.json"
    curl --fail --silent --show-error --max-time 10 "$app_url/metrics" -o "$project_root/artifacts/aws-metrics.prom"
    printf '%s\n' 'Verified: public health, editor metadata, single/robustness/daily market data and server metrics. Browser Python execution is checked separately. Evidence saved under artifacts/.'
    printf 'Course demo: %s\n' "$app_url"
    ;;
  *)
    printf '%s\n' 'Usage: ./scripts/aws_deploy.sh {package|init|validate|plan|apply|verify|destroy}' >&2
    exit 2
    ;;
esac
