import numpy as np

def price_path(seed: int, n: int = 500, start: float = 100.0,
               mu: float = 0.0002, sigma: float = 0.01) -> list[float]:
    rng = np.random.default_rng(seed)
    log_returns = rng.normal(mu, sigma, n)
    prices = start * np.exp(np.cumsum(log_returns))
    return prices.tolist()


FEE_BPS = 2.0

def run_bot(decide, params, prices) -> dict:
    prices = np.asarray(prices)
    cash, pos, trades = 0.0, 0, 0
    state: dict = {}
    equity = np.zeros(len(prices))

    for t in range(1, len(prices)):
        px = prices[t]
        target = decide(prices[:t], pos, state, params)
        target = int(np.clip(target, -params.max_position, params.max_position))
        if target != pos:
            qty = target - pos
            cash -= qty * px + abs(qty) * px * FEE_BPS / 1e4
            pos = target
            trades += 1
        equity[t] = cash + pos * px

    return {"pnl": float(equity[-1]), "trades": trades}