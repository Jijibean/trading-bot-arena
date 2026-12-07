"""Small, reproducible strategy experiments; no saved state or external data."""
from datetime import date, datetime, time as day_time, timedelta, timezone
import hashlib
import json
import logging
import time
from typing import Literal

import numpy as np
from pydantic import BaseModel, ConfigDict, Field, model_validator

from .leaderboard import backtest
from .metrics import record_round, record_test

VERSION = "markets-v1"
MARKETS = ("bull", "bear", "sideways")
PERIOD_KEYS = {"momentum": "lookback", "mean_reversion": "window", "breakout": "channel"}
LOGGER = logging.getLogger("arena.experiments")


class TestRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    strategy: Literal["momentum", "mean_reversion", "breakout"] = "momentum"
    lookback: int = Field(20, strict=True, ge=5, le=300)
    market: Literal["bull", "bear", "sideways"] = "bull"
    kind: Literal["single", "robustness", "daily"] = "single"
    challenge_id: str | None = Field(None, max_length=32)

    @model_validator(mode="after")
    def valid_lookback(self):
        low, high = (5, 200) if self.strategy == "momentum" else (10, 300)
        if not low <= self.lookback <= high:
            raise ValueError(f"Lookback must be between {low} and {high} for this strategy.")
        return self


def daily_challenge(day: date | None = None) -> dict:
    day = day if day is not None else datetime.now(timezone.utc).date()
    digest = hashlib.sha256(f"{VERSION}:{day.isoformat()}".encode()).digest()
    return {
        "id": f"{VERSION}:{day.isoformat()}",
        "date": day.isoformat(),
        "timezone": "UTC",
        "seed": int.from_bytes(digest[:4], "big"),
        "market": MARKETS[digest[4] % len(MARKETS)],
        "version": VERSION,
        "next_at": datetime.combine(day + timedelta(days=1), day_time(), timezone.utc).isoformat(),
    }


def market_prices(seed: int, market: str, n: int = 2000) -> list[float]:
    if market not in MARKETS:
        raise ValueError("Unknown market mode")
    rng = np.random.default_rng(seed)
    prices = np.empty(n)
    anchor = np.log(100.)
    prices[0] = anchor
    drift = {"bull": .00035, "bear": -.00035, "sideways": 0.}[market]
    for tick in range(1, n):
        step = -.04 * (prices[tick - 1] - anchor) if market == "sideways" else drift
        prices[tick] = prices[tick - 1] + step + rng.normal(0., .004)
    return np.exp(prices).tolist()


def run_test(request: TestRequest, challenge: dict | None = None) -> dict:
    started = time.perf_counter()
    if request.kind == "daily" and challenge is None:
        raise ValueError("Daily tests require a challenge snapshot")
    market = challenge["market"] if request.kind == "daily" else request.market
    seeds = [challenge["seed"]] if request.kind == "daily" else list(range(42, 62)) if request.kind == "robustness" else [42]
    runs = []
    for seed in seeds:
        run_started = time.perf_counter()
        prices = market_prices(seed, market)
        bot = backtest(request.strategy, {PERIOD_KEYS[request.strategy]: request.lookback}, prices)
        benchmark = backtest("buy_and_hold", {}, prices)
        record_round([{**bot, "strategy": request.strategy}, {**benchmark, "strategy": "buy_and_hold"}], time.perf_counter() - run_started)
        runs.append({
            "seed": seed,
            "return_pct": bot["return_pct"],
            "benchmark_return_pct": benchmark["return_pct"],
            "excess_pct": bot["return_pct"] - benchmark["return_pct"],
            "halted": bot["halted"],
        })
    # A tiny tolerance makes ties stable across supported CPU architectures.
    wins = sum(run["excess_pct"] > 1e-9 for run in runs)
    ties = sum(abs(run["excess_pct"]) <= 1e-9 for run in runs)
    summary = {
        "markets": len(runs), "wins": wins, "ties": ties, "losses": len(runs) - wins - ties,
        "win_rate_pct": wins / len(runs) * 100,
        "median_return_pct": float(np.median([r["return_pct"] for r in runs])),
        "median_benchmark_return_pct": float(np.median([r["benchmark_return_pct"] for r in runs])),
        "median_excess_pct": float(np.median([r["excess_pct"] for r in runs])),
        "halted_markets": sum(r["halted"] for r in runs),
    }
    seconds = time.perf_counter() - started
    record_test(request.kind, market, request.strategy, seconds, len(runs), wins)
    LOGGER.info(json.dumps({"event": "simulation_completed", "kind": request.kind,
        "market": market, "strategy": request.strategy, "markets": len(runs),
        "duration_ms": round(seconds * 1000, 2), "version": VERSION,
        "challenge_id": challenge["id"] if request.kind == "daily" else None}, sort_keys=True))
    return {"version": VERSION, "kind": request.kind, "strategy": request.strategy,
            "lookback": request.lookback, "market": market, "seeds": seeds,
            "challenge": challenge if request.kind == "daily" else None, "summary": summary, "runs": runs}
