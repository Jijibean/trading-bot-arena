import secrets
import time

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from prometheus_fastapi_instrumentator import Instrumentator
from pydantic import BaseModel, Field, ValidationError

from arena.leaderboard import run_round
from arena.metrics import record_round
from arena.strategies import STRATEGIES

app = FastAPI(title="Trading Bot Arena")
Instrumentator(excluded_handlers=["/metrics", "/healthz"]).instrument(app).expose(app, include_in_schema=False)


class Bot(BaseModel):
    name: str = Field(min_length=1, max_length=40)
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
        started = time.perf_counter()
        results = run_round(seed, [b.model_dump() for b in req.bots])
        record_round(results, time.perf_counter() - started)
        return {"seed": seed, "results": results}
    except (ValueError, ValidationError) as e:
        raise HTTPException(status_code=422, detail=str(e))


@app.get("/", response_class=HTMLResponse)
def home():
    return PAGE


PAGE = """<!doctype html>
<html><head><meta charset="utf-8"><title>Trading Bot Arena</title>
<style>body{font-family:sans-serif;max-width:720px;margin:2rem auto}
table{border-collapse:collapse;width:100%}td,th{border:1px solid #ccc;padding:4px 8px}</style>
</head><body>
<h1>Trading Bot Arena</h1>
<button onclick="run()">Run new round</button>
<p id="seed"></p>
<table id="out"></table>
<script>
const BOTS = [
  {name: "momentum", strategy: "momentum"},
  {name: "mean_reversion", strategy: "mean_reversion"},
  {name: "breakout", strategy: "breakout"},
  {name: "benchmark", strategy: "buy_and_hold"},
];
async function run() {
  const res = await fetch("/api/round", {
    method: "POST", headers: {"Content-Type": "application/json"},
    body: JSON.stringify({bots: BOTS}),
  });
  const data = await res.json();
  document.getElementById("seed").textContent = "Market seed: " + data.seed;
  const rows = data.results;
  document.getElementById("out").innerHTML =
    "<tr><th>#</th><th>Bot</th><th>Sharpe</th><th>Return %</th><th>Max DD %</th><th>Trades</th></tr>" +
    rows.map(r => `<tr><td>${r.rank}</td><td>${r.name}</td><td>${r.sharpe.toFixed(2)}</td>
      <td>${r.return_pct.toFixed(1)}</td><td>${r.max_drawdown_pct.toFixed(1)}</td><td>${r.trades}</td></tr>`).join("");
}
run();
</script></body></html>"""
