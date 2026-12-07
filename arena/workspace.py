"""Educational editor metadata and seeded data; submitted Python stays in the browser."""
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field

from .experiments import VERSION, daily_challenge, market_prices


class MarketRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    market: Literal["bull", "bear", "sideways"] = "bull"
    kind: Literal["single", "robustness", "daily"] = "single"
    challenge_id: str | None = Field(None, max_length=32)


class ChallengeChanged(ValueError):
    pass


def market_batch(request: MarketRequest) -> dict:
    snapshot = daily_challenge() if request.kind == "daily" else None
    if snapshot and snapshot['id'] != request.challenge_id:
        raise ChallengeChanged("The daily challenge changed. Run again to load today's market.")
    market = snapshot['market'] if snapshot else request.market
    seeds = [snapshot['seed']] if snapshot else list(range(42,62)) if request.kind == 'robustness' else [42]
    return {'version':VERSION,'kind':request.kind,'market':market,'seeds':seeds,
            'challenge':snapshot,'markets':[{'seed':seed,'prices':market_prices(seed,market)} for seed in seeds]}


STARTERS = [
    {'id':'momentum','name':'Momentum','description':'Follow a trend. Buy after a rise; short after a fall.',
     'code':'''# A bot returns the number of shares it wants to hold.
# 100 = long, -100 = short, 0 = out of the market.
def decide(prices, position, state):
    lookback = 20       # Try 10, 35, or 60 ticks.
    threshold = 0.005  # Trade after a 0.5% price move.

    if len(prices) <= lookback:
        return 0

    change = prices[-1] / prices[-1 - lookback] - 1
    if change > threshold:
        return 100
    if change < -threshold:
        return -100
    return position
'''},
    {'id':'mean_reversion','name':'Mean reversion','description':'Buy below the recent average; short above it.',
     'code':'''import statistics


def decide(prices, position, state):
    window = 50       # Number of recent prices to study.
    entry_z = 1.5     # Standard deviations away from average.
    exit_z = 0.25

    if len(prices) < window:
        return 0

    recent = prices[-window:]
    spread = statistics.pstdev(recent)
    if spread == 0:
        return position
    z = (prices[-1] - statistics.mean(recent)) / spread
    if z < -entry_z:
        return 100
    if z > entry_z:
        return -100
    if abs(z) < exit_z:
        return 0
    return position
'''},
    {'id':'breakout','name':'Breakout','description':'Trade a new high or low, then limit losses on that trade.',
     'code':'''def decide(prices, position, state):
    channel = 40       # Look for a breakout of this range.
    stop_loss = 0.02   # Exit after a 2% adverse move.

    if len(prices) <= channel:
        return 0
    price = prices[-1]
    if position != 0:
        direction = 1 if position > 0 else -1
        move = (price / state["entry"] - 1) * direction
        return 0 if move < -stop_loss else position

    previous = prices[-channel - 1:-1]
    if price > max(previous):
        state["entry"] = price
        return 100
    if price < min(previous):
        state["entry"] = price
        return -100
    return 0
'''}
]


def workspace_info() -> dict:
    return {'starters':STARTERS,'fee_bps':2.,'max_position':100,
            'max_drawdown_pct':20.,'version':VERSION,
            'learning':{'title':'Learn by changing one rule',
                        'steps':['Choose a starter and read its decide function.',
                                 'Run it on one fake market and compare it with buy-and-hold.',
                                 'Change one number, then run the same market again.',
                                 'Try 20 markets to see whether the improvement repeats.']},
            'explanation':'This is a trading simulator. The server generates fake prices. Your Python bot chooses a position at each tick in your browser. Returns include fees and are compared with buy-and-hold. No real trades are placed.'}
