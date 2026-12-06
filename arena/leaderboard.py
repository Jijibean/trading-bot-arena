from .simulator import price_path, run_bot
from .strategies import STRATEGIES

HOUSE_BOTS = [
    {"name": "HouseMomentum", "owner": "arena", "strategy": "momentum", "params": {}},
    {"name": "HouseMeanRevert", "owner": "arena", "strategy": "mean_reversion", "params": {}},
    {"name": "HouseBreakout", "owner": "arena", "strategy": "breakout", "params": {}},
    {"name": "Buy & Hold", "owner": "", "strategy": "buy_and_hold", "params": {}},
]


def validate_params(strategy: str, raw_params: dict) -> dict:
    if strategy not in STRATEGIES:
        raise ValueError(f"Unknown strategy: {strategy}")
    params_cls, _ = STRATEGIES[strategy]
    return params_cls(**raw_params).model_dump()


def backtest(strategy: str, raw_params: dict, prices) -> dict:
    if strategy not in STRATEGIES:
        raise ValueError(f"Unknown strategy: {strategy}")
    params_cls, decide = STRATEGIES[strategy]
    params = params_cls(**raw_params)
    return run_bot(decide, params, prices)


def run_round(seed: int, bots: list[dict]) -> list[dict]:
    prices = price_path(seed)
    results = []
    for bot in bots:
        result = backtest(bot["strategy"], bot.get("params", {}), prices)
        results.append({
            "name": bot["name"],
            "owner": bot.get("owner", ""),
            "strategy": bot["strategy"],
            "params": validate_params(bot["strategy"], bot.get("params", {})),
            **result,
        })
    results.sort(key=lambda r: r["sharpe"], reverse=True)
    for rank, r in enumerate(results, start=1):
        r["rank"] = rank
    return results
