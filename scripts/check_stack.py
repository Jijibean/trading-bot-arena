"""Validate course configuration or exercise real app/monitoring endpoints.

Runtime checks validate real market batches. Browser/Python execution is tested separately. No
credentials, fabricated results, AWS changes or external alerts are involved.
"""

import argparse
import json
from pathlib import Path
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def request(url, body=None):
    headers = {"Content-Type": "application/json"} if body is not None else {}
    data = json.dumps(body).encode() if body is not None else None
    with OPENER.open(urllib.request.Request(url, data=data, headers=headers), timeout=60) as response:
        content = response.read().decode()
        return json.loads(content) if "json" in response.headers.get("Content-Type", "") else content


def wait_for(url, timeout=60):
    deadline = time.monotonic() + timeout
    error = None
    while time.monotonic() < deadline:
        try:
            return request(url)
        except (OSError, ValueError) as exc:
            error = exc
            time.sleep(.5)
    raise AssertionError(f"Timed out waiting for {url}: {error}")


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def yaml_file(path):
    try:
        import yaml
    except ImportError:
        raise AssertionError("Install requirements-dev.txt to validate YAML.") from None
    class Loader(yaml.SafeLoader):
        pass
    Loader.add_constructor("!override", lambda loader, node: loader.construct_sequence(node))
    return yaml.load((ROOT / path).read_text(), Loader=Loader)


def static_checks():
    compose = yaml_file("compose.yaml")
    services = compose["services"]
    require({"app", "prometheus", "grafana"} <= set(services), "Missing a core service")
    require(services["app"]["user"] == "10001:10001", "App must be nonroot UID10001")
    require(services["app"]["environment"]["ARENA_MODE"] == "public", "Container must use bounded public demo mode")
    for name, port in [("app", "8780"), ("prometheus", "9091"), ("grafana", "3001")]:
        service = services[name]
        require(service["ports"][0].startswith("127.0.0.1:"), f"{name} must bind loopback in local Compose")
        require(port in service["ports"][0], f"Unexpected default {name} port")
        require(service.get("read_only") is True, f"{name} filesystem must be read-only apart from volumes")
        require(service.get("restart") == "unless-stopped", f"{name} restart policy missing")
        require(service.get("logging", {}).get("options", {}).get("max-size") == "10m", f"{name} log rotation missing")
    for name in ["prometheus", "grafana", "grafana-secret-init"]:
        require(re.search(r"@sha256:[0-9a-f]{64}$", services[name]["image"]), f"{name} image must be digest pinned")
    require("@sha256:" in (ROOT / "Dockerfile").read_text(), "Python base image must be digest pinned")
    grafana = services["grafana"]["environment"]
    require(grafana["GF_AUTH_ANONYMOUS_ORG_ROLE"] == "Viewer", "Anonymous Grafana must be read-only Viewer")
    require(grafana["GF_USERS_VIEWERS_CAN_EDIT"] == "false", "Viewer editing must be disabled")
    require("GF_SECURITY_ADMIN_PASSWORD" not in grafana, "No inline Grafana admin password")
    require(grafana["GF_SECURITY_ADMIN_PASSWORD__FILE"] == "/run/secrets/grafana_admin_password", "Grafana must read a secret file")
    require(set(compose["volumes"]) >= {"app-data", "prometheus-data", "grafana-data", "grafana-secret"}, "Named persistence volumes missing")
    aws = yaml_file("compose.aws.yaml")
    require(aws["services"]["app"]["ports"] == ["0.0.0.0:80:8000"], "AWS override must replace only the app binding")
    require(set(aws["services"]) == {"app", "grafana"}, "Only Grafana may opt into an additional AWS binding")
    require(aws["services"]["grafana"]["ports"] == ["${GRAFANA_BIND_ADDRESS:-127.0.0.1}:3001:3000"], "AWS Grafana must remain private unless explicitly enabled")
    require(aws["services"]["grafana"]["environment"]["GF_AUTH_BASIC_ENABLED"] == "false", "AWS Grafana must disable basic authentication")
    require(aws["services"]["grafana"]["environment"]["GF_AUTH_DISABLE_LOGIN_FORM"] == "true", "AWS Grafana must hide interactive login")
    prometheus = yaml_file("monitoring/prometheus/prometheus.yml")
    job = next(j for j in prometheus["scrape_configs"] if j["job_name"] == "arena")
    require(job["static_configs"][0]["targets"] == ["app:8000"], "Scraper must address app by service DNS")
    rules = yaml_file("monitoring/prometheus/alerts.yml")["groups"][0]["rules"]
    require(any(r["expr"] == 'up{job="arena"} == 0' and r["for"] == "1m" for r in rules), "One-minute availability alert missing")
    dashboard = json.loads((ROOT / "monitoring/grafana/dashboards/arena.json").read_text())
    require(dashboard["editable"] is False, "Provisioned dashboard must not be editable")
    queries = " ".join(t["expr"] for panel in dashboard["panels"] for t in panel.get("targets", []))
    for metric in ["tba_rounds_total", "tba_bot_runs_total", "tba_bots_halted_total", "tba_round_duration_seconds", "tba_round_bots", "tba_http_requests_total", "tba_http_request_duration_seconds", "tba_market_batches_total", "tba_market_batch_duration_seconds"]:
        require(metric in queries, f"Dashboard does not query {metric}")
    for path in (ROOT / "monitoring").rglob("*.yml"):
        yaml_file(path.relative_to(ROOT))
    yaml_file(".github/workflows/ci.yml")
    runtime = (ROOT / "requirements-runtime.txt").read_text().splitlines()
    packages = [line.strip().lower() for line in runtime if line.strip() and not line.startswith("#")]
    require(all("==" in line for line in packages), "Runtime dependencies must be version pinned")
    require(not any(line.startswith(("pytest", "playwright", "httpx")) for line in packages), "Development dependencies leaked into runtime")
    from package_course import source_files
    names = [name for name, _ in source_files()]
    require(not any(name.startswith(("data/", ".git/", ".env", "static/terminal")) or Path(name).name in {"research.py", "research_store.py", "copilot.py", "terminal_api.py"} for name in names), "Deployment package includes local/advanced content")
    print(f"PASS static configuration: {len(services)} services, {len(dashboard['panels'])} real-metric panels, {len(names)} deployment files")


def metric_value(text, name):
    values = []
    for line in text.splitlines():
        if line.startswith(name + " ") or line.startswith(name + "{"):
            values.append(float(line.split()[-1]))
    return sum(values)


def app_checks(base):
    require(wait_for(base + "/healthz") == {"status": "ok"}, "Healthcheck response changed")
    config = request(base + "/api/config")
    require(config.get("public_demo") is True, "Docker smoke expects public demo mode")
    require(config.get("custom_code_enabled") is False and config.get("terminal_enabled") is False,
            "Public demo must disable uploaded Python and optional terminal")
    workspace = request(base + "/api/workspace")
    require(len(workspace["starters"]) == 3 and workspace["max_position"] == 100, "Editor workspace metadata is missing")
    require("fake prices" in workspace["explanation"], "Workspace must explain synthetic markets")
    before = metric_value(request(base + "/metrics"), "tba_market_batches_total")
    body = {"market":"sideways"}
    single = request(base + "/api/markets", {**body,"kind":"single"})
    robust = request(base + "/api/markets", {**body,"kind":"robustness"})
    challenge = request(base + "/api/challenge")
    daily = request(base + "/api/markets", {**body,"kind":"daily","challenge_id":challenge["id"]})
    require(single["version"] == "markets-v1" and single["seeds"] == [42], "Single market lost its reproducible version")
    require(robust["seeds"] == list(range(42,62)) and len(robust["markets"]) == 20, "Robustness did not prepare twenty fixed markets")
    require(all(len(row["prices"]) == 2000 and min(row["prices"]) > 0 for row in robust["markets"]), "Market prices are missing or invalid")
    require(daily["seeds"] == [challenge["seed"]] and daily["market"] == challenge["market"], "Daily market differs from published challenge")
    after = request(base + "/metrics")
    require(metric_value(after,"tba_market_batches_total") >= before+3, "Market preparation counter did not advance")
    require("tba_market_batch_duration_seconds_count" in after, "Market preparation duration is missing")
    require(request(base+"/api/ops")["status"] == "ok", "App readiness is unavailable")
    print("PASS app: three starter bots; single/20-market/daily data; real preparation counters. Python executes in the browser.")
    def evidence(batch):
        return {key:batch[key] for key in ["version","kind","market","seeds","challenge"]} | {"markets":len(batch["markets"]),"first_price":batch["markets"][0]["prices"][0],"last_price":batch["markets"][0]["prices"][-1]}
    return {"url":base,"single":evidence(single),"robustness":evidence(robust),"daily":evidence(daily)}


def monitor_checks(prometheus_url, grafana_url):
    wait_for(prometheus_url + "/-/ready")
    deadline = time.monotonic() + 30
    active = []
    while time.monotonic() < deadline:
        active = request(prometheus_url + "/api/v1/targets")["data"]["activeTargets"]
        if any(t["labels"].get("job") == "arena" and t["health"] == "up" for t in active):
            break
        time.sleep(1)
    require(any(t["labels"].get("job") == "arena" and t["health"] == "up" for t in active), "Prometheus has not scraped a healthy app target")
    query = urllib.parse.urlencode({"query": 'up{job="arena"}'})
    values = request(prometheus_url + "/api/v1/query?" + query)["data"]["result"]
    require(values and values[0]["value"][1] == "1", "App availability query is not up")
    rules = request(prometheus_url + "/api/v1/rules")["data"]["groups"]
    require(any(r.get("name") == "ArenaUnavailable" for g in rules for r in g.get("rules", [])), "Prometheus has not loaded availability rule")
    health = wait_for(grafana_url + "/api/health")
    require(health.get("database") == "ok", "Grafana database unhealthy")
    dashboard = request(grafana_url + "/api/dashboards/uid/arena-course")
    require(dashboard["dashboard"]["uid"] == "arena-course", "Provisioned dashboard missing")
    require(dashboard["meta"].get("canEdit") is False, "Anonymous dashboard session can edit")
    print("PASS monitoring: Prometheus target up; one-minute alert loaded; provisioned Grafana dashboard accessible as read-only Viewer")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", help="Save actual test results as JSON for release evidence")
    parser.add_argument("--static", action="store_true")
    parser.add_argument("--runtime", action="store_true")
    parser.add_argument("--app-only", action="store_true")
    parser.add_argument("--app-url", default="http://127.0.0.1:8780")
    parser.add_argument("--prometheus-url", default="http://127.0.0.1:9091")
    parser.add_argument("--grafana-url", default="http://127.0.0.1:3001")
    args = parser.parse_args()
    try:
        if args.static or not (args.runtime or args.app_only):
            static_checks()
        if args.runtime or args.app_only:
            report = app_checks(args.app_url.rstrip("/"))
            if args.report:
                destination = Path(args.report)
                destination.parent.mkdir(parents=True,exist_ok=True)
                destination.write_text(json.dumps(report,indent=2)+"\n")
        if args.runtime:
            monitor_checks(args.prometheus_url.rstrip("/"), args.grafana_url.rstrip("/"))
    except (AssertionError, OSError, ValueError, KeyError) as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        raise SystemExit(1)
