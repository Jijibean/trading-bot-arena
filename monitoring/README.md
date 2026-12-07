# Course monitoring

`make up` starts the course app, Prometheus and Grafana. A one-shot helper copies
the generated Grafana admin secret into a protected named volume; the servers
themselves all run as nonroot users. `make down` preserves named volumes.

| Service | Local address | Container UID |
| --- | --- | --- |
| Arena | http://127.0.0.1:8780 | 10001 |
| Prometheus | http://127.0.0.1:9091 | 65534 |
| Grafana | http://127.0.0.1:3001/d/arena-course | 472 |

Grafana opens as an anonymous read-only Viewer. The dashboard and data source are
provisioned from files. The random admin password stays in the generated
`data/grafana-admin-password` file (0600); it is never embedded in configuration
or printed by setup. Its container copy is owned by UID472 and mode0400.

The AWS override replaces the app's binding with port80 on all interfaces.
Terraform's optional `grafana_cidr` opens only port3001 and sets Grafana's host
binding. The deployed course demo opts into a public anonymous Viewer dashboard;
the default remains private. Prometheus always stays on loopback. AWS Grafana
hides the login form and disables basic authentication, sign-up and viewer edits.
No external alert delivery or HTTPS endpoint is configured here. Current links
and actual verification evidence are in [the deployment record](../docs/DEPLOYMENT.md).

## Metrics and interpretation

- `tba_rounds_total`: successful rounds, including manual, practice and scheduled runs.
- `tba_bot_runs_total{strategy}` and `tba_bots_halted_total{strategy}`: strategy-level counters.
- `tba_round_duration_seconds`: computation histogram; `tba_round_bots`: histogram of completed round sizes (dashboard shows its cumulative mean).
- `tba_http_requests_total{method,route,status}` and `tba_http_request_duration_seconds{method,route}`: request count/latency on normalized routes. `/metrics` is excluded.
- Standard Python/process metrics include memory and garbage collections.

The dashboard uses real counters. Rates need multiple scrapes and traffic;
empty error series can mean no errors have occurred. App counters reset on app
restart, while Prometheus retains its observations in a named volume for7days.

`ArenaUnavailable` becomes active when `up{job="arena"} == 0` remains true for
one minute. It is visible in Prometheus. There is no Alertmanager/notification
receiver, so this is a configured detection rule, not a claim of delivered alerts.

## Validation

Run `make check-config` for Python/static and Compose validation. Run
`make check` against the live Docker stack; it prepares seeded market batches,
checks their counter increment, confirms the Prometheus app target is up, and
reads Grafana dashboard permissions without credentials.

Validate Prometheus syntax and the alert's timing:

```sh
docker compose exec -T prometheus promtool check config /etc/prometheus/prometheus.yml
docker run --rm --entrypoint /bin/promtool \
  -v "$PWD/monitoring/prometheus:/tests:ro" \
  prom/prometheus:v3.5.0@sha256:63805ebb8d2b3920190daf1cb14a60871b16fd38bed42b857a3182bc621f4996 \
  test rules /tests/alerts.test.yml
```

The GitHub workflow runs tests, configuration validation, an image build and a
container/browser smoke. It does not publish an image or deploy AWS. Completed
results are visible in [GitHub Actions](https://github.com/Jijibean/trading-bot-arena/actions).

`scripts/check_aws_monitoring.py` verifies live monitoring without AWS credentials:
it matches the app's process-start metric to the scraped process, prepares one
synthetic market batch, waits for its counter to appear in Prometheus through
Grafana, checks the availability rule and confirms anonymous save requests return
401/403. It saves timestamped JSON evidence with `--report`.
