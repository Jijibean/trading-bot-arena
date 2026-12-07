import asyncio
import logging
import secrets
import os
from datetime import datetime, timedelta, timezone

from . import db
from .leaderboard import HOUSE_BOTS, run_round
from .simulator import price_path

logger = logging.getLogger("arena.scheduler")

state = {"interval_seconds": 0, "next_round_at": None}


def play_arena_round(seed: int | None = None) -> dict:
    if seed is None:
        seed = secrets.randbelow(1_000_000)
    bots = db.list_bots(include_code=True)
    if os.environ.get("ARENA_MODE") == "public":
        bots = [bot for bot in bots if bot["strategy"] != "custom"]
    results = run_round(seed, HOUSE_BOTS + bots)
    prices = price_path(seed)
    market_return_pct = (prices[-1] / prices[0] - 1) * 100
    saved = db.save_round(seed, market_return_pct, results)
    return {
        **saved,
        "prices": [round(p, 2) for p in prices],
        "results": results,
    }


async def run_scheduler(interval_seconds: float) -> None:
    state["interval_seconds"] = interval_seconds
    try:
        while True:
            state["next_round_at"] = datetime.now(timezone.utc) + timedelta(seconds=interval_seconds)
            await asyncio.sleep(interval_seconds)
            try:
                played = await asyncio.to_thread(play_arena_round)
                logger.info("Scheduled round %s played with seed %s", played["id"], played["seed"])
            except Exception:
                logger.exception("Scheduled round failed")
    finally:
        state["next_round_at"] = None
