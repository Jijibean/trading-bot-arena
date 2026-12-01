from arena.simulator import price_path, run_bot
from arena.strategies import STRATEGIES, MomentumParams


def always_flat(*args):
    return 0


def always_long(*args):
    return 100


def test_flat_bot_has_zero_metrics():
    result = run_bot(always_flat, MomentumParams(), price_path(42))
    assert result["pnl"] == 0
    assert result["sharpe"] == 0
    assert result["max_drawdown_pct"] == 0
    assert result["trades"] == 0
    assert result["halted"] is False


def test_drawdown_halt_triggers_on_falling_market():
    falling = price_path(42, mu=-0.01)
    result = run_bot(always_long, MomentumParams(max_drawdown_pct=1), falling)
    assert result["halted"] is True
    assert result["trades"] == 1
    assert result["pnl"] < 0


def test_results_have_all_metrics():
    expected = {"pnl", "return_pct", "sharpe", "max_drawdown_pct", "trades", "halted"}
    for params_cls, decide in STRATEGIES.values():
        assert set(run_bot(decide, params_cls(), price_path(42))) == expected