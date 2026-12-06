import secrets

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, ValidationError

from arena.leaderboard import run_round
from arena.simulator import price_path
from arena.strategies import STRATEGIES

app = FastAPI(title="Trading Bot Arena")
app.mount("/static", StaticFiles(directory="static"), name="static")


class Bot(BaseModel):
    name: str = Field(min_length=1, max_length=40)
    owner: str = Field("", max_length=40)
    strategy: str
    params: dict = {}


class RoundRequest(BaseModel):
    seed: int | None = None  # None -> the server picks a random seed
    bots: list[Bot] = Field(min_length=1, max_length=50)


@app.get("/healthz")
def healthz():
    return {"status": "ok"}


@app.get("/api/strategies")
def strategies():
    # Each strategy's settings with their defaults and bounds, for the form.
    return {name: cls.model_json_schema() for name, (cls, _) in STRATEGIES.items()}


@app.post("/api/round")
def round_(req: RoundRequest):
    try:
        # Bots never choose the market: the server draws the seed, then reports it
        # so anyone can replay the exact same round later.
        seed = req.seed if req.seed is not None else secrets.randbelow(1_000_000)
        results = run_round(seed, [b.model_dump() for b in req.bots])
    except (ValueError, ValidationError) as e:
        raise HTTPException(status_code=422, detail=str(e))
    prices = price_path(seed)  # same seed -> same market the bots traded
    return {
        "seed": seed,
        "prices": [round(p, 2) for p in prices],
        "market_return_pct": (prices[-1] / prices[0] - 1) * 100,
        "results": results,
    }


# Pages: plain HTML files in static/, each loads style.css and its own script.
@app.get("/")
def arena_page():
    return FileResponse("static/index.html")


@app.get("/how-it-works")
def how_page():
    return FileResponse("static/how.html")


@app.get("/get-started")
def build_page():
    return FileResponse("static/build.html")
