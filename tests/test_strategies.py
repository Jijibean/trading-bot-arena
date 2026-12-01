import numpy as np

from arena.simulator import price_path, run_bot
from arena.strategies import MeanReversionParams, mean_reversion

P = MeanReversionParams()


def calm(n=49):
    return list(100 + np.random.default_rng(0).normal(0, 0.1, n))


def test_mean_reversion_needs_history():
    assert mean_reversion(np.full(10, 100.0), 0, {}, P) == 0


def test_mean_reversion_spike_up_goes_short():
    prices = np.array(calm() + [110.0])
    assert mean_reversion(prices, 0, {}, P) == -100


def test_mean_reversion_spike_down_goes_long():
    prices = np.array(calm() + [90.0])
    assert mean_reversion(prices, 0, {}, P) == 100


def test_mean_reversion_flat_keeps_position():
    assert mean_reversion(np.full(50, 100.0), 37, {}, P) == 37


def test_mean_reversion_runs_in_backtest():
    result = run_bot(mean_reversion, P, price_path(42))
    assert result["trades"] > 0


def test_buy_and_hold_trades_once_and_tracks_market():
    from arena.strategies import RiskParams, buy_and_hold
    prices = price_path(42)
    result = run_bot(buy_and_hold, RiskParams(max_drawdown_pct=100), prices)
    assert result["trades"] == 1
    market_move = (prices[-1] - prices[1]) * 100
    assert abs(result["pnl"] - market_move) < 10