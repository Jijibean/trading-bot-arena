from fastapi.testclient import TestClient

from arena import db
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


CUSTOM = {
    "name": "Coder",
    "owner": "evan",
    "strategy": "custom",
    "params": {"max_position": 50},
    "code": "def decide(prices, position, state):\n    return 50 if prices[-1] > prices[0] else -50\n",
}


def test_upload_custom_bot():
    res = client.post("/api/bots", json=CUSTOM)
    assert res.status_code == 201
    assert res.json()["strategy"] == "custom"
    assert "code" not in res.json()
    assert "code" not in client.get("/api/bots").json()[0]


def test_upload_needs_code():
    res = client.post("/api/bots", json={**CUSTOM, "code": None})
    assert res.status_code == 422


def test_upload_rejects_unsafe_code():
    res = client.post("/api/bots", json={**CUSTOM, "code": "import os\ndef decide(p, pos, s):\n    return 0"})
    assert res.status_code == 422
    assert "import of os" in res.json()["detail"]


def test_upload_rejects_crashing_code():
    res = client.post("/api/bots", json={**CUSTOM, "code": "def decide(p, pos, s):\n    return 1 / 0"})
    assert res.status_code == 422
    assert "ZeroDivisionError" in res.json()["detail"]


def test_custom_bot_plays_in_arena_round():
    client.post("/api/bots", json=CUSTOM)
    data = client.post("/api/round", json={"seed": 7}).json()
    mine = next(r for r in data["results"] if r["name"] == "Coder")
    assert "error" not in mine
    assert mine["trades"] >= 1


def test_custom_bot_that_crashes_in_a_round_ranks_last():
    db.add_bot("Flaky", "evan", "custom", {"max_position": 100, "max_drawdown_pct": 20.0},
               "def decide(p, pos, s):\n    if len(p) > 1500:\n        raise ValueError('late bug')\n    return 0")
    data = client.post("/api/round", json={"seed": 7}).json()
    last = data["results"][-1]
    assert last["name"] == "Flaky"
    assert "late bug" in last["error"]


def test_practice_round_with_custom_bot():
    body = {"seed": 3, "bots": [CUSTOM, {"name": "Buy & Hold", "strategy": "buy_and_hold"}]}
    data = client.post("/api/round", json=body).json()
    assert {r["name"] for r in data["results"]} == {"Coder", "Buy & Hold"}
    assert client.get("/api/rounds").json() == []


def test_old_database_gets_code_column(tmp_path):
    import sqlite3

    path = tmp_path / "old.db"
    conn = sqlite3.connect(path)
    conn.execute("CREATE TABLE bots (id INTEGER PRIMARY KEY, name VARCHAR(40) UNIQUE, owner VARCHAR(40), strategy VARCHAR(40), params JSON, created_at DATETIME)")
    conn.commit()
    conn.close()
    original = db.engine
    try:
        db.init_db(f"sqlite:///{path}")
        db.add_bot("Old", "", "momentum", {})
        assert db.list_bots()[0]["name"] == "Old"
    finally:
        db.engine = original
