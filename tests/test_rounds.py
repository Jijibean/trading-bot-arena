from fastapi.testclient import TestClient

from main import app

client = TestClient(app)


def test_arena_round_is_saved():
    data = client.post("/api/round", json={"seed": 11}).json()
    assert data["id"] == 1
    rounds = client.get("/api/rounds").json()
    assert len(rounds) == 1
    assert rounds[0]["seed"] == 11
    assert rounds[0]["bots"] == 3
    top = next(r for r in data["results"] if r["strategy"] != "buy_and_hold")
    assert rounds[0]["winner"] == top["name"]


def test_practice_round_is_not_saved():
    client.post("/api/round", json={"bots": [{"name": "a", "strategy": "momentum"}]})
    assert client.get("/api/rounds").json() == []


def test_rounds_are_newest_first():
    for seed in (1, 2, 3):
        client.post("/api/round", json={"seed": seed})
    assert [r["seed"] for r in client.get("/api/rounds").json()] == [3, 2, 1]


def test_rounds_limit():
    for seed in range(5):
        client.post("/api/round", json={"seed": seed})
    assert len(client.get("/api/rounds?limit=2").json()) == 2


def test_get_round_replays_same_market_and_results():
    first = client.post("/api/round", json={"seed": 99}).json()
    replay = client.get(f"/api/rounds/{first['id']}").json()
    assert replay["prices"] == first["prices"]
    assert replay["results"] == first["results"]
    assert replay["market_return_pct"] == first["market_return_pct"]


def test_past_round_keeps_deleted_bot():
    bot_id = client.post("/api/bots", json={"name": "Ghost", "strategy": "momentum"}).json()["id"]
    round_id = client.post("/api/round", json={"seed": 5}).json()["id"]
    client.delete(f"/api/bots/{bot_id}")
    names = [r["name"] for r in client.get(f"/api/rounds/{round_id}").json()["results"]]
    assert "Ghost" in names


def test_missing_round_gives_404():
    assert client.get("/api/rounds/12345").status_code == 404
