"""Course demo contracts: small app, useful metrics, and safe public presets."""
import json
import os
from pathlib import Path
import subprocess
import sys

from fastapi.testclient import TestClient
from prometheus_client.parser import text_string_to_metric_families
import pytest

import main
from arena import db

client = TestClient(main.app)


def value(name, labels=None):
    for family in text_string_to_metric_families(client.get('/metrics').text):
        for sample in family.samples:
            if sample.name == name and (labels is None or sample.labels == labels):
                return sample.value
    return 0


def test_prometheus_records_real_rounds_and_strategy_runs():
    before = value('tba_rounds_total')
    before_momentum = value('tba_bot_runs_total', {'strategy': 'momentum'})
    response = client.post('/api/round', json={'seed': 42})
    assert response.status_code == 200
    assert value('tba_rounds_total') == before+1
    assert value('tba_bot_runs_total', {'strategy': 'momentum'}) == before_momentum+1
    assert value('tba_round_duration_seconds_count') > 0
    assert value('tba_round_duration_seconds_sum') > 0
    assert 'text/plain' in client.get('/metrics').headers['content-type']


def test_http_metrics_use_route_templates_and_group_unknown_paths():
    client.get('/api/rounds/34567')
    client.get('/api/rounds/56789')
    client.get('/definitely-not-a-page-34567')
    text = client.get('/metrics').text
    assert 'route="/api/rounds/{round_id}"' in text
    routes = {sample.labels.get('route')
              for family in text_string_to_metric_families(text)
              for sample in family.samples if sample.name.startswith('tba_http_')}
    assert '/api/rounds/34567' not in routes
    assert '/api/rounds/56789' not in routes
    assert '/definitely-not-a-page-34567' not in routes
    assert 'route="unmatched"' in text


def test_health_checks_database_and_ops_exposes_counts(monkeypatch):
    assert client.get('/api/ops').json()['rounds'] == 0
    client.post('/api/bots', json={'name': 'Preset', 'strategy': 'momentum'})
    client.post('/api/round', json={'seed': 5})
    status = client.get('/api/ops').json()
    assert status['bots'] == 1 and status['rounds'] == 1
    assert status['uptime_seconds'] >= 0
    monkeypatch.setattr(db, 'ready', lambda: False)
    assert client.get('/healthz').status_code == 503
    assert client.get('/api/ops').status_code == 503


@pytest.mark.parametrize('seed', [-1, 2**32])
def test_round_seed_bounds(seed):
    assert client.post('/api/round', json={'seed': seed}).status_code == 422


def test_whitespace_bot_names_are_not_saved():
    assert client.post('/api/bots', json={'name': '   ', 'strategy': 'momentum'}).status_code == 422
    assert client.get('/api/bots').json() == []


def test_public_demo_preset_limit_and_custom_rejection(monkeypatch):
    monkeypatch.setattr(main, 'PUBLIC_DEMO', True)
    monkeypatch.setenv('ARENA_MODE', 'public')
    custom = {'name': 'Python', 'strategy': 'custom', 'code': 'def decide(p,x,s): return 0'}
    assert client.post('/api/bots', json=custom).status_code == 403
    assert client.post('/api/round', json={'bots':[custom]}).status_code == 403
    for i in range(20):
        assert client.post('/api/bots', json={'name':f'Preset{i}', 'strategy':'momentum'}).status_code == 201
    assert client.post('/api/bots', json={'name':'OneTooMany', 'strategy':'momentum'}).status_code == 409


def test_public_round_skips_custom_bots_left_in_existing_local_data(monkeypatch):
    db.add_bot('Private Python', '', 'custom', {'max_position':100, 'max_drawdown_pct':20},
               'def decide(p,x,s): return 0')
    monkeypatch.setattr(main, 'PUBLIC_DEMO', True)
    monkeypatch.setenv('ARENA_MODE', 'public')
    assert client.get('/api/bots').json() == []
    response = client.post('/api/round', json={'seed':42})
    assert response.status_code == 200
    assert all(b['strategy'] != 'custom' for b in response.json()['results'])


def test_concurrent_round_attempt_is_recoverable():
    main.ROUND_LOCK.acquire()
    try:
        assert client.post('/api/round', json={'seed':42}).status_code == 409
    finally:
        main.ROUND_LOCK.release()
    assert client.post('/api/round', json={'seed':42}).status_code == 200


def test_named_buy_and_hold_remains_invested_without_strategy_risk_halt():
    from arena.leaderboard import backtest
    from arena.simulator import FEE_BPS
    prices = [100., 100., 90., 80., 70.]
    benchmark = backtest('buy_and_hold', {'max_position':100, 'max_drawdown_pct':1}, prices)
    assert benchmark['halted'] is False
    assert benchmark['trades'] == 1
    assert benchmark['return_pct'] == pytest.approx(-30-FEE_BPS/100)


@pytest.mark.parametrize('mode,terminal', [('local','0'), ('public','1')])
def test_fresh_course_app_does_not_import_or_require_terminal(tmp_path, mode, terminal):
    source = '''
import json,sys
from fastapi.testclient import TestClient
from main import app
client=TestClient(app)
assert client.get('/').status_code==200
assert client.get('/terminal').status_code==404
assert client.get('/api/terminal/bootstrap').status_code==404
assert 'arena.copilot' not in sys.modules
assert 'arena.research' not in sys.modules
assert client.get('/api/config').json()['terminal_enabled'] is False
assert client.get('/healthz').json()=={'status':'ok'}
print(json.dumps(client.get('/api/config').json()))
'''
    env = {**os.environ, 'ARENA_MODE':mode, 'ENABLE_TERMINAL':terminal,
           'DATABASE_URL':'sqlite:///'+str(tmp_path/'course.db'), 'ROUND_INTERVAL_SECONDS':'0'}
    result = subprocess.run([sys.executable,'-c',source],cwd=Path(__file__).resolve().parents[1],
                            env=env,capture_output=True,text=True,timeout=20)
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout.strip().splitlines()[-1])['public_demo'] == (mode=='public')
