# Verified learning workspace deployment

Verified December 7, 2026. **[Open BotArena](http://44.201.52.242)** (HTTP).

The current release has three logo-free pages: a minimal Home, a Python Workspace with its results, and a separate explanatory Guide. The top bar contains only Home, Workspace and Guide.

| Item | Deployed value |
| --- | --- |
| AWS profile / region | Local named profile / `us-east-1` |
| Instance | `i-01d3f37f55faffe44`, `t3.small` |
| CPU mode | Standard after a bounded temporary bootstrap burst |
| AMI | `ami-0703bfb5ad27af657` (Amazon Linux 2023, x86_64) |
| Existing subnet | `subnet-03fe38e8cd04eb095` (read only) |
| Security group | `sg-0e743b7ecbfe1a5ef` (HTTP 80 only) |
| Runtime | FastAPI + SQLite, Prometheus, Grafana in Docker Compose |
| Browser runtime | Bundled CodeMirror + Pyodide 0.29.3, no package CDN |
| Release SHA256 | `2566b378d9723143f4f3b4bb91497afbac77d6d0f9d7450f61bb587f1e826aed` |

Public health, workspace metadata, seeded single/20-market/daily data, metrics and the 13-group real browser workflow pass. Browser checks execute edited Python, verify results, test endless-loop Stop, syntax diagnostics, drafts, downloads and mobile layouts. The final header contains no Results tab, logo or decorative panel grips. Home and Guide load no editor or Python runtime; drafts survive navigation, and leaving Workspace stops an active worker. EC2 bootstrap reports service health independently of the restricted SSM management path.

Monitoring binds loopback. The student's IAM user cannot inspect/send SSM commands, and private dashboard access is not claimed as verified. Use the running [local Grafana dashboard](http://127.0.0.1:3001/d/arena-course) for the course demonstration. The application uses the instance role only for its configured deployment and management tasks.

The deployed archive is preserved under ignored `artifacts/arena-course-deployed.tar.gz`; Terraform state and account-specific variables remain private under `infra/`. Keep state until teardown. Final documentation updates do not modify the deployed archive.

Verify public server behavior again:

```sh
AWS_PROFILE=your-course-profile ./scripts/aws_deploy.sh verify
.venv/bin/python scripts/smoke_course.py --url http://44.201.52.242 --public
```

The first command checks server readiness and actual market preparation. The browser command separately checks Python execution; client returns are not trusted server-side metrics. Only generated market data is requested by the workspace, and bot drafts remain in the browser.

This disposable single-host demo uses HTTP and synthetic data. Its IP can change after stop/start, and remote database/monitoring data is lost on replacement or destruction. AWS compute, storage, IPv4 and applicable transfer charges continue while provisioned. Temporary bootstrap CPU bursts were restored to standard, recorded in ignored `artifacts/pages-credit-mode.json`.

After grading, run from the project directory:

```sh
AWS_PROFILE=your-course-profile ./scripts/aws_deploy.sh destroy
```

Review Terraform's confirmation. Teardown deletes the owned instance/root disk, artifact bucket, IAM and security resources. It preserves the existing VPC/subnet and all local project data. The GitHub Actions workflow validates branches independently of the running AWS deployment.
