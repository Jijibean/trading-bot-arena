import numpy as np

def price_path(seed: int, n: int = 2000, start: float = 100.0,
               mu: float = 0.0, sigma: float = 0.004,
               regime_len: int = 250) -> list[float]:
    """Seeded price path that alternates trending and choppy regimes.

    Same seed -> same prices. Even regimes trend with a random drift,
    odd regimes chop around an anchor level (mean-reverting).
    """
    rng = np.random.default_rng(seed)
    log_p = np.empty(n)
    log_p[0] = np.log(start)
    drift, anchor = 0.0, log_p[0]
    for t in range(1, n):
        if t % regime_len == 0:  # start a new regime
            drift = rng.normal(0, 0.0008)
            anchor = log_p[t - 1]
        trending = (t // regime_len) % 2 == 0
        if trending:
            step = drift
        else:
            step = -0.05 * (log_p[t - 1] - anchor)  # pull back toward anchor
        log_p[t] = log_p[t - 1] + mu + step + rng.normal(0, sigma)
    return np.exp(log_p).tolist()


FEE_BPS = 2.0

def run_bot(decide, params, prices, *, halt_on_drawdown: bool = True) -> dict:
    prices = np.asarray(prices)
    capital = params.max_position * prices[0]  # money needed for a full position
    cash, pos, trades = 0.0, 0, 0
    halted = False
    state: dict = {}
    equity = np.zeros(len(prices))
    peak = 0.0

    for t in range(1, len(prices)):
        px = prices[t]
        if not halted:
            # Decide using prices up to t-1, fill at t: no lookahead.
            target = decide(prices[:t], pos, state, params)
            target = int(np.clip(target, -params.max_position, params.max_position))
            if target != pos:
                qty = target - pos
                cash -= qty * px + abs(qty) * px * FEE_BPS / 1e4
                pos = target
                trades += 1
        equity[t] = cash + pos * px
        # Risk check: if we've lost too much from the peak, close out and stop.
        peak = max(peak, equity[t])
        if halt_on_drawdown and not halted and (peak - equity[t]) / capital * 100 > params.max_drawdown_pct:
            cash += pos * px - abs(pos) * px * FEE_BPS / 1e4
            pos = 0
            halted = True
            equity[t] = cash
    rets = np.diff(equity) / capital
    sharpe = rets.mean() / rets.std() * np.sqrt(len(rets)) if rets.std() > 0 else 0.0
    max_dd = ((np.maximum.accumulate(equity) - equity) / capital).max() * 100
    return {
        "pnl": float(equity[-1]),
        "return_pct": float(equity[-1] / capital * 100),
        "sharpe": float(sharpe),
        "max_drawdown_pct": float(max_dd),
        "trades": trades,
        "halted": halted,
    }
