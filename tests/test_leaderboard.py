import pytest
from pydantic import ValidationError

from arena.leaderboard import backtest, run_round
from arena.simulator import price_path

BOTS = [
    {"name": "alice", "strategy": "momentum", "params": {"lookback": 30}},
    {"name": "bob", "strategy": "mean_reversion", "params": {}},
    {"name": "carol", "strategy": "breakout", "params": {"channel": 60}},
    {"name": "benchmark", "strategy": "buy_and_hold"},
]


def test_round_ranks_by_sharpe():
    results = run_round(42, BOTS)
    sharpes = [r["sharpe"] for r in results]
    assert sharpes == sorted(sharpes, reverse=True)
    assert [r["rank"] for r in results] == [1, 2, 3, 4]


def test_round_is_reproducible():
    assert run_round(42, BOTS) == run_round(42, BOTS)


def test_unknown_strategy_rejected():
    with pytest.raises(ValueError):
        backtest("moon_shot", {}, price_path(42))


def test_out_of_bounds_param_rejected():
    with pytest.raises(ValidationError):
        backtest("momentum", {"lookback": 99999}, price_path(42))