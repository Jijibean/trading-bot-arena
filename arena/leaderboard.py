from .simulator import price_path, run_bot
from .strategies import STRATEGIES


def backtest(strategy: str, raw_params: dict, prices) -> dict:
    """Validate a bot's settings and run it on the given prices."""
    if strategy not in STRATEGIES:
        raise ValueError(f"Unknown strategy: {strategy}")
    params_cls, decide = STRATEGIES[strategy]
    params = params_cls(**raw_params)
    return run_bot(decide, params, prices)


def run_round(seed: int, bots: list[dict]) -> list[dict]:
    """Run every bot on the same seeded market and rank them by Sharpe."""
    prices = price_path(seed)
    results = []
    for bot in bots:
        result = backtest(bot["strategy"], bot.get("params", {}), prices)
        results.append({
            "name": bot["name"],
            "owner": bot.get("owner", ""),
            "strategy": bot["strategy"],
            # The full settings the bot ran with, defaults filled in.
            "params": STRATEGIES[bot["strategy"]][0](**bot.get("params", {})).model_dump(),
            **result,
        })
    results.sort(key=lambda r: r["sharpe"], reverse=True)
    for rank, r in enumerate(results, start=1):
        r["rank"] = rank
    return results
