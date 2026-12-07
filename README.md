# BotArena — learn by writing a bot

BotArena is a practice lab for trading rules. The top navigation has three pages: Home, Workspace and Guide. Home is a minimal introduction; Workspace holds the editor and results; Guide explains the full simulation. It generates a **fake market**, runs your Python bot on those prices, and compares the result with buying and holding. It does not connect to a brokerage, use real prices or place trades.

## What your bot does

A tick is one price update. At each tick the simulator calls:

```python
def decide(prices, position, state):
    return 100
```

`prices` contains earlier prices, `position` is the number of shares currently held, and `state` is a dictionary for your bot's memory. Return a target position: 100 means hold 100 shares, 0 means exit, and -100 means short 100 shares. Returning 100 again keeps the same position rather than buying another 100.

Open `/workspace` and start with momentum, mean reversion or breakout. Read `/guide` for the function API, market types, accounting, risk stop and result definitions. Edit one rule in the Python editor and press **Run bot** or Ctrl/Cmd+Enter. See the result, read the learning guide, then try another idea. Drafts stay in your browser, and you can download `bot.py`.

- **Market modes:** bull, bear or sideways synthetic prices.
- **Robustness:**20 fixed markets, median returns and how often your bot beats buy-and-hold.
- **Daily challenge:** one server-selected market/seed for everyone, changing at midnight UTC.

Python runs in a disposable browser worker using bundled Pyodide; user code is not sent to the new server execution flow. Stop or the execution timeout terminates the worker. Math and statistics are the supported imports. Results include a 2 bps fee, a 100-share position limit and a drawdown stop equal to 20% of starting capital. The learning guide explains these simplifications; simulated success does not establish real-world performance.

## Run locally

```sh
make run    # http://127.0.0.1:8778
make up     # Docker app at http://127.0.0.1:8780 plus monitoring
```

Monitoring starts with `make up`; `make run` starts only the native app. `make stop` stops the native app; `make down` preserves container volumes.

```sh
make test
make check
.venv/bin/python scripts/smoke_course.py
make editor  # rebuild the pinned CodeMirror bundle and verify Pyodide assets
```

The editor and Python runtime are served locally, with no runtime CDN dependency. `npm ci` uses the lockfile; `scripts/vendor_python.py` checks pinned asset hashes. Market generator `markets-v1` fixes the seeds for repeatability. Native and browser numerical comparisons verify the simulator.

## Live app and monitoring links

Verified December 7, 2026: the AWS app and its public, anonymous read-only Grafana dashboard are live. Prometheus scrapes the deployed app every five seconds. A live check matched the app process, generated a synthetic market request, observed its scraped counter increase, and confirmed anonymous dashboard and datasource writes return 403. See the [timestamped evidence](docs/evidence/aws-monitoring-verification.json). Local monitoring separately measures the local Docker app.

| Endpoint | AWS public deployment | Local Docker stack |
| --- | --- | --- |
| App | [BotArena](http://100.58.225.61/) | [BotArena](http://127.0.0.1:8780/) |
| Health | [Health check](http://100.58.225.61/healthz) | [Health check](http://127.0.0.1:8780/healthz) |
| Server metrics | [Prometheus-format metrics](http://100.58.225.61/metrics) | [Prometheus-format metrics](http://127.0.0.1:8780/metrics) |
| Operations status | [Operations JSON](http://100.58.225.61/api/ops) | [Operations JSON](http://127.0.0.1:8780/api/ops) |

Prometheus scrapes every five seconds. Grafana displays server requests, errors, latency and market preparation metrics. Browser-side bot execution is not measured by these server dashboards. The availability rule becomes firing after a failed app scrape persists for one minute; no email or messaging notification receiver is configured.

| Monitoring view | Local Docker stack | AWS public read-only access |
| --- | --- | --- |
| Grafana dashboard | [Operations dashboard](http://127.0.0.1:3001/d/arena-course) | [AWS operations dashboard](http://100.58.225.61:3001/d/arena-course) |
| Prometheus queries | [Query metrics](http://127.0.0.1:9091/query) | [App availability (JSON)](http://100.58.225.61:3001/api/datasources/proxy/uid/arena-prometheus/api/v1/query?query=up) |
| Scrape targets | [Target health](http://127.0.0.1:9091/targets) | [AWS target health (JSON)](http://100.58.225.61:3001/api/datasources/proxy/uid/arena-prometheus/api/v1/targets) |
| Alerts | [Alert state](http://127.0.0.1:9091/alerts) | [AWS alert state (JSON)](http://100.58.225.61:3001/api/datasources/proxy/uid/arena-prometheus/api/v1/alerts) |
| Rules | [Availability rule](http://127.0.0.1:9091/rules) | [AWS availability rule (JSON)](http://100.58.225.61:3001/api/datasources/proxy/uid/arena-prometheus/api/v1/rules) |

AWS Grafana permits anonymous Viewer access without a login. Prometheus itself remains private; the AWS JSON links query it through Grafana's read-only datasource access. SSH and SSM management are not public, and the student profile's SSM permissions remain restricted. Public dashboard verification requires no AWS credentials or tunnel. [Private access and troubleshooting](infra/README.md#monitoring-and-troubleshooting) remain documented separately.

Repeat the live monitoring check:

```sh
.venv/bin/python scripts/check_aws_monitoring.py \
  --app-url http://100.58.225.61 --grafana-url http://100.58.225.61:3001 \
  --report artifacts/aws-monitoring-verification.json
```

[AWS dashboard screenshot](docs/evidence/aws-grafana-overview.png) · [Market metrics screenshot](docs/evidence/aws-grafana-market-metrics.png) · [GitHub Actions](https://github.com/Jijibean/trading-bot-arena/actions).

## Course deliverables

- [DevOps writeup](docs/CIS_1912_WRITEUP.md).
- [PDF rubric check](docs/CIS_1912_RUBRIC_CHECK.md).
- [Verified AWS URL and teardown](docs/DEPLOYMENT.md).
- [Validation evidence](VALIDATION.md).

Docker/Compose package the same app and monitoring on Mac and AWS; Terraform defines the disposable EC2 host. Prometheus measures server requests and market preparation; it does not claim to verify browser-side returns. Grafana is provisioned from files. CI defines unit, packaging, container and real-browser checks and runs on pushes and pull requests. See the repository Actions tab for run results.

App HTTP and anonymous read-only Grafana are public on AWS. Prometheus and management remain private. Access controls and teardown are documented under `infra/`. AWS resources incur charges until destroyed. Previous local data is retained; the workspace does not store your bot on the server.
