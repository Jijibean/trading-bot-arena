import secrets

from fastapi import FastAPI, HTTPException, Query, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, ValidationError

from arena import db
from arena.leaderboard import HOUSE_BOTS, run_round, validate_params
from arena.simulator import price_path
from arena.strategies import STRATEGIES

db.init_db()

app = FastAPI(title="Trading Bot Arena")
app.mount("/static", StaticFiles(directory="static"), name="static")

HOUSE_NAMES = {b["name"].lower() for b in HOUSE_BOTS}


class Bot(BaseModel):
    name: str = Field(min_length=1, max_length=40)
    owner: str = Field("", max_length=40)
    strategy: str
    params: dict = {}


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
    try:
        return db.add_bot(name, bot.owner.strip(), bot.strategy, params)
    except db.DuplicateName:
        raise HTTPException(status_code=409, detail=f'There\'s already a bot called "{name}". Pick another name.')


@app.delete("/api/bots/{bot_id}", status_code=204)
def delete_bot(bot_id: int):
    if not db.delete_bot(bot_id):
        raise HTTPException(status_code=404, detail="Bot not found")
    return Response(status_code=204)


@app.post("/api/round")
def round_(req: RoundRequest):
    practice = req.bots is not None
    if practice:
        bots = [b.model_dump() for b in req.bots]
    else:
        bots = HOUSE_BOTS + db.list_bots()
    seed = req.seed if req.seed is not None else secrets.randbelow(1_000_000)
    try:
        results = run_round(seed, bots)
    except (ValueError, ValidationError) as e:
        raise HTTPException(status_code=422, detail=str(e))
    prices = price_path(seed)
    market_return_pct = (prices[-1] / prices[0] - 1) * 100
    response = {
        "seed": seed,
        "prices": [round(p, 2) for p in prices],
        "market_return_pct": market_return_pct,
        "results": results,
    }
    if not practice:
        saved = db.save_round(seed, market_return_pct, results)
        response["id"] = saved["id"]
        response["created_at"] = saved["created_at"]
    return response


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
