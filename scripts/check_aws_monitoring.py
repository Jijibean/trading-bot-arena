"""Prove anonymous Grafana monitors the selected app, using real scrape data.

No AWS credentials are needed. The only app mutation prepares one synthetic
market batch. Dashboard/data-source writes must be denied to anonymous visitors.
"""

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import time
import urllib.error
import urllib.parse

from check_stack import metric_value, request, require, wait_for


def verify(app_url, grafana_url):
    app_url, grafana_url = app_url.rstrip('/'), grafana_url.rstrip('/')
    require(request(app_url + '/healthz') == {'status': 'ok'}, 'App is unhealthy')
    require(wait_for(grafana_url + '/api/health')['database'] == 'ok', 'Grafana is unhealthy')
    dashboard = request(grafana_url + '/api/dashboards/uid/arena-course')
    require(dashboard['meta'].get('canEdit') is False, 'Anonymous dashboard editing is enabled')
    require(dashboard['meta'].get('canSave') is False, 'Anonymous dashboard saving is enabled')
    source = request(grafana_url + '/api/datasources/uid/arena-prometheus')
    require(source['url'] == 'http://prometheus:9090', 'Grafana is not using its Compose Prometheus')
    proxy = grafana_url + '/api/datasources/proxy/uid/arena-prometheus'

    def query(expression):
        result = request(proxy + '/api/v1/query?' + urllib.parse.urlencode({'query': expression}))
        require(result.get('status') == 'success', 'Prometheus query failed')
        return result['data']['result']

    targets = request(proxy + '/api/v1/targets')['data']['activeTargets']
    arena = [row for row in targets if row['labels'].get('job') == 'arena']
    require(len(arena) == 1 and arena[0]['health'] == 'up', 'AWS app scrape is not healthy')
    require(arena[0]['scrapeUrl'] == 'http://app:8000/metrics', 'Scrape must use the deployed Compose app')
    up = query('up{job="arena"}')
    require(len(up) == 1 and float(up[0]['value'][1]) == 1, 'Availability query is not up')
    last_scrape = datetime.fromisoformat(arena[0]['lastScrape'].replace('Z', '+00:00'))
    require((datetime.now(timezone.utc) - last_scrape).total_seconds() < 30,
            'App scrape is stale')
    start = metric_value(request(app_url + '/metrics'), 'process_start_time_seconds')
    scraped_start = float(query('process_start_time_seconds{job="arena"}')[0]['value'][1])
    require(abs(start - scraped_start) < .01, 'Dashboard is observing a different app process')

    values = query('sum(tba_market_batches_total{job="arena"})')
    baseline = float(values[0]['value'][1]) if values else 0
    request(app_url + '/api/markets', {'market': 'sideways', 'kind': 'single'})
    deadline = time.monotonic() + 35
    observed = baseline
    while time.monotonic() < deadline:
        values = query('sum(tba_market_batches_total{job="arena"})')
        observed = float(values[0]['value'][1]) if values else 0
        if observed >= baseline + 1:
            break
        time.sleep(1)
    require(observed >= baseline + 1, 'Generated AWS traffic never appeared in Prometheus')
    rules = request(proxy + '/api/v1/rules')['data']['groups']
    alerts = [rule for group in rules for rule in group['rules'] if rule.get('name') == 'ArenaUnavailable']
    require(len(alerts) == 1 and alerts[0]['health'] == 'ok', 'Availability rule is missing or unhealthy')

    # These are the actual save endpoints. A successful request would be a failure.
    denied = {}
    for path, body in [('/api/dashboards/db', {'dashboard': {'title': 'Permission probe', 'uid': 'permission-probe'}, 'overwrite': False}),
                       ('/api/datasources', {'name': 'Permission probe', 'type': 'prometheus', 'access': 'proxy', 'url': 'http://prometheus:9090'})]:
        try:
            request(grafana_url + path, body)
        except urllib.error.HTTPError as exc:
            require(exc.code in (401, 403), f'Unexpected write denial: {path}: {exc.code}')
            denied[path] = exc.code
        else:
            raise AssertionError(f'Anonymous write unexpectedly succeeded: {path}')
    return {'verified_at': datetime.now(timezone.utc).isoformat(), 'app_url': app_url,
            'grafana_url': grafana_url, 'dashboard_panels': len(dashboard['dashboard']['panels']),
            'anonymous_can_edit': False, 'anonymous_can_save': False,
            'scrape_url': arena[0]['scrapeUrl'], 'scrape_health': arena[0]['health'],
            'last_scrape': arena[0]['lastScrape'], 'app_process_start': start,
            'scraped_process_start': scraped_start, 'market_batches_before': baseline,
            'market_batches_after': observed, 'availability_alert': alerts[0]['state'],
            'anonymous_write_status': denied}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--app-url', required=True)
    parser.add_argument('--grafana-url', required=True)
    parser.add_argument('--report')
    args = parser.parse_args()
    evidence = verify(args.app_url, args.grafana_url)
    if args.report:
        path = Path(args.report)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(evidence, indent=2) + '\n')
    print(json.dumps(evidence, indent=2))
