# CIS 1912 validation evidence

## Current three-page release

- **144 Python tests pass**, with one upstream Starlette test-client deprecation warning.
- Main navigation is exactly **Home, Workspace, Guide**, with one active tab per route. Results stay in Workspace; the former sidebar and help modal are removed.
- Home is a minimal introduction. Home and Guide load no editor/runtime or automatic API work. Guide explains generated prices, target positions, inputs/state, next-tick fills, fees, risk stops, benchmark, test types, medians, win rates and simplified assumptions.
- The real CodeMirror/Pyodide workspace retains all three starters, edited code execution, single/20-market/daily tests, local drafts, downloads, error diagnostics, charts and Stop.
- Thirteen real-browser workflow groups pass in isolated local/public modes, in Docker, and on AWS. They cover the new navigation and explanatory pages, actual Python results, repeated samples, UTC daily locking, draft persistence through Home, endless-loop Stop, syntax-line highlighting, recovery/download and responsive 375px/landscape layouts. No JavaScript errors or external network requests were observed.
- A separate browser check navigates away during an endless run and returns to an idle editor with the exact draft preserved.

## Reproducibility and portability

- CodeMirror is built from exact npm versions and a lockfile. Seven self-hosted Pyodide 0.29.3 runtime/license assets totaling 12,315,136 bytes have pinned SHA256/size checks. No runtime CDN or NumPy wheel is used.
- Twenty-one worker tests cover bounded inputs, AST checks, fees, risk stops, benchmark behavior, invalid results, diagnostics, fresh per-market state and numerical agreement.
- Actual browser Python and native Python match all three starter bots across 20 sideways samples within 1e-8 tolerance. Execution runs in a disposable browser worker, with 20/30-second limits for normal/robustness runs and a separate 60-second startup limit. Stop terminates the worker.
- The 54-file release includes Home, Workspace, Guide, the editor, worker/runtime, licenses and build sources. It excludes credentials, local data, Git history, node_modules and tests. Archive metadata is normalized; the boot process checks its SHA256.

## Server and observability

- Native app: 127.0.0.1:8778. Docker app: 127.0.0.1:8780. Prometheus: 127.0.0.1:9091. Grafana: 127.0.0.1:3001.
- Container checks pass for workspace metadata, single/20-market/daily data preparation and actual request/latency counters. Workspace code is not submitted to the server; the public legacy server-code endpoint remains disabled.
- Prometheus scrapes a healthy target, loads a one-minute unavailability rule and records real server work. Prepared data is not represented as a verified browser execution or trusted browser return.
- Grafana provisions 14 read-only panels. Current workspace panels show market batches by type and preparation latency. Existing preset APIs retain their own simulation metrics. No external alert receiver or centralized log aggregator is claimed.

## AWS verification

**Live URL: http://100.58.225.61**, `us-east-1`, instance `i-0a74e74009cd86eaa`, December 7, 2026.

Public readiness/data/metrics checks and the 13-group real browser workflow pass. The deployment uses standard CPU credits after a bounded temporary bootstrap burst. The [AWS Grafana dashboard](http://100.58.225.61:3001/d/arena-course) is public with anonymous Viewer access. A fresh app scrape, matching process-start metric, a real market counter increment from 17 to 18, a healthy availability rule, and HTTP 403 for anonymous dashboard/datasource saves are recorded in [the verification report](docs/evidence/aws-monitoring-verification.json). Actual AWS dashboard screenshots are committed under [docs/evidence/](docs/evidence/). Prometheus and host management stay private; restricted SSM access is not claimed as verified.

Release SHA256: `7e47713633056b8e0badb540eb960b8d1aa0ffb781b3aaa2884e68c0457a0c09`.

Latest ignored evidence: `artifacts/public-monitoring-pytest.log`, `public-monitoring-browser.log`, `public-monitoring-console.log`, `public-monitoring-verify.log`, `public-monitoring-standard-credit.json`, `aws-workspace-checks.json`, and `arena-course-deployed.tar.gz`. The sanitized monitoring report and AWS Grafana screenshots are committed under `docs/evidence/`.

## CI and documentation

GitHub Actions defines unit tests, pinned editor rebuild, Python asset checks, a package-based image build, container checks and the real browser workflow. Workflow results are recorded in the repository Actions tab. `docs/CIS_1912_WRITEUP.md` explains five core topics plus CI and the Makefile, with their pillars, problems and alternatives. `docs/CIS_1912_RUBRIC_CHECK.md` maps the full PDF requirements to evidence. `docs/DEPLOYMENT.md` records operations and cleanup.

Existing local databases are untouched. Browser drafts stay on that device/origin; download `bot.py` to retain a portable copy.
