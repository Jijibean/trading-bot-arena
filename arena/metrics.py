"""Low-cardinality Prometheus instrumentation for the small Arena service."""
import time
from prometheus_client import Counter, Histogram

ROUNDS = Counter("tba_rounds_total", "Completed practice and arena rounds")
BOT_RUNS = Counter("tba_bot_runs_total", "Bots simulated", ["strategy"])
BOTS_HALTED = Counter("tba_bots_halted_total", "Bots stopped by the drawdown limit", ["strategy"])
BOT_ERRORS = Counter("tba_bot_errors_total", "Bots returning a sandbox error", ["strategy"])
BOTS_PER_ROUND = Histogram("tba_round_bots", "Bots per completed round", buckets=(1, 2, 4, 8, 16, 24, 32, 50))
ROUND_SECONDS = Histogram("tba_round_duration_seconds", "Wall time per completed round", buckets=(.01, .025, .05, .1, .25, .5, 1, 2.5, 5, 10))
HTTP_REQUESTS = Counter("tba_http_requests_total", "HTTP responses by normalized route", ["method", "route", "status"])
HTTP_SECONDS = Histogram("tba_http_request_duration_seconds", "HTTP wall time by normalized route", ["method", "route"], buckets=(.005, .01, .025, .05, .1, .25, .5, 1, 2.5, 5))
TESTS = Counter("tba_tests_total", "Completed strategy tests", ["kind", "market", "strategy"])
TEST_SECONDS = Histogram("tba_test_duration_seconds", "Strategy test wall time", ["kind"], buckets=(.05, .1, .25, .5, 1, 2.5, 5, 10, 30, 60))
TEST_MARKETS = Counter("tba_test_markets_total", "Markets evaluated by strategy", ["market", "strategy"])
TEST_WINS = Counter("tba_test_wins_total", "Markets beating buy and hold", ["market", "strategy"])
MARKET_BATCHES = Counter("tba_market_batches_total", "Prepared browser market data batches, not completed browser executions", ["kind", "market"])
MARKET_BATCH_SECONDS = Histogram("tba_market_batch_duration_seconds", "Time preparing browser market data", ["kind"], buckets=(.01, .025, .05, .1, .25, .5, 1, 2.5, 5))


def record_test(kind, market, strategy, seconds, markets, wins):
    TESTS.labels(kind, market, strategy).inc()
    TEST_SECONDS.labels(kind).observe(seconds)
    TEST_MARKETS.labels(market, strategy).inc(markets)
    TEST_WINS.labels(market, strategy).inc(wins)

def record_round(results, seconds):
    ROUNDS.inc()
    BOTS_PER_ROUND.observe(len(results))
    ROUND_SECONDS.observe(seconds)
    for result in results:
        strategy = result["strategy"]
        BOT_RUNS.labels(strategy).inc()
        if result.get("halted"):
            BOTS_HALTED.labels(strategy).inc()
        if result.get("error"):
            BOT_ERRORS.labels(strategy).inc()

class MetricsMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope.get("path") == "/metrics":
            return await self.app(scope, receive, send)
        start, status = time.perf_counter(), 500
        async def measured_send(message):
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
            await send(message)
        try:
            await self.app(scope, receive, measured_send)
        finally:
            route = getattr(scope.get("route"), "path", "unmatched")
            if route.startswith("/static"):
                route = "/static/*"
            method = scope["method"] if scope["method"] in ("GET", "POST", "DELETE", "PUT", "PATCH", "OPTIONS", "HEAD") else "OTHER"
            HTTP_REQUESTS.labels(method, route, str(status)).inc()
            HTTP_SECONDS.labels(method, route).observe(time.perf_counter()-start)
