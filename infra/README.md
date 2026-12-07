# One-instance course deployment

This directory prepares an AWS copy of the small Trading Bot Arena: the same Docker Compose app, Prometheus and Grafana used locally. Creating these files, provider initialization, validation and mock tests do not create AWS resources. A real AWS plan and deployment require the intended course account to be selected and authenticated.

## What Terraform creates

- By default, one dedicated VPC, public subnet, Internet Gateway, route table and security group. If `existing_subnet_id` selects an existing public subnet, Terraform only reads that subnet/VPC and creates a new demo security group; it does not create or alter the existing VPC, gateway, routes or route associations. HTTP port 80 is public by default for grading. Optional `grafana_cidr` ingress permits read-only dashboard access on port 3001; there is no SSH rule or public Prometheus port.
- One Amazon Linux 2023 x86_64 `t3.small` with standard CPU credits, IMDSv2 required, metadata hop limit1, and an encrypted 16 GB gp3 root volume. Containers do not need AWS credentials; the host uses its instance profile for bootstrap and SSM.
- One private S3 artifact bucket with public access blocked, ACLs disabled, AES256 server-side encryption and a TLS-only bucket policy. The EC2 role can `GetObject` only the exact content-addressed release object, alongside the AWS-managed `AmazonSSMManagedInstanceCore` policy for management. There are no static credentials on the instance.
- A source archive uploaded before launch. Its SHA256 appears in the object key and is verified on the host before extraction. The same check protects the pinned Compose v2.40.3 and Buildx v0.19.3 plugin downloads. Buildx is installed explicitly because the Amazon Linux Docker package can bundle an older incompatible version.

The host installs Docker and compatible pinned build plugins, starts SSM, downloads and verifies the archive, generates the Grafana admin password into a root-owned 0600 file, and runs `compose.yaml` plus `compose.aws.yaml` under systemd. The Compose init helper copies the password into a private volume readable by Grafana's nonroot service account. Neither the password nor AWS access keys appear in Terraform variables, state, user data or source archives. Prometheus binds host loopback only. Grafana defaults to loopback; setting `grafana_cidr` both opens its security-group rule and sets `GRAFANA_BIND_ADDRESS=0.0.0.0` in the service. Anonymous access remains Viewer, and the AWS override disables basic authentication and hides the login form.

An existing subnet must already have Internet Gateway routing and working VPC DNS; the demo instance explicitly requests its own public IPv4 address. This option addresses a full VPC quota without changing unrelated networking. DNS egress is derived from the selected VPC's CIDR. Only the IAM instance profile uses the `aws.untagged` provider alias, avoiding `TagInstanceProfile` in student accounts that allow profile creation but deny profile tagging. The alias retains the same region/account guard and grants no additional permissions; all other resources retain course tags.

## Local validation

```bash
./scripts/aws_deploy.sh package
./scripts/aws_deploy.sh validate
```

`package` writes `artifacts/arena-course.tar.gz` and its checksum using the allowlisted course sources. `.git`, credentials, `.env`, virtual environments, data, artifacts, terminal assets and advanced modules are excluded. `validate` initializes the pinned AWS provider, checks formatting and configuration, and runs mocked Terraform plans for dedicated and existing-network modes, including both provider aliases. The mock assertions check instance sizing, CPU credits, metadata settings, encrypted storage, HTTP ingress, private artifacts, the release hash and absence of managed network resources in existing-subnet mode. They make no AWS API calls and do not prove that a real account permits deployment.

## Choose the account before planning

No helper chooses a default/work account or starts sign-in automatically. Supply the course profile explicitly:

```bash
export AWS_PROFILE=your-course-profile
export AWS_REGION=us-east-1
./scripts/aws.sh --version
./scripts/aws.sh sts get-caller-identity
```

Check that the reported account and ARN belong to the intended course account. If the session is expired, account/profile choice and sign-in remain a separate step. For profiles using AWS CLI sign-in, the named-profile command is `./scripts/aws.sh login --profile "$AWS_PROFILE"`; an agent must obtain explicit approval before invoking it. Existing IAM Identity Center profiles retain their established `sso login --profile "$AWS_PROFILE"` workflow. No authentication or profile configuration is changed by this project. [AWS CLI sign-in](https://docs.aws.amazon.com/signin/latest/userguide/command-line-sign-in.html).

The AWS wrapper adds Homebrew's expat library path only for its own macOS process and disables the pager. It leaves your AWS config and selected profile unchanged. Terraform uses the same exported profile; the helper records the STS account as `expected_account_id`, which the provider uses to prevent a saved plan being applied to another account.

## Review, deploy and verify

```bash
./scripts/aws_deploy.sh plan
# Review the terminal plan and infra/course.tfplan first.
./scripts/aws_deploy.sh apply
./scripts/aws_deploy.sh verify
```

`plan` packages the source and saves a local 0600 plan; it does not apply it. Only an explicit `apply` invocation submits the reviewed saved plan. `verify` attempts SSM inspection, checks public `/healthz`, prepares single/20-market/daily market batches, and confirms real metrics. If SSM inspection is denied, it reports private management as unverified and continues with independent public checks. It saves actual results under `artifacts/aws-health.json`, `aws-workspace-checks.json` and `aws-metrics.prom`. The separate monitoring check below verifies Grafana's scrape and permissions.

Outputs include `app_url`, `instance_id`, `region`, the resolved `ami_id`, account ID and artifact SHA256. The default AMI is resolved from AWS's public AL2023 SSM parameter at plan time. To replay the same OS image, copy the resolved AMI into `infra/terraform.tfvars` using `terraform.tfvars.example`; the selected AMI must exist in the deployment region. OS packages are installed from that AMI's repositories. [AL2023 image selection](https://docs.aws.amazon.com/linux/al2023/ug/ec2.html).

When a deployment role needs a policy specific to the real reviewed plan, render the plan to an owner-only JSON file and use deterministic policy generation rather than granting a broad administrator policy:

```bash
umask 077
terraform -chdir=infra show -json course.tfplan > infra/course.plan.json
uvx iam-policy-autopilot@latest generate-policies \
  "$PWD/infra/course.plan.json" --region "$AWS_REGION" --pretty
```

Review generated permissions with the account administrator; the generation command does not upload or attach policies. Plan files are local, ignored by Git, and should stay private.

## Monitoring and troubleshooting

For public read-only grading, set `grafana_cidr = "0.0.0.0/0"` in your private tfvars, then review and apply a new plan. Use a `/32` instead to restrict access, or `null` for private access. Terraform outputs `grafana_url`; the current URL and live evidence are recorded in [DEPLOYMENT.md](../docs/DEPLOYMENT.md). Prometheus stays private in all modes. Public Grafana offers anonymous dashboard and metric-query access, not dashboard or datasource administration. No credentials need to cross this HTTP-only demo connection.

Verify that Grafana is observing the actual app and rejects anonymous writes:

```bash
.venv/bin/python scripts/check_aws_monitoring.py \
  --app-url "$(terraform -chdir=infra output -raw app_url)" \
  --grafana-url "$(terraform -chdir=infra output -raw app_url):3001" \
  --report artifacts/aws-monitoring-verification.json
```

The check generates one synthetic market batch and waits for its counter to be scraped. It also matches the app's process-start metric, checks target/alert health, and requires dashboard and datasource save requests to return 401/403.

Install the local [Session Manager plugin](https://docs.aws.amazon.com/systems-manager/latest/userguide/session-manager-working-with-install-plugin.html) before opening tunnels:

```bash
./scripts/aws_monitor.sh grafana      # http://127.0.0.1:3001
./scripts/aws_monitor.sh prometheus   # http://127.0.0.1:9091
./scripts/aws_monitor.sh shell        # keyless management shell
```

Keep the tunnel process running while viewing the dashboard. Grafana's provisioned anonymous Viewer cannot edit dashboards; no admin password is needed to view it. To inspect bootstrap, use the SSM shell and run `sudo journalctl -u arena-compose.service`, `sudo tail -n80 /var/log/cloud-init-output.log`, and `sudo docker compose --project-directory /opt/arena --project-name arena -f /opt/arena/compose.yaml -f /opt/arena/compose.aws.yaml ps`. Do not print or copy the Grafana password into logs. [Session Manager port forwarding](https://docs.aws.amazon.com/systems-manager/latest/userguide/session-manager-working-with-sessions-start.html#sessions-start-port-forwarding).

The deployed student's IAM user cannot inspect SSM status, start sessions or send commands, so these management paths have not been verified for that user. No extra IAM grants were added. Public Grafana verification does not require SSM. Cloud-init also sends service health results to the EC2 console; `ec2 get-console-output --instance-id INSTANCE_ID --latest` provides independent bootstrap evidence. The verified deployment record is in [../docs/DEPLOYMENT.md](../docs/DEPLOYMENT.md).

## Cost, data and teardown

This disposable demo incurs EC2, EBS, public IPv4, S3 and applicable data-transfer charges while provisioned. It is not claimed to be free-tier eligible. Standard CPU credits avoid unlimited-mode surplus charges but can throttle a sustained load. Check current pricing in your region. [EC2 standard CPU credits](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/burstable-performance-instances-standard-mode.html).

User data runs on initial boot. Changing the source archive changes user data and replaces the EC2 instance; the replacement loses the instance's named-volume SQLite and monitoring data. The public IP can also change after stop/start. The class demo uses shared synthetic data and HTTP; no TLS or production high availability is claimed.

After grading, explicitly run:

```bash
./scripts/aws_deploy.sh destroy
```

Terraform asks for confirmation. Destroy deletes this dedicated instance/root disk, source bucket and newly created resources; remote demo data is intentionally disposable. The default dedicated network is removed, while any selected existing subnet, VPC, routes and gateway are preserved. It does not remove your local project, local databases or local Terraform state files. Retain state until teardown completes so resources remain tracked.

## Bootstrap portability checks

Source extraction explicitly uses umask022 so nonroot app and Grafana processes can traverse0755 source directories; umask077 is restored before secret generation. The packaged release is also the input to the CI image build. Bootstrap waits for all service healthchecks and sends service output to the EC2 console as well as journald, so failures remain diagnosable if a course IAM user lacks SSM access.
