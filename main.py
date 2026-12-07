import asyncio
import logging
import os
import secrets
import threading
import time
from contextlib import asynccontextmanager
from datetime import datetime, timezone

from fastapi import FastAPI, HTTPException, Query, Response
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, ValidationError

from arena import db, scheduler
from arena.experiments import TestRequest, daily_challenge, run_test
from arena.workspace import MarketRequest, ChallengeChanged, market_batch, workspace_info
from arena.leaderboard import HOUSE_BOTS, run_round, validate_params
from arena.sandbox import MAX_CODE_CHARS, SandboxError, run_bot_code
from arena.simulator import price_path
from arena.strategies import STRATEGIES
from arena.local_security import LocalOnlyMiddleware
from arena.metrics import MetricsMiddleware, MARKET_BATCHES, MARKET_BATCH_SECONDS
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")

ROUND_INTERVAL_SECONDS = int(os.environ.get("ROUND_INTERVAL_SECONDS", "0"))
PUBLIC_DEMO = os.environ.get("ARENA_MODE", "local") == "public"
STARTED = time.monotonic()
ROUND_LOCK = threading.Lock()
BOT_LOCK = threading.Lock()

db.init_db()


@asynccontextmanager
async def lifespan(app: FastAPI):
    task = None
    if ROUND_INTERVAL_SECONDS > 0:
        task = asyncio.create_task(scheduler.run_scheduler(ROUND_INTERVAL_SECONDS))
    yield
    if task:
        task.cancel()


app = FastAPI(title="Trading Bot Arena · CIS 1912", lifespan=lifespan, docs_url=None, redoc_url=None)
app.add_middleware(LocalOnlyMiddleware)
app.add_middleware(MetricsMiddleware)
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
    seed: int | None = Field(None, ge=0, le=2**32-1)
    bots: list[Bot] | None = Field(None, min_length=1, max_length=50)


@app.get("/healthz")
def healthz():
    if not db.ready():
        raise HTTPException(503, detail="Database is unavailable")
    return {"status": "ok"}


@app.get("/api/config")
def config():
    return {"public_demo": PUBLIC_DEMO, "custom_code_enabled": not PUBLIC_DEMO,
            "terminal_enabled": False}


@app.get("/api/ops")
def ops():
    if not db.ready():
        raise HTTPException(503, detail="Database is unavailable")
    return {"status": "ok", "service": "bot-arena-local", **db.status_counts(),
            "uptime_seconds": round(time.monotonic()-STARTED, 1),
            "mode": "public" if PUBLIC_DEMO else "local", "terminal_enabled": False}


@app.get("/metrics")
def metrics():
    return Response(content=generate_latest(), headers={"Content-Type": CONTENT_TYPE_LATEST})


@app.get("/api/strategies")
def strategies():
    return {name: cls.model_json_schema() for name, (cls, _) in STRATEGIES.items()}


@app.get("/api/challenge")
def challenge():
    return daily_challenge()


@app.get("/api/workspace")
def workspace():
    return workspace_info()


@app.post("/api/markets")
def browser_markets(req: MarketRequest):
    if not ROUND_LOCK.acquire(blocking=False):
        raise HTTPException(409, detail="A test is already running. Try again in a moment.")
    started = time.perf_counter()
    try:
        batch = market_batch(req)
        MARKET_BATCHES.labels(batch['kind'], batch['market']).inc()
        MARKET_BATCH_SECONDS.labels(batch['kind']).observe(time.perf_counter() - started)
        logging.getLogger('arena.workspace').info('market_batch_prepared kind=%s market=%s samples=%s', batch['kind'], batch['market'], len(batch['markets']))
        return batch
    except ChallengeChanged as error:
        raise HTTPException(409, detail=str(error)) from error
    finally:
        ROUND_LOCK.release()


@app.post("/api/test")
def test_strategy(req: TestRequest):
    snapshot = daily_challenge() if req.kind == "daily" else None
    if snapshot and req.challenge_id != snapshot["id"]:
        raise HTTPException(409, detail="The daily challenge changed. Run it again to load today's market.")
    if not ROUND_LOCK.acquire(blocking=False):
        raise HTTPException(409, detail="A test is already running. Try again when it finishes.")
    try:
        return run_test(req, snapshot)
    finally:
        ROUND_LOCK.release()


@app.get("/api/bots")
def list_bots():
    bots = db.list_bots()
    return [b for b in bots if b["strategy"] != "custom"] if PUBLIC_DEMO else bots


@app.post("/api/bots", status_code=201)
def add_bot(bot: Bot):
    name = bot.name.strip()
    if not name:
        raise HTTPException(422, detail="Choose a nonempty bot name.")
    if PUBLIC_DEMO and bot.strategy == "custom":
        raise HTTPException(403, detail="Python uploads are available in local mode only. Choose a preset for this shared demo.")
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
        with BOT_LOCK:
            if PUBLIC_DEMO and len(db.list_bots()) >= 20:
                raise HTTPException(409, detail="The shared demo has 20 bots. Remove a bot before adding another.")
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
    if PUBLIC_DEMO and req.bots and any(b.strategy == "custom" for b in req.bots):
        raise HTTPException(403, detail="The hosted demo accepts preset strategies only.")
    if not ROUND_LOCK.acquire(blocking=False):
        raise HTTPException(409, detail="A round is already running. Try again when it finishes.")
    try:
        return play_round(req)
    finally:
        ROUND_LOCK.release()


def play_round(req: RoundRequest):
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


@app.get("/workspace")
def workspace_page():
    return FileResponse("static/workspace.html")


@app.get("/guide")
def guide_page():
    return FileResponse("static/guide.html")


@app.get("/legacy")
def legacy_arena_page():
    return RedirectResponse("/workspace")


@app.get("/how-it-works")
def how_page():
    return RedirectResponse("/guide")


@app.get("/get-started")
def build_page():
    return RedirectResponse("/workspace")
