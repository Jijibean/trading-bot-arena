import builtins
import json
import math
import statistics
import sys
from types import ModuleType, SimpleNamespace

try:
    import resource
except ImportError:
    resource = None

MEMORY_BYTES = 512 * 1024 * 1024
CPU_SECONDS = 10

SAFE_NAMES = [
    "abs", "all", "any", "bool", "dict", "divmod", "enumerate", "filter", "float", "int",
    "isinstance", "len", "list", "map", "max", "min", "pow", "range", "reversed", "round",
    "set", "sorted", "str", "sum", "tuple", "zip", "True", "False", "None",
    "Exception", "ValueError", "TypeError", "IndexError", "KeyError", "ZeroDivisionError",
    "ArithmeticError", "StopIteration",
]

BLOCKED_EVENTS = (
    "open", "socket.", "subprocess.", "os.", "shutil.", "ctypes.", "import", "compile",
    "sys._getframe", "sys.settrace", "sys.setprofile", "sys.addaudithook", "code.",
    "urllib.", "http.", "ftplib.", "smtplib.", "webbrowser.", "marshal.", "pickle.",
    "builtins.input", "cpython.", "function.__new__", "object.__setattr__", "object.__delattr__",
)


def public_view(module):
    return SimpleNamespace(**{
        key: value for key, value in vars(module).items()
        if not key.startswith("_") and not isinstance(value, ModuleType)
    })


MODULES = {"math": public_view(math), "statistics": public_view(statistics)}


def safe_import(name, globals=None, locals=None, fromlist=(), level=0):
    if level or name not in MODULES:
        raise ImportError(f"Import of {name} is not allowed")
    return MODULES[name]


def limit_resources():
    if resource is None:
        return
    for name, value in (
        ("RLIMIT_CPU", CPU_SECONDS),
        ("RLIMIT_AS", MEMORY_BYTES),
        ("RLIMIT_FSIZE", 0),
        ("RLIMIT_NPROC", 0),
        ("RLIMIT_CORE", 0),
    ):
        if hasattr(resource, name):
            try:
                resource.setrlimit(getattr(resource, name), (value, value))
            except (ValueError, OSError):
                pass


def lock_down():
    allowed_exec = {"left": 1}

    def hook(event, args):
        if event == "exec":
            if allowed_exec["left"] > 0:
                allowed_exec["left"] -= 1
                return
            raise RuntimeError("exec is not allowed")
        if event.startswith(BLOCKED_EVENTS):
            raise RuntimeError(f"{event} is not allowed")

    sys.addaudithook(hook)


def fail(out, message):
    out.write(json.dumps({"ok": False, "error": message}) + "\n")
    out.flush()


def main():
    request = json.loads(sys.stdin.read())
    out = sys.stdout
    sys.stdout = sys.stderr
    prices = request["prices"]
    max_position = request["max_position"]

    safe = {name: getattr(builtins, name) for name in SAFE_NAMES}
    safe["__import__"] = safe_import
    safe["print"] = lambda *args, **kwargs: None
    namespace = {"__builtins__": safe, "__name__": "bot"}

    try:
        code = compile(request["code"], "bot.py", "exec")
    except SyntaxError as e:
        return fail(out, f"Syntax error on line {e.lineno}: {e.msg}")

    limit_resources()
    lock_down()

    tick = 0
    try:
        exec(code, namespace)
        decide = namespace.get("decide")
        if not callable(decide):
            return fail(out, "Your file needs a decide(prices, position, state) function.")
        position, state, targets = 0, {}, []
        for tick in range(1, len(prices)):
            target = decide(prices[:tick], position, state)
            if isinstance(target, bool) or not isinstance(target, (int, float)) or target != target:
                return fail(out, f"decide must return a number of shares, got {type(target).__name__} at tick {tick}")
            target = int(max(-max_position, min(max_position, target)))
            targets.append(target)
            position = target
    except MemoryError:
        return fail(out, f"Your bot used too much memory (at tick {tick}).")
    except RecursionError:
        return fail(out, f"Your bot recursed too deeply (at tick {tick}).")
    except BaseException as e:
        where = f" at tick {tick}" if tick else " while loading"
        return fail(out, f"{type(e).__name__}{where}: {e}")

    out.write(json.dumps({"ok": True, "targets": targets}) + "\n")
    out.flush()


if __name__ == "__main__":
    main()
