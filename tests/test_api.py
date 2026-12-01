from fastapi.testclient import TestClient

from main import app

client = TestClient(app)


def test_healthz():
    assert client.get("/healthz").json() == {"status": "ok"}


def test_round_returns_ranked_bots():
    body = {"seed": 42, "bots": [
        {"name": "a", "strategy": "momentum"},
        {"name": "b", "strategy": "mean_reversion"},
    ]}
    res = client.post("/api/round", json=body)
    assert res.status_code == 200
    assert res.json()["seed"] == 42
    assert [r["rank"] for r in res.json()["results"]] == [1, 2]


def test_seed_is_random_when_not_given():
    body = {"bots": [{"name": "a", "strategy": "momentum"}]}
    seeds = {client.post("/api/round", json=body).json()["seed"] for _ in range(5)}
    assert len(seeds) > 1


def test_bad_params_give_422():
    body = {"bots": [{"name": "a", "strategy": "momentum", "params": {"lookback": 99999}}]}
    assert client.post("/api/round", json=body).status_code == 422


def test_home_page_loads():
    assert "Trading Bot Arena" in client.get("/").text


def test_metrics_count_rounds():
    body = {"seed": 1, "bots": [{"name": "a", "strategy": "momentum"}]}
    client.post("/api/round", json=body)
    text = client.get("/metrics").text
    assert "tba_rounds_total" in text
    assert 'tba_bot_runs_total{strategy="momentum"}' in text
