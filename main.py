import asyncio
import logging
import os
import secrets
from contextlib import asynccontextmanager
from datetime import datetime, timezone

from fastapi import FastAPI, HTTPException, Query, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, ValidationError

from arena import db, scheduler
from arena.leaderboard import HOUSE_BOTS, run_round, validate_params
from arena.sandbox import MAX_CODE_CHARS, SandboxError, run_bot_code
from arena.simulator import price_path
from arena.strategies import STRATEGIES

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")

ROUND_INTERVAL_SECONDS = int(os.environ.get("ROUND_INTERVAL_SECONDS", "300"))

db.init_db()


@asynccontextmanager
async def lifespan(app: FastAPI):
    task = None
    if ROUND_INTERVAL_SECONDS > 0:
        task = asyncio.create_task(scheduler.run_scheduler(ROUND_INTERVAL_SECONDS))
    yield
    if task:
        task.cancel()


app = FastAPI(title="Trading Bot Arena", lifespan=lifespan)
app.mount("/static", StaticFiles(directory="static"), name="static")

HOUSE_NAMES = {b["name"].lower() for b in HOUSE_BOTS}
PRACTICE_SEED = 1


class Bot(BaseModel):
    name: str = Field(min_length=1, max_length=40)
    owner: str = Field("", max_length=40)
    strategy: str
    params: dict = {}
    code: str | None = Field(None, max_length=MAX_CODE_CHARS)


class RoundRequest(BaseModel):
    seed: int | None = None
    bots: list[Bot] | None = Field(None, min_length=1, max_length=50)


@app.get("/healthz")
def healthz():
    return {"status": "ok"}


@app.get("/api/strategies")
def strategies():
    return {name: cls.model_json_schema() for name, (cls, _) in STRATEGIES.items()}


@app.get("/api/bots")
def list_bots():
    return db.list_bots()


@app.post("/api/bots", status_code=201)
def add_bot(bot: Bot):
    name = bot.name.strip()
    if name.lower() in HOUSE_NAMES:
        raise HTTPException(status_code=409, detail=f'"{name}" is a house bot name. Pick another name.')
    if bot.strategy == "buy_and_hold":
        raise HTTPException(status_code=422, detail="Buy and hold is the benchmark, not a playable strategy.")
    try:
        params = validate_params(bot.strategy, bot.params)
    except (ValueError, ValidationError) as e:
        raise HTTPException(status_code=422, detail=str(e))
    code = None
    if bot.strategy == "custom":
        if not bot.code:
            raise HTTPException(status_code=422, detail="Upload a Python file with a decide function.")
        try:
            run_bot_code(bot.code, price_path(PRACTICE_SEED), params["max_position"])
        except SandboxError as e:
            raise HTTPException(status_code=422, detail=str(e))
        code = bot.code
    try:
        return db.add_bot(name, bot.owner.strip(), bot.strategy, params, code)
    except db.DuplicateName:
        raise HTTPException(status_code=409, detail=f'There\'s already a bot called "{name}". Pick another name.')


@app.delete("/api/bots/{bot_id}", status_code=204)
def delete_bot(bot_id: int):
    if not db.delete_bot(bot_id):
        raise HTTPException(status_code=404, detail="Bot not found")
    return Response(status_code=204)


@app.post("/api/round")
def round_(req: RoundRequest):
    if req.bots is None:
        return scheduler.play_arena_round(req.seed)
    bots = [b.model_dump() for b in req.bots]
    seed = req.seed if req.seed is not None else secrets.randbelow(1_000_000)
    try:
        results = run_round(seed, bots)
    except (ValueError, ValidationError) as e:
        raise HTTPException(status_code=422, detail=str(e))
    prices = price_path(seed)
    return {
        "seed": seed,
        "prices": [round(p, 2) for p in prices],
        "market_return_pct": (prices[-1] / prices[0] - 1) * 100,
        "results": results,
    }


@app.get("/api/schedule")
def schedule():
    next_at = scheduler.state["next_round_at"]
    return {
        "interval_seconds": scheduler.state["interval_seconds"],
        "next_round_at": next_at.isoformat() if next_at else None,
        "seconds_left": max(0, round((next_at - datetime.now(timezone.utc)).total_seconds())) if next_at else None,
    }


@app.get("/api/rounds")
def list_rounds(limit: int = Query(20, ge=1, le=100)):
    return db.list_rounds(limit)


@app.get("/api/rounds/{round_id}")
def get_round(round_id: int):
    saved = db.get_round(round_id)
    if saved is None:
        raise HTTPException(status_code=404, detail="Round not found")
    prices = price_path(saved["seed"])
    return {**saved, "prices": [round(p, 2) for p in prices]}


@app.get("/")
def arena_page():
    return FileResponse("static/index.html")


@app.get("/how-it-works")
def how_page():
    return FileResponse("static/how.html")


@app.get("/get-started")
def build_page():
    return FileResponse("static/build.html")
