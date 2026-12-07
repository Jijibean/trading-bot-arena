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

[Grafana](http://127.0.0.1:3001/d/arena-course) and [Prometheus](http://127.0.0.1:9091) stay separate from the product UI. `make stop` stops the native app; `make down` preserves container volumes.

```sh
make test
make check
.venv/bin/python scripts/smoke_course.py
make editor  # rebuild the pinned CodeMirror bundle and verify Pyodide assets
```

The editor and Python runtime are served locally, with no runtime CDN dependency. `npm ci` uses the lockfile; `scripts/vendor_python.py` checks pinned asset hashes. Market generator `markets-v1` fixes the seeds for repeatability. Native and browser numerical comparisons verify the simulator.

## Course deliverables

- [DevOps writeup](docs/CIS_1912_WRITEUP.md).
- [Verified AWS URL and teardown](docs/DEPLOYMENT.md).
- [Validation evidence](VALIDATION.md).

Docker/Compose package the same app and monitoring on Mac and AWS; Terraform defines the disposable EC2 host. Prometheus measures server requests and market preparation; it does not claim to verify browser-side returns. Grafana is provisioned from files. CI defines unit, packaging, container and real-browser checks and runs on pushes and pull requests. See the repository Actions tab for run results.

Only app HTTP is public on AWS. Private monitoring/SSM restrictions and teardown are documented under `infra/`. AWS resources incur charges until destroyed. Previous local data is retained; the workspace does not store your bot on the server.
