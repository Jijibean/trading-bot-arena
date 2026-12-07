# CIS 1912 Final Project: BotArena

## Project and hosted deliverable

BotArena is a small learning lab for Python trading rules. **Home** introduces the idea, **Workspace** contains the code editor and test results, and **Guide** explains exactly what the simulator does. A learner edits a `decide(prices, position, state)` function, tests it on generated prices, and compares its return with buy-and-hold. The product uses synthetic data and places no real trades.

**AWS submission URL:** [BotArena](http://44.201.52.242), verified December 7, 2026. [DEPLOYMENT.md](DEPLOYMENT.md) records the deployed host and cleanup commands. The same FastAPI application, Prometheus and Grafana run locally and on one AWS EC2 instance through Docker Compose.

The application stays small so the main engineering work is reproducible environments, deployment and observability. Five core configured topics satisfy the requirement for at least four distinct tools or practices.

| DevOps pillar | What demonstrates it |
| --- | --- |
| Reproducibility | Pinned runtime/dependency versions, npm lockfile, verified browser-runtime checksums, seeded markets, numerical reference tests, normalized release archives and Terraform plans |
| Portability | The same containerized server on Apple Silicon locally and x86_64 AWS; Python bots run through a self-hosted browser runtime |
| Observability | Readiness checks, real HTTP and market-preparation counters/duration, application logs, an availability rule and a provisioned Grafana dashboard |

## 1. Dockerfile — Reproducibility and Portability

The Dockerfile packages FastAPI and exact Python dependencies on a digest-pinned Python base image, runs as a nonroot user, and defines a readiness check. This makes the runtime consistent between the Mac and EC2. Without this approach, Python, OS dependencies and startup commands would be installed separately on every machine, causing version drift and setup errors. A virtual environment with manual OS configuration was an alternative, but would not package the OS environment. Evidence: [Dockerfile](../Dockerfile), [requirements-runtime.txt](../requirements-runtime.txt).

## 2. Docker Compose — Reproducibility and Portability

Compose defines the application, Prometheus and Grafana together, including service networking, startup health dependencies, named volumes, secret-file handling and log rotation. An AWS override publishes app HTTP while leaving monitoring on loopback. Without Compose, multiple manual `docker run` commands would need matching ports, volumes and networking every time, making environments inconsistent. Shell scripts or Kubernetes were alternatives; Compose fits this single-host project. Evidence: [compose.yaml](../compose.yaml), [compose.aws.yaml](../compose.aws.yaml). [Compose application model](https://docs.docker.com/compose/intro/compose-application-model/).

## 3. Terraform — Reproducibility and Portability

Terraform defines the EC2 instance, security rules, private release bucket and scoped instance role. The selected account reuses an existing public subnet because its VPC quota is full; existing routing is read only. A normalized source archive is addressed by SHA256, and bootstrap verifies the checksum before starting the stack. Without IaC, these console settings and resource dependencies would be recreated and tracked manually, risking inconsistent rebuilds and forgotten resources. CloudFormation was an alternative. Evidence: [infra/](../infra/), [package_course.py](../scripts/package_course.py). [Terraform overview](https://developer.hashicorp.com/terraform/intro).

## 4. Prometheus — Observability

Prometheus scrapes real HTTP metrics and market-data preparation counts and duration, with bounded labels for test type and market mode. The existing preset API also records its simulation metrics. Browser bot execution is tested independently: a prepared market batch is not claimed as a verified browser result. A one-minute unavailability rule detects failed scrapes. Without metrics, trends would be inferred from individual logs and requests would be timed manually. CloudWatch metrics were an alternative. No external alert receiver is configured. Evidence: [metrics.py](../arena/metrics.py), [Prometheus configuration](../monitoring/prometheus/). [Prometheus overview](https://prometheus.io/docs/introduction/overview/).

## 5. Grafana provisioning — Observability and Reproducibility

The datasource and dashboard are provisioned from files, with panels for availability, requests, market preparation, memory and existing simulation activity. Anonymous access is read only, and the admin password is generated privately. Without provisioning, dashboards and queries would be recreated by hand after installation, risking lost or inconsistent monitoring. Prometheus's expression browser or CloudWatch dashboards were alternatives. Evidence: [Grafana configuration](../monitoring/grafana/). [Grafana provisioning](https://grafana.com/docs/grafana/latest/administration/provisioning/).

## Supporting developer experience and validation

The Makefile exposes setup, startup and verification commands. GitHub Actions defines unit tests, an editor rebuild from pinned npm dependencies, browser-runtime checksum validation, an image build from the exact release archive, container checks and a real browser workflow. This replaces a manual testing checklist with repeatable commands; another CI provider was an alternative. The workflow runs on pushes and pull requests; its results are recorded in the repository Actions tab.

The Python suite has 144 passing tests. Browser checks exercise real edited Python, all starter strategies, robustness and daily tests, local draft recovery, syntax diagnostics, Stop, downloads and responsive layouts. Native and browser numerical comparisons check portability. [VALIDATION.md](../VALIDATION.md) records the completed checks and evidence.

## How the application works and how to demonstrate it

The server generates 2,000 price ticks per sample. The browser runs the edited Python in a disposable worker using bundled Pyodide. At each tick, the bot sees only earlier prices and returns a target position; trades fill at the next tick, include a 2 bps fee, and respect position and risk limits. The Guide explains the accounting, benchmark and simplified assumptions.

Open Workspace, run an example, then change it to return `0` and observe a zero-return bot. Restore the example and try the 20-market test and UTC daily challenge. Navigate to Guide to explain the results. Separately, run `make up`, make a request to the Docker app at port 8780, and inspect local Grafana at port 3001 to see the server metrics change.

## Deployment limits and cleanup

Only app HTTP is public. Cloud monitoring binds loopback; the student's SSM management permissions are restricted, so the local dashboard is used for demonstration. No TLS, high availability, centralized logging or external alert delivery is claimed. The instance and its data are disposable. AWS charges continue until teardown; [DEPLOYMENT.md](DEPLOYMENT.md) provides the verified address, operating commands and cleanup procedure.
