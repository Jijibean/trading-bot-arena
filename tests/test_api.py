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


def test_round_returns_market_and_owner():
    body = {"seed": 42, "bots": [{"name": "a", "owner": "evan", "strategy": "momentum"}]}
    data = client.post("/api/round", json=body).json()
    assert len(data["prices"]) == 2000
    assert data["results"][0]["owner"] == "evan"


def test_pages_load():
    for path, text in [("/", "A small lab for trading ideas."), ("/workspace", "Bot editor"), ("/guide", "How the simulator works"), ("/legacy", "Bot editor"), ("/how-it-works", "How the simulator works"), ("/get-started", "Bot editor")]:
        res = client.get(path)
        assert res.status_code == 200
        assert text in res.text


def test_static_files_served():
    for name in ["style.css", "arena.js"]:
        assert client.get(f"/static/{name}").status_code == 200
