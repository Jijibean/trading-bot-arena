from fastapi.testclient import TestClient
import pytest

import main
from arena.workspace import STARTERS
from arena.sandbox import check_source
from arena.experiments import daily_challenge,market_prices

client=TestClient(main.app)


def test_workspace_starters_are_real_valid_python():
    data=client.get('/api/workspace').json()
    assert data['max_position']==100 and data['fee_bps']==2
    assert 'fake prices' in data['explanation']
    assert {s['id'] for s in data['starters']}=={'momentum','mean_reversion','breakout'}
    for starter in data['starters']:
        check_source(starter['code'])


def test_browser_data_batch_matches_original_reproducible_markets():
    response=client.post('/api/markets',json={'market':'sideways','kind':'robustness'})
    assert response.status_code==200
    data=response.json()
    assert data['seeds']==list(range(42,62))
    assert len(data['markets'])==20
    for row in data['markets']:
        assert row['prices']==market_prices(row['seed'],'sideways')


def test_browser_daily_is_server_selected():
    daily=client.get('/api/challenge').json()
    assert client.post('/api/markets',json={'kind':'daily','challenge_id':'yesterday'}).status_code==409
    body=client.post('/api/markets',json={'kind':'daily','challenge_id':daily['id'],'market':'bear'}).json()
    assert body['seeds']==[daily['seed']] and body['market']==daily['market']


@pytest.mark.parametrize('body',[{'code':'print(1)'},{'samples':10000},{'kind':'unlimited'},{'market':'invalid'}])
def test_browser_data_endpoint_accepts_no_code_or_unbounded_work(body):
    assert client.post('/api/markets',json=body).status_code==422


def test_python_runner_csp_is_scoped_to_wasm_and_self():
    policy=client.get('/').headers['content-security-policy']
    assert "'wasm-unsafe-eval'" in policy
    assert "worker-src 'self'" in policy
    assert "'unsafe-eval'" not in policy
