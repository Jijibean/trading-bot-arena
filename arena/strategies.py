import numpy as np
from pydantic import BaseModel, Field


class RiskParams(BaseModel):
    max_position: int = Field(100, ge=1, le=1000)
    max_drawdown_pct: float = Field(20.0, ge=1.0, le=100.0)


class MomentumParams(RiskParams):
    lookback: int = Field(20, ge=5, le=200)
    threshold_pct: float = Field(0.5, ge=0.0, le=10.0)


class MeanReversionParams(RiskParams):
    window: int = Field(50, ge=10, le=300)
    entry_z: float = Field(1.5, ge=0.5, le=4.0)
    exit_z: float = Field(0.25, ge=0.0, le=2.0)


class BreakoutParams(RiskParams):
    channel: int = Field(40, ge=10, le=300)
    stop_loss_pct: float = Field(2.0, ge=0.1, le=20.0)


def momentum(prices, position, state, p: MomentumParams) -> int:
    if len(prices) <= p.lookback:
        return 0
    ret_pct = (prices[-1] / prices[-1 - p.lookback] - 1) * 100
    if ret_pct > p.threshold_pct:
        return p.max_position
    if ret_pct < -p.threshold_pct:
        return -p.max_position
    return position

def mean_reversion(prices, position, state, p: MeanReversionParams) -> int:
    if len(prices) < p.window:
        return 0
    window = prices[-p.window:]
    std = window.std()
    if std == 0:
        return position
    z = (prices[-1] - window.mean()) / std
    if z > p.entry_z:
        return -p.max_position
    if z < -p.entry_z:
        return p.max_position
    if abs(z) < p.exit_z:
        return 0
    return position

def breakout(prices, position, state, p: BreakoutParams) -> int:
    if len(prices) <= p.channel:
        return 0
    channel = prices[-p.channel - 1:-1]
    px = prices[-1]
    if position != 0:
        move_pct = (px / state["entry"] - 1) * 100 * np.sign(position)
        return 0 if move_pct < -p.stop_loss_pct else position
    if px > channel.max():
        state["entry"] = px
        return p.max_position
    if px < channel.min():
        state["entry"] = px
        return -p.max_position
    return 0

def buy_and_hold(prices, position, state, p: RiskParams) -> int:
    return p.max_position

STRATEGIES = {
    "momentum": (MomentumParams, momentum),
    "mean_reversion": (MeanReversionParams, mean_reversion),
    "breakout": (BreakoutParams, breakout),
    "buy_and_hold": (RiskParams, buy_and_hold),
}
