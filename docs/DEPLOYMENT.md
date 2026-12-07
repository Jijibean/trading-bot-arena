# Verified learning workspace deployment

Verified December 7, 2026. **[Open BotArena](http://100.58.225.61)** (HTTP).

The current release has three logo-free pages: a minimal Home, a Python Workspace with its results, and a separate explanatory Guide. The top bar contains only Home, Workspace and Guide.

| Item | Deployed value |
| --- | --- |
| AWS profile / region | Local named profile / `us-east-1` |
| Instance | `i-0a74e74009cd86eaa`, `t3.small` |
| CPU mode | Standard after a bounded temporary bootstrap burst |
| AMI | `ami-0703bfb5ad27af657` (Amazon Linux 2023, x86_64) |
| Existing subnet | `subnet-03fe38e8cd04eb095` (read only) |
| Security group | `sg-0e743b7ecbfe1a5ef` (HTTP 80 and read-only Grafana 3001) |
| Runtime | FastAPI + SQLite, Prometheus, Grafana in Docker Compose |
| Browser runtime | Bundled CodeMirror + Pyodide 0.29.3, no package CDN |
| Release SHA256 | `7e47713633056b8e0badb540eb960b8d1aa0ffb781b3aaa2884e68c0457a0c09` |

Public health, workspace metadata, seeded single/20-market/daily data, metrics and the 13-group real browser workflow pass. Browser checks execute edited Python, verify results, test endless-loop Stop, syntax diagnostics, drafts, downloads and mobile layouts. The final header contains no Results tab, logo or decorative panel grips. Home and Guide load no editor or Python runtime; drafts survive navigation, and leaving Workspace stops an active worker. EC2 bootstrap reports service health independently of the restricted SSM management path.

**[Public AWS Grafana dashboard](http://100.58.225.61:3001/d/arena-course)** requires no login and grants anonymous Viewer access. Prometheus remains on host loopback and scrapes the AWS app through Compose service DNS. The live [verification report](evidence/aws-monitoring-verification.json) matches the scraped process-start metric to the app, observes a synthetic market request increase the counter from 17 to 18, confirms a fresh healthy scrape and availability rule, and records 403 responses for anonymous dashboard and datasource save attempts. [Overview screenshot](evidence/aws-grafana-overview.png) and [market metrics screenshot](evidence/aws-grafana-market-metrics.png) show the actual AWS dashboard. Private SSM management is still restricted; it is not needed for this verification.

The deployed archive is preserved under ignored `artifacts/arena-course-deployed.tar.gz`; Terraform state and account-specific variables remain private under `infra/`. Keep state until teardown. Final documentation updates do not modify the deployed archive.

Verify public server behavior again:

```sh
AWS_PROFILE=your-course-profile ./scripts/aws_deploy.sh verify
.venv/bin/python scripts/smoke_course.py --url http://100.58.225.61 --public
.venv/bin/python scripts/check_aws_monitoring.py \
  --app-url http://100.58.225.61 --grafana-url http://100.58.225.61:3001 \
  --report artifacts/aws-monitoring-verification.json
```

The first command checks server readiness and actual market preparation. The browser command separately checks Python execution; client returns are not trusted server-side metrics. Only generated market data is requested by the workspace, and bot drafts remain in the browser.

This disposable single-host demo uses HTTP and synthetic data. Its IP can change after stop/start, and remote database/monitoring data is lost on replacement or destruction. AWS compute, storage, IPv4 and applicable transfer charges continue while provisioned. Temporary bootstrap CPU bursts were restored to standard, recorded in ignored `artifacts/public-monitoring-standard-credit.json` and confirmed through EC2's credit-specification API.

After grading, run from the project directory:

```sh
AWS_PROFILE=your-course-profile ./scripts/aws_deploy.sh destroy
```

Review Terraform's confirmation. Teardown deletes the owned instance/root disk, artifact bucket, IAM and security resources. It preserves the existing VPC/subnet and all local project data. The GitHub Actions workflow validates branches independently of the running AWS deployment.
