import asyncio

from fastapi.testclient import TestClient

from arena import db, scheduler
from main import app

client = TestClient(app)


def test_schedule_off_in_tests():
    data = client.get("/api/schedule").json()
    assert data["next_round_at"] is None
    assert data["seconds_left"] is None


def test_play_arena_round_saves_round():
    played = scheduler.play_arena_round(seed=8)
    assert played["seed"] == 8
    assert db.list_rounds()[0]["id"] == played["id"]


def test_scheduler_plays_rounds_on_interval():
    async def run_briefly():
        task = asyncio.create_task(scheduler.run_scheduler(0.05))
        await asyncio.sleep(0.4)
        assert scheduler.state["next_round_at"] is not None
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass

    asyncio.run(run_briefly())
    assert len(db.list_rounds()) >= 2
    assert scheduler.state["next_round_at"] is None


def test_scheduler_keeps_going_after_a_failure(monkeypatch):
    calls = {"n": 0}

    def flaky():
        calls["n"] += 1
        if calls["n"] == 1:
            raise RuntimeError("boom")
        return {"id": calls["n"], "seed": 0}

    monkeypatch.setattr(scheduler, "play_arena_round", flaky)

    async def run_briefly():
        task = asyncio.create_task(scheduler.run_scheduler(0.05))
        await asyncio.sleep(0.3)
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass

    asyncio.run(run_briefly())
    assert calls["n"] >= 2
