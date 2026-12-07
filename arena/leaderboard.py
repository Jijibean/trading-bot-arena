from .simulator import price_path, run_bot
from .sandbox import SandboxError, run_bot_code
from .strategies import STRATEGIES, RiskParams
from .metrics import record_round
import time

HOUSE_BOTS = [
    {"name": "HouseMomentum", "owner": "arena", "strategy": "momentum", "params": {}},
    {"name": "HouseMeanRevert", "owner": "arena", "strategy": "mean_reversion", "params": {}},
    {"name": "HouseBreakout", "owner": "arena", "strategy": "breakout", "params": {}},
    {"name": "Buy & Hold", "owner": "", "strategy": "buy_and_hold", "params": {}},
]


def validate_params(strategy: str, raw_params: dict) -> dict:
    if strategy == "custom":
        return RiskParams(**raw_params).model_dump()
    if strategy not in STRATEGIES:
        raise ValueError(f"Unknown strategy: {strategy}")
    params_cls, _ = STRATEGIES[strategy]
    return params_cls(**raw_params).model_dump()


def backtest(strategy: str, raw_params: dict, prices, code: str | None = None) -> dict:
    if strategy == "custom":
        params = RiskParams(**raw_params)
        targets = run_bot_code(code or "", prices, params.max_position)
        return run_bot(lambda seen, position, state, p: targets[len(seen) - 1], params, prices)
    if strategy not in STRATEGIES:
        raise ValueError(f"Unknown strategy: {strategy}")
    params_cls, decide = STRATEGIES[strategy]
    params = params_cls(**raw_params)
    return run_bot(decide, params, prices, halt_on_drawdown=strategy != "buy_and_hold")


def failed_result(error: str) -> dict:
    return {
        "pnl": 0.0,
        "return_pct": 0.0,
        "sharpe": 0.0,
        "max_drawdown_pct": 0.0,
        "trades": 0,
        "halted": False,
        "error": error,
    }


def run_round(seed: int, bots: list[dict]) -> list[dict]:
    started = time.perf_counter()
    prices = price_path(seed)
    results = []
    for bot in bots:
        params = bot.get("params") or {}
        try:
            result = backtest(bot["strategy"], params, prices, bot.get("code"))
        except SandboxError as e:
            result = failed_result(str(e))
        results.append({
            "name": bot["name"],
            "owner": bot.get("owner", ""),
            "strategy": bot["strategy"],
            "params": validate_params(bot["strategy"], params),
            **result,
        })
    results.sort(key=lambda r: ("error" in r, -r["sharpe"]))
    for rank, r in enumerate(results, start=1):
        r["rank"] = rank
    record_round(results, time.perf_counter()-started)
    return results
