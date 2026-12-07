import pytest

from arena.sandbox import SandboxError, check_source, run_bot_code, run_untrusted
from arena.simulator import price_path

PRICES = price_path(3, n=300)

GOOD = """import statistics

def decide(prices, position, state):
    if len(prices) < 50:
        return 0
    fast = statistics.fmean(prices[-10:])
    slow = statistics.fmean(prices[-50:])
    return 100 if fast > slow else -100
"""


def run(code, **kwargs):
    return run_bot_code(code, PRICES, 100, **kwargs)


def test_good_bot_makes_a_decision_every_tick():
    targets = run(GOOD)
    assert len(targets) == len(PRICES) - 1
    assert set(targets) <= {0, 100, -100}


def test_targets_are_clipped_to_max_position():
    targets = run("def decide(prices, position, state):\n    return 10**9")
    assert set(targets) == {100}


def test_state_is_kept_between_ticks():
    code = (
        "def decide(prices, position, state):\n"
        "    state['n'] = state.get('n', 0) + 1\n"
        "    return state['n']\n"
    )
    assert run(code)[:3] == [1, 2, 3]


def test_from_import_works():
    assert run("from math import floor\ndef decide(prices, position, state):\n    return floor(1.9)")[0] == 1


@pytest.mark.parametrize("code, message", [
    ("", "empty"),
    ("def decide(:", "Syntax error"),
    ("def other(prices, position, state):\n    return 0", "decide"),
    ("import os\ndef decide(p, pos, s):\n    return 0", "import of os"),
    ("from subprocess import run\ndef decide(p, pos, s):\n    return 0", "import of subprocess"),
    ("def decide(p, pos, s):\n    return open('x')", "open is not allowed"),
    ("def decide(p, pos, s):\n    return eval('1')", "eval is not allowed"),
    ("def decide(p, pos, s):\n    return ().__class__", "names starting with _"),
    ("def decide(p, pos, s):\n    return __import__('os')", "__import__ is not allowed"),
    ("def decide(p, pos, s):\n    return getattr(p, 'x')", "getattr is not allowed"),
])
def test_check_source_rejects(code, message):
    with pytest.raises(SandboxError, match=message):
        check_source(code)


def test_runner_blocks_imports_even_without_source_check():
    with pytest.raises(SandboxError, match="not allowed"):
        run_untrusted("import socket\ndef decide(p, pos, s):\n    return 0", PRICES, 100)


def test_runner_has_no_open_builtin():
    with pytest.raises(SandboxError, match="NameError"):
        run_untrusted("def decide(p, pos, s):\n    return open('/etc/passwd')", PRICES, 100)


def test_runner_hides_module_internals():
    code = "import statistics\ndef decide(p, pos, s):\n    return statistics.sys.modules['os'].system('echo hi')"
    with pytest.raises(SandboxError, match="AttributeError"):
        run_untrusted(code, PRICES, 100)


def test_infinite_loop_times_out():
    with pytest.raises(SandboxError, match="longer than"):
        run("def decide(p, pos, s):\n    while True:\n        pass", timeout=1)


def test_wrong_return_type_is_reported():
    with pytest.raises(SandboxError, match="got str at tick 1"):
        run("def decide(p, pos, s):\n    return 'buy'")


def test_crash_reports_tick():
    code = "def decide(p, pos, s):\n    if len(p) > 100:\n        raise ValueError('oops')\n    return 0"
    with pytest.raises(SandboxError, match="ValueError at tick 101: oops"):
        run(code)


def test_custom_bot_matches_same_strategy_built_in():
    from arena.leaderboard import backtest

    code = (
        "def decide(prices, position, state):\n"
        "    return 100\n"
    )
    prices = price_path(9)
    # The named benchmark is unrestricted; use a non-triggering risk limit
    # to compare the custom decision loop with the same always-long behavior.
    custom = backtest("custom", {"max_drawdown_pct": 100}, prices, code)
    built_in = backtest("buy_and_hold", {"max_drawdown_pct": 100}, prices)
    assert custom == built_in
