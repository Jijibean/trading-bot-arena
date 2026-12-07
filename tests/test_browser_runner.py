"""Controlled runner checks: browser semantics match the existing simulator."""
import importlib.util
from pathlib import Path

import pytest

from arena.experiments import market_prices
from arena.simulator import run_bot
from arena.strategies import RiskParams

spec = importlib.util.spec_from_file_location("browser_runner",Path(__file__).resolve().parents[1]/"static/runner.py")
runner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runner)


@pytest.mark.parametrize("market", ["bull","bear","sideways"])
@pytest.mark.parametrize("code,decide", [
    ("def decide(prices, position, state):\n    return 100",lambda p,x,s:100),
    ("def decide(prices, position, state):\n    return -100",lambda p,x,s:-100),
    ("def decide(prices, position, state):\n    return 100 if len(prices) % 11 else -100",lambda p,x,s:100 if len(p)%11 else -100),
])
def test_client_simulator_matches_numpy_reference(market,code,decide):
    prices = market_prices(42,market)
    actual,equity = runner.simulate(runner.load_bot(code,[]),prices)
    expected = run_bot(lambda p,x,s,params:decide(p,x,s),RiskParams(),prices)
    for key in ["return_pct","sharpe","max_drawdown_pct","pnl"]:
        assert actual[key] == pytest.approx(expected[key],abs=1e-8)
    assert actual['trades'] == expected['trades']
    assert actual['halted'] is expected['halted']
    assert len(equity)==len(prices) and equity[0]==100


def request(code,kind="single",markets=None):
    return {"code":code,"kind":kind,"market":"bull","version":"markets-v1",
            "markets": markets if markets is not None else [{"seed":42,"prices":[100,100,101,103,105]}]}


def test_next_tick_execution_fees_and_chart():
    body = request("def decide(prices, position, state):\n    return 100")
    result = runner.execute_request(body)
    assert result['summary']['median_return_pct']==pytest.approx(4.98)
    assert result['summary']['median_benchmark_return_pct']==pytest.approx(4.98)
    assert result['summary']['ties']==1
    assert result['chart']['ticks']==[0,1,2,3,4]
    assert result['chart']['strategy'][0]==100
    assert result['chart']['strategy'][1]==pytest.approx(99.98)
    assert len(result['code_sha256'])==64


def test_globals_and_state_reset_between_twenty_markets():
    code='''count = 0

def decide(prices, position, state):
    state["count"] = state.get("count",0)+1
    return 100 if state["count"]==1 else position
'''
    samples=[{"seed":seed,"prices":[100,100,101,103,105]} for seed in range(20)]
    result=runner.execute_request(request(code,'robustness',samples))
    assert result['summary']['markets']==20 and result['summary']['ties']==20
    assert all(run['return_pct']==pytest.approx(4.98) for run in result['runs'])


@pytest.mark.parametrize('code',[
    'import js\ndef decide(prices,position,state): return 100',
    'import os\ndef decide(prices,position,state): return 100',
    'def decide(prices,position,state): return globals()',
    'def decide(prices,position,state): return prices.__class__',
    'def decide(prices,position,state): return eval("100")',
    'class Bot: pass\ndef decide(prices,position,state): return 100',
    'def decide(prices): return 100',
])
def test_small_python_api_rejects_network_and_introspection(code):
    with pytest.raises(runner.BotError):
        runner.execute_request(request(code))


def test_imports_prints_and_runtime_line_diagnostics():
    code='import math\nfrom statistics import mean\ndef decide(prices,position,state):\n    print("tick",len(prices))\n    return math.floor(mean(prices))'
    result=runner.execute_request(request(code))
    assert result['console'][0]=='tick 1'
    bad=runner.run_browser_json(__import__('json').dumps(request('def decide(prices,position,state):\n    return 1/0')))
    result=__import__('json').loads(bad)
    assert not result['ok'] and result['line']==2 and 'division by zero' in result['error']


def test_output_and_batch_size_are_bounded():
    code='def decide(prices,position,state):\n    print("x"*10000)\n    return 100'
    result=runner.execute_request(request(code,markets=[{'seed':42,'prices':market_prices(42,'bull')}]))
    assert len(result['console'])<=40
    assert sum(map(len,result['console']))<=4000
    with pytest.raises(runner.BotError):
        runner.execute_request(request(code,'robustness',[{'seed':i,'prices':[100,101]} for i in range(21)]))
    with pytest.raises(runner.BotError):
        runner.execute_request(request('x'*20001))


def test_import_namespaces_are_fresh_and_module_mutation_is_blocked():
    first=runner.safe_import('math')
    second=runner.safe_import('math')
    assert first is not second
    first.pi=0
    assert second.pi>3
    code='import math\nmath.pi = 0\ndef decide(prices,position,state): return 100'
    with pytest.raises(runner.BotError,match='module attributes'):
        runner.execute_request(request(code))
