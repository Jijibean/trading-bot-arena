from fastapi.testclient import TestClient

from main import app

client = TestClient(app)

BOT = {"name": "Zoom", "owner": "evan", "strategy": "momentum", "params": {"lookback": 30}}


def test_add_bot_saves_full_params():
    res = client.post("/api/bots", json=BOT)
    assert res.status_code == 201
    data = res.json()
    assert data["name"] == "Zoom"
    assert data["params"]["lookback"] == 30
    assert "max_position" in data["params"]
    assert [b["name"] for b in client.get("/api/bots").json()] == ["Zoom"]


def test_duplicate_name_gives_409():
    client.post("/api/bots", json=BOT)
    res = client.post("/api/bots", json={**BOT, "name": "zoom"})
    assert res.status_code == 409


def test_house_name_gives_409():
    res = client.post("/api/bots", json={**BOT, "name": "HouseMomentum"})
    assert res.status_code == 409


def test_bad_params_give_422():
    res = client.post("/api/bots", json={**BOT, "params": {"lookback": 99999}})
    assert res.status_code == 422


def test_unknown_strategy_gives_422():
    res = client.post("/api/bots", json={**BOT, "strategy": "magic"})
    assert res.status_code == 422


def test_buy_and_hold_cannot_be_saved():
    res = client.post("/api/bots", json={**BOT, "strategy": "buy_and_hold", "params": {}})
    assert res.status_code == 422


def test_saved_bot_plays_in_round():
    client.post("/api/bots", json=BOT)
    data = client.post("/api/round", json={"seed": 7}).json()
    names = {r["name"] for r in data["results"]}
    assert "Zoom" in names
    assert "HouseMomentum" in names
    assert len(data["results"]) == 5


def test_round_without_saved_bots_has_house_bots():
    data = client.post("/api/round", json={"seed": 7}).json()
    assert len(data["results"]) == 4


def test_delete_bot():
    bot_id = client.post("/api/bots", json=BOT).json()["id"]
    assert client.delete(f"/api/bots/{bot_id}").status_code == 204
    assert client.get("/api/bots").json() == []
    assert client.delete(f"/api/bots/{bot_id}").status_code == 404
