"""Pure-Python client worker runtime. Never import or execute user bots on the server.

The Web Worker is the execution boundary; AST checks keep the learning API small.
The page must terminate its worker on timeout/Stop, including for endless loops.
"""
import ast
import builtins
import hashlib
import json
import math
import statistics
from types import ModuleType, SimpleNamespace

MAX_CODE_CHARS = 20_000
MAX_MARKETS = 20
MAX_TICKS = 2000
MAX_POSITION = 100
RISK_LIMIT = 20.0
FEE_BPS = 2.0
ALLOWED_IMPORTS = {"math", "statistics"}
BLOCKED_NAMES = {
    "eval", "exec", "compile", "open", "input", "getattr", "setattr", "delattr",
    "globals", "locals", "vars", "breakpoint", "memoryview", "help", "exit", "quit",
    "type", "object", "__import__",
}
SAFE_NAMES = (
    "abs", "all", "any", "bool", "dict", "divmod", "enumerate", "filter", "float", "int",
    "isinstance", "len", "list", "map", "max", "min", "pow", "range", "reversed", "round",
    "set", "sorted", "str", "sum", "tuple", "zip", "Exception", "ValueError", "TypeError",
    "IndexError", "KeyError", "ZeroDivisionError", "ArithmeticError", "StopIteration",
)


class BotError(ValueError):
    def __init__(self, message, line=None):
        super().__init__(message)
        self.line = line


def check_source(code):
    if not isinstance(code, str) or not code.strip():
        raise BotError("Write a decide(prices, position, state) function first.")
    if len(code) > MAX_CODE_CHARS:
        raise BotError("Your bot exceeds the 20,000-character limit.")
    try:
        tree = ast.parse(code, filename="bot.py")
    except SyntaxError as error:
        raise BotError(f"Line {error.lineno}: {error.msg}", error.lineno) from None
    nodes = list(ast.walk(tree))
    if len(nodes) > 2000:
        raise BotError("This bot is too complex for the learning runner. Keep it under 2,000 syntax nodes.")
    for node in nodes:
        line = getattr(node, "lineno", None)
        imports = []
        if isinstance(node, ast.Import):
            imports = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                raise BotError("Relative imports are not available. Use math or statistics.", line)
            imports = [node.module or ""]
            if any(alias.name.startswith("_") for alias in node.names):
                raise BotError("Private module members are not available.", line)
        if any(name not in ALLOWED_IMPORTS for name in imports):
            raise BotError("Only math and statistics imports are available in this editor.", line)
        if isinstance(node, ast.Attribute) and node.attr.startswith("_"):
            raise BotError("Private attributes are not available in this editor.", line)
        if isinstance(node, ast.Attribute) and isinstance(node.ctx, (ast.Store, ast.Del)):
            raise BotError("Do not change module attributes. Store bot memory in the state dictionary.", line)
        if isinstance(node, ast.Name) and (node.id.startswith("__") or node.id in BLOCKED_NAMES):
            raise BotError(f"{node.id} is not available in the learning runner.", line)
        if isinstance(node, (ast.Global, ast.Nonlocal, ast.AsyncFunctionDef, ast.Await, ast.ClassDef)):
            raise BotError("Use ordinary functions and a state dictionary for your bot.", line)
    functions = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "decide"]
    if not functions:
        raise BotError("Your bot needs a decide(prices, position, state) function.")
    args = functions[-1].args
    if len(args.posonlyargs) + len(args.args) != 3 or args.vararg or args.kwarg or args.kwonlyargs:
        raise BotError("decide must accept exactly three arguments: prices, position, state.", functions[-1].lineno)
    return compile(tree, "bot.py", "exec")


def public_module(module):
    return SimpleNamespace(**{name: value for name, value in vars(module).items()
                              if not name.startswith("_") and not isinstance(value, ModuleType)})


MODULES = {"math": math, "statistics": statistics}


def safe_import(name, globals=None, locals=None, fromlist=(), level=0):
    if level or name not in MODULES:
        raise ImportError("Only math and statistics imports are available.")
    return public_module(MODULES[name])


def load_bot(code, console):
    compiled = check_source(code)
    chars = [0]
    def capture(*values, **kwargs):
        if len(console) >= 40 or chars[0] >= 4000:
            return
        sep = kwargs.get("sep", " ")
        if not isinstance(sep, str):
            sep = " "
        line = sep[:8].join(str(value)[:300] for value in values[:8])[:500]
        remaining = 4000 - chars[0]
        console.append(line[:remaining])
        chars[0] += len(console[-1])
    safe = {name: getattr(builtins, name) for name in SAFE_NAMES}
    safe.update({"__import__": safe_import, "print": capture})
    namespace = {"__builtins__": safe, "__name__": "bot"}
    exec(compiled, namespace)
    decide = namespace.get("decide")
    if not callable(decide):
        raise BotError("decide must be a function.")
    return decide


def simulate(decide, prices, halt_on_drawdown=True):
    capital = MAX_POSITION * prices[0]
    cash, position, trades, peak = 0.0, 0, 0, 0.0
    halted = False
    state = {}
    equity = [0.0] * len(prices)
    for tick in range(1, len(prices)):
        price = prices[tick]
        if not halted:
            target = decide(prices[:tick], position, state)
            if isinstance(target, bool) or not isinstance(target, (int, float)) or not math.isfinite(target):
                raise BotError(f"At tick {tick}, decide must return a finite number of shares (for example100, -100 or0).")
            target = int(max(-MAX_POSITION, min(MAX_POSITION, target)))
            if target != position:
                quantity = target - position
                cash -= quantity * price + abs(quantity) * price * FEE_BPS / 1e4
                position = target
                trades += 1
        equity[tick] = cash + position * price
        peak = max(peak, equity[tick])
        if halt_on_drawdown and not halted and (peak - equity[tick]) / capital * 100 > RISK_LIMIT:
            cash += position * price - abs(position) * price * FEE_BPS / 1e4
            position, halted = 0, True
            equity[tick] = cash
    changes = [(equity[i] - equity[i - 1]) / capital for i in range(1, len(equity))]
    std = statistics.pstdev(changes)
    sharpe = statistics.fmean(changes) / std * math.sqrt(len(changes)) if std > 0 else 0.0
    high, max_drawdown = 0.0, 0.0
    for value in equity:
        high = max(high, value)
        max_drawdown = max(max_drawdown, (high - value) / capital * 100)
    return {
        "pnl": equity[-1], "return_pct": equity[-1] / capital * 100,
        "sharpe": sharpe, "max_drawdown_pct": max_drawdown,
        "trades": trades, "halted": halted,
    }, [100 * (1 + value / capital) for value in equity]


def validate_request(request):
    if not isinstance(request, dict):
        raise BotError("The editor could not read the test settings.")
    markets = request.get("markets")
    kind = request.get("kind", "single")
    if kind not in {"single", "robustness", "daily"}:
        raise BotError("Choose a single, robustness or daily test.")
    expected = 20 if kind == "robustness" else 1
    if not isinstance(markets, list) or len(markets) != expected or len(markets) > MAX_MARKETS:
        raise BotError(f"This test needs exactly {expected} market samples.")
    for market in markets:
        if not isinstance(market, dict):
            raise BotError("The market sample could not be read.")
        seed = market.get("seed")
        if isinstance(seed, bool) or not isinstance(seed, int) or not 0 <= seed < 2**32:
            raise BotError("The market seed is invalid.")
        prices = market.get("prices")
        if not isinstance(prices, list) or not 2 <= len(prices) <= MAX_TICKS:
            raise BotError("A market must contain2–2,000 price ticks.")
        if any(isinstance(value, bool) or not isinstance(value, (int, float))
               or not math.isfinite(value) or not 1e-9 <= value <= 1e9 for value in prices):
            raise BotError("Market prices must be positive finite numbers.")
    return markets, kind


def execute_request(request, progress=None):
    markets, kind = validate_request(request)
    code = request.get("code")
    check_source(code)
    console, runs, chart = [], [], None
    for index, sample in enumerate(markets):
        # Fresh globals, imports and state for every market: no cross-market memory.
        decide = load_bot(code, console)
        prices = sample["prices"]
        bot, equity = simulate(decide, prices)
        benchmark, benchmark_equity = simulate(lambda prices, position, state: MAX_POSITION, prices, False)
        runs.append({"seed": sample["seed"], "return_pct": bot["return_pct"],
                     "benchmark_return_pct": benchmark["return_pct"],
                     "excess_pct": bot["return_pct"] - benchmark["return_pct"],
                     "halted": bot["halted"], "trades": bot["trades"],
                     "max_drawdown_pct": bot["max_drawdown_pct"], "sharpe": bot["sharpe"]})
        if chart is None:
            count = min(250, len(prices))
            ticks = sorted(set(round(i * (len(prices) - 1) / (count - 1)) for i in range(count)))
            chart = {"ticks": ticks, "market": [prices[i] / prices[0] * 100 for i in ticks],
                     "strategy": [equity[i] for i in ticks],
                     "benchmark": [benchmark_equity[i] for i in ticks]}
        if progress:
            progress(index + 1, len(markets))
    wins = sum(run["excess_pct"] > 1e-9 for run in runs)
    ties = sum(abs(run["excess_pct"]) <= 1e-9 for run in runs)
    return {
        "version": request.get("version", "markets-v1"), "kind": kind,
        "strategy": "custom", "market": request.get("market", "bull"), "lookback": None,
        "seeds": [sample["seed"] for sample in markets], "challenge": request.get("challenge"),
        "summary": {"markets": len(runs), "wins": wins, "ties": ties,
                    "losses": len(runs) - wins - ties, "win_rate_pct": wins / len(runs) * 100,
                    "median_return_pct": statistics.median(r["return_pct"] for r in runs),
                    "median_benchmark_return_pct": statistics.median(r["benchmark_return_pct"] for r in runs),
                    "median_excess_pct": statistics.median(r["excess_pct"] for r in runs),
                    "halted_markets": sum(r["halted"] for r in runs)},
        "runs": runs, "chart": chart, "console": console,
        "code_sha256": hashlib.sha256(code.encode()).hexdigest(),
    }


def error_details(error):
    line = getattr(error, "line", None)
    trace = error.__traceback__
    while trace:
        if trace.tb_frame.f_code.co_filename == "bot.py":
            line = trace.tb_lineno
        trace = trace.tb_next
    message = str(error)[:600] or type(error).__name__
    if line and not message.startswith(f"Line {line}:"):
        message = f"Line {line}: {message}"
    return {"error": message, "line": line}


def run_browser_json(payload, progress=None):
    try:
        return json.dumps({"ok": True, "result": execute_request(json.loads(payload), progress)}, allow_nan=False)
    except BaseException as error:
        return json.dumps({"ok": False, **error_details(error)})
