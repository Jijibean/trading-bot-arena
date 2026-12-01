from arena.simulator import price_path, run_bot
from arena.strategies import MomentumParams


def test_same_seed_same_path():
    assert price_path(42) == price_path(42)


def test_different_seed_different_path():
    assert price_path(42) != price_path(7)


def test_no_lookahead():
    prices = price_path(42, n=50)
    seen = []

    def spy(past, position, state, p):
        seen.append(past[-1])
        return 0

    run_bot(spy, MomentumParams(), prices)
    assert seen == prices[:-1]


def test_run_bot_deterministic():
    prices = price_path(42)
    always_long = lambda *args: 100
    assert run_bot(always_long, MomentumParams(), prices) == run_bot(always_long, MomentumParams(), prices)

def test_price_path_shape():
    prices = price_path(42)
    assert len(prices) == 2000
    assert all(p > 0 for p in prices)