"""Behavioral checks for reproducible markets, daily fairness and bounded work."""
from datetime import date
import json
from pathlib import Path

from fastapi.testclient import TestClient
from prometheus_client.parser import text_string_to_metric_families
import pytest

import main
from arena import db
from arena.experiments import VERSION, daily_challenge, market_prices
from arena.leaderboard import backtest

client = TestClient(main.app)


def post(**changes):
    return client.post('/api/test', json={'strategy':'momentum', 'lookback':35, **changes})


def metric(name, **labels):
    return sum(sample.value for family in text_string_to_metric_families(client.get('/metrics').text)
               for sample in family.samples if sample.name == name
               and all(sample.labels.get(k) == v for k, v in labels.items()))


@pytest.mark.parametrize('market', ['bull','bear','sideways'])
def test_fixed_market_version_matches_portable_reference(market):
    fixture = json.loads((Path(__file__).parent/'fixtures/markets-v1.json').read_text())
    assert fixture['version'] == VERSION
    prices = market_prices(42, market)
    assert len(prices) == 2000 and all(p > 0 for p in prices)
    assert prices == market_prices(42, market)
    reference = fixture['markets'][market]
    assert [prices[0], prices[1], prices[-1]] == pytest.approx(reference['prices'], abs=1e-8)
    result = backtest('momentum', {'lookback':35}, prices)
    assert result['return_pct'] == pytest.approx(reference['strategy_return_pct'], abs=1e-8)
    assert backtest('buy_and_hold',{},prices)['return_pct'] == pytest.approx(reference['benchmark_return_pct'], abs=1e-8)


def test_market_modes_express_different_conditions():
    for seed in range(42,62):
        bull, bear, sideways = [market_prices(seed,m) for m in ['bull','bear','sideways']]
        assert bull[-1] > 100 and bear[-1] < 100
        assert 90 < sideways[-1] < 110
    assert market_prices(42,'bull') != market_prices(43,'bull')


def test_robustness_uses_twenty_distinct_paired_markets_without_saving():
    response = post(kind='robustness',market='sideways')
    assert response.status_code == 200
    body = response.json()
    assert body == post(kind='robustness',market='sideways').json()
    assert body['seeds'] == list(range(42,62))
    assert len(body['runs']) == body['summary']['markets'] == 20
    runs = body['runs']
    for row in runs:
        prices = market_prices(row['seed'], 'sideways')
        expected = backtest('momentum',{'lookback':35},prices)['return_pct']
        benchmark = backtest('buy_and_hold',{},prices)['return_pct']
        assert row['return_pct'] == expected
        assert row['benchmark_return_pct'] == benchmark
        assert row['excess_pct'] == pytest.approx(expected - benchmark)
    wins = sum(row['excess_pct'] > 1e-9 for row in runs)
    assert body['summary']['wins'] == wins
    assert body['summary']['win_rate_pct'] == wins * 5
    assert sum(body['summary'][key] for key in ['wins','ties','losses']) == 20
    assert db.status_counts() == {'rounds':0,'bots':0}


def test_daily_challenge_uses_server_snapshot_and_rejects_yesterday(monkeypatch):
    today = daily_challenge(date(2026,12,7))
    yesterday = daily_challenge(date(2026,12,6))
    assert today == daily_challenge(date(2026,12,7))
    assert today['seed'] != yesterday['seed']
    assert today['timezone'] == 'UTC' and today['next_at'] == '2026-12-08T00:00:00+00:00'
    monkeypatch.setattr(main,'daily_challenge',lambda:today)
    assert client.get('/api/challenge').json() == today
    assert post(kind='daily',challenge_id=yesterday['id']).status_code == 409
    assert post(kind='daily').status_code == 409
    wrong_market = next(m for m in ['bull','bear','sideways'] if m != today['market'])
    body = post(kind='daily',challenge_id=today['id'],market=wrong_market).json()
    assert body['challenge'] == today
    assert body['seeds'] == [today['seed']] and body['market'] == today['market']
    assert body == post(kind='daily',challenge_id=today['id'],market='bull').json()


def test_daily_date_is_utc_and_not_the_host_timezone(monkeypatch):
    import arena.experiments as experiments
    from datetime import datetime,timezone
    class Clock:
        @classmethod
        def now(cls,tz):
            assert tz is timezone.utc
            return datetime(2026,12,8,0,0,1,tzinfo=timezone.utc)
    monkeypatch.setattr(experiments,'datetime',Clock)
    # Keep datetime.combine available for next_at construction.
    Clock.combine = staticmethod(datetime.combine)
    assert experiments.daily_challenge()['date'] == '2026-12-08'


@pytest.mark.parametrize('changes', [
    {'strategy':'custom'}, {'strategy':'buy_and_hold'}, {'market':'anything'},
    {'kind':'unlimited'}, {'lookback':201}, {'lookback':4}, {'lookback':20.5},
    {'lookback':True}, {'strategy':'breakout','lookback':5},
    {'samples':100000}, {'seed':99}, {'code':'print(1)'},
])
def test_work_cannot_be_expanded_or_code_uploaded(changes):
    assert post(**changes).status_code == 422


def test_concurrency_lock_is_shared_and_released_after_failure(monkeypatch):
    main.ROUND_LOCK.acquire()
    try:
        assert post().status_code == 409
        assert client.post('/api/round',json={'seed':42}).status_code == 409
    finally:
        main.ROUND_LOCK.release()
    def fail(*args):
        raise RuntimeError('test failure')
    monkeypatch.setattr(main,'run_test',fail)
    with pytest.raises(RuntimeError):
        post()
    assert main.ROUND_LOCK.acquire(blocking=False)
    main.ROUND_LOCK.release()


def test_feature_metrics_and_structured_log_describe_real_work(caplog):
    before = metric('tba_tests_total',kind='robustness',market='bear',strategy='momentum')
    markets = metric('tba_test_markets_total',market='bear',strategy='momentum')
    with caplog.at_level('INFO',logger='arena.experiments'):
        response = post(kind='robustness',market='bear')
    assert response.status_code == 200
    assert metric('tba_tests_total',kind='robustness',market='bear',strategy='momentum') == before + 1
    assert metric('tba_test_markets_total',market='bear',strategy='momentum') == markets + 20
    event = json.loads(next(r.message for r in caplog.records if r.name == 'arena.experiments'))
    assert event['event'] == 'simulation_completed' and event['markets'] == 20
    assert event['duration_ms'] > 0
    for family in text_string_to_metric_families(client.get('/metrics').text):
        for sample in family.samples:
            if sample.name.startswith('tba_test'):
                assert not {'seed','date','challenge_id'} & sample.labels.keys()


def test_cross_origin_and_nonfinite_test_inputs_are_rejected():
    assert client.post('/api/test',json={},headers={'Origin':'https://unrelated.example'}).status_code == 403
    assert client.post('/api/test',content='{"lookback":NaN}',headers={'Content-Type':'application/json'}).status_code == 422
