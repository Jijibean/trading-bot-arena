import numpy as np

from arena.simulator import price_path, run_bot
from arena.strategies import STRATEGIES, BreakoutParams, breakout

P = BreakoutParams()  # channel=40, stop_loss_pct=2.0, max_position=100


def test_breakout_needs_history():
    assert breakout(np.full(40, 100.0), 0, {}, P) == 0


def test_breakout_up_goes_long_and_records_entry():
    prices = np.array([100.0] * 40 + [101.0])
    state = {}
    assert breakout(prices, 0, state, P) == 100
    assert state["entry"] == 101.0


def test_breakout_down_goes_short():
    prices = np.array([100.0] * 40 + [99.0])
    assert breakout(prices, 0, {}, P) == -100


def test_breakout_inside_channel_stays_flat():
    prices = np.array([99.0, 101.0] * 20 + [100.0])
    assert breakout(prices, 0, {}, P) == 0


def test_breakout_stop_loss_exits_long():
    prices = np.array([100.0] * 40 + [97.0])  # 3% below entry, stop is 2%
    assert breakout(prices, 100, {"entry": 100.0}, P) == 0


def test_breakout_holds_long_within_stop():
    prices = np.array([100.0] * 40 + [99.0])  # 1% below entry, inside the stop
    assert breakout(prices, 100, {"entry": 100.0}, P) == 100


def test_every_strategy_runs_with_default_params():
    prices = price_path(42)
    for name, (params_cls, decide) in STRATEGIES.items():
        result = run_bot(decide, params_cls(), prices)
        assert isinstance(result["pnl"], float), name