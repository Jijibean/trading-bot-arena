from prometheus_client import Counter, Histogram

ROUNDS = Counter("tba_rounds_total", "Rounds run")
BOT_RUNS = Counter("tba_bot_runs_total", "Bots simulated", ["strategy"])
BOTS_HALTED = Counter("tba_bots_halted_total", "Bots stopped by their drawdown limit", ["strategy"])
BOTS_PER_ROUND = Histogram("tba_round_bots", "Bots per round", buckets=(1, 2, 4, 8, 16, 32, 50))
ROUND_SECONDS = Histogram(
    "tba_round_duration_seconds", "Time to simulate one round",
    buckets=(0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5),
)


def record_round(results: list[dict], seconds: float) -> None:
    ROUNDS.inc()
    BOTS_PER_ROUND.observe(len(results))
    ROUND_SECONDS.observe(seconds)
    for r in results:
        BOT_RUNS.labels(r["strategy"]).inc()
        if r["halted"]:
            BOTS_HALTED.labels(r["strategy"]).inc()
