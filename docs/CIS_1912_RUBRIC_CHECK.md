# CIS 1912 requirement check

Reviewed against all three pages of the supplied **CIS 1912 Final Project** PDF on December 7, 2026. The requirements below are the assignment's deliverables; the longer technology list in the PDF provides examples, not a requirement to implement every service.

| Requirement | Project evidence |
| --- | --- |
| An accessible project hosted on AWS | The EC2 app and current URL are recorded in [DEPLOYMENT.md](DEPLOYMENT.md). |
| At least four distinct configured tools or practices | Dockerfile, Docker Compose, Terraform, Prometheus and Grafana are five core topics. GitHub Actions CI and the Makefile are two additional configured practices. Each has its own source/configuration. |
| Reproducibility | Dependency pins and lockfiles, normalized release archives, pinned container images, Terraform, provisioned dashboards and CI. |
| Portability | The app runs in Docker on Apple Silicon and on x86_64 Linux in AWS/CI; the browser runs bundled Pyodide. |
| Observability | HTTP/market preparation metrics, Prometheus scrape targets and availability rule, Grafana panels and health endpoints. |
| A short writeup for each topic explaining its pillars | Sections 1–7 of [the writeup](CIS_1912_WRITEUP.md) explicitly name the supported pillars. |
| Explain what must be done without the approach and its problems | Each topic paragraph describes the manual alternative and the mistakes or drift it creates. |
| A distinct problem and an alternative for each topic | Each paragraph explains the problem addressed and names an alternative tool or practice. |
| Keep the product small; emphasize deployment and developer experience | One synthetic-data app, three pages, one EC2 host and one Compose stack. No brokerage integration or separate orchestration platform. |

## Deployment and monitoring evidence

The previous release had bootstrap health evidence but no verified remote dashboard access. This is now resolved: the [public AWS Viewer dashboard](http://100.58.225.61:3001/d/arena-course) and [timestamped verification report](evidence/aws-monitoring-verification.json) prove live monitoring of the deployed app. All checks below passed. Local screenshots alone would not establish AWS monitoring.

- Match the AWS app's process-start metric to the process seen by Prometheus through Grafana.
- Prepare a real synthetic market batch on AWS and observe the corresponding scraped counter increment.
- Confirm the app scrape is healthy and the availability rule is loaded.
- Confirm anonymous dashboard and datasource writes are rejected.
- Save the check's timestamped JSON and an actual screenshot of the AWS dashboard.

The committed evidence includes the [AWS overview](evidence/aws-grafana-overview.png) and [market-preparation panels](evidence/aws-grafana-market-metrics.png). The report records a healthy fresh scrape, the same app process-start metric, a real counter increase from 17 to 18, and HTTP 403 for both write attempts. The app's real-browser workflow, 144 Python tests and three Terraform mock-plan scenarios also pass. This is a requirements assessment, not a prediction of the instructor's grade.

## Scope and claims

The rubric does not require Kubernetes, ECR, TLS, multiple regions, email alerts or every listed technology. They are not claimed here. The availability rule detects an outage in Prometheus; no external notification receiver is configured. A configured rule is not evidence of a delivered email. Email delivery would be an additional topic and would not replace proof that the deployed app is being scraped.

CI checks the application and release packaging; Terraform deployment and live AWS checks are separate. HTTP and single-instance operation are documented limitations. The public app's IP can change on replacement, and the host's data is disposable. The final submission should contain the current app URL, dashboard URL and writeup; the resources must remain running for grading and should be destroyed afterward.
