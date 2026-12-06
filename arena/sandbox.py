import ast
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

RUNNER = Path(__file__).with_name("sandbox_runner.py")
ALLOWED_IMPORTS = {"math", "statistics"}
BLOCKED_NAMES = {
    "eval", "exec", "compile", "open", "input", "getattr", "setattr", "delattr", "globals",
    "locals", "vars", "breakpoint", "memoryview", "help", "exit", "quit", "type", "object",
}
MAX_CODE_CHARS = 20_000
TIMEOUT_SECONDS = float(os.environ.get("SANDBOX_TIMEOUT_SECONDS", "5"))


class SandboxError(Exception):
    pass


def check_source(code: str) -> None:
    if not code or not code.strip():
        raise SandboxError("Your file is empty.")
    if len(code) > MAX_CODE_CHARS:
        raise SandboxError(f"Your file is too long (limit {MAX_CODE_CHARS:,} characters).")
    try:
        tree = ast.parse(code)
    except SyntaxError as e:
        raise SandboxError(f"Syntax error on line {e.lineno}: {e.msg}")

    for node in ast.walk(tree):
        line = getattr(node, "lineno", "?")
        if isinstance(node, ast.Import):
            modules = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                raise SandboxError(f"Line {line}: relative imports are not allowed.")
            modules = [node.module or ""]
        else:
            modules = []
        for module in modules:
            if module.split(".")[0] not in ALLOWED_IMPORTS:
                raise SandboxError(f"Line {line}: import of {module} is not allowed. You can import math and statistics.")
        if isinstance(node, ast.Attribute) and node.attr.startswith("_"):
            raise SandboxError(f"Line {line}: names starting with _ are not allowed after a dot.")
        if isinstance(node, ast.Name) and (node.id.startswith("__") or node.id in BLOCKED_NAMES):
            raise SandboxError(f"Line {line}: {node.id} is not allowed.")
        if isinstance(node, (ast.Global, ast.Nonlocal, ast.AsyncFunctionDef, ast.Await)):
            raise SandboxError(f"Line {line}: {type(node).__name__.lower()} is not allowed.")

    has_decide = any(isinstance(n, ast.FunctionDef) and n.name == "decide" for n in tree.body)
    if not has_decide:
        raise SandboxError("Your file needs a decide(prices, position, state) function.")


def run_untrusted(code: str, prices, max_position: int, timeout: float | None = None) -> list[int]:
    timeout = TIMEOUT_SECONDS if timeout is None else timeout
    payload = json.dumps({
        "code": code,
        "prices": [float(p) for p in prices],
        "max_position": int(max_position),
    })
    with tempfile.TemporaryDirectory() as workdir:
        try:
            proc = subprocess.run(
                [sys.executable, "-I", "-S", str(RUNNER)],
                input=payload,
                capture_output=True,
                text=True,
                timeout=timeout,
                cwd=workdir,
                env={},
            )
        except subprocess.TimeoutExpired:
            raise SandboxError(f"Your bot took longer than {timeout:g} seconds.")

    lines = proc.stdout.strip().splitlines()
    if not lines:
        raise SandboxError("Your bot crashed or went over its CPU or memory limit.")
    try:
        result = json.loads(lines[-1])
    except json.JSONDecodeError:
        raise SandboxError("Your bot crashed or went over its CPU or memory limit.")
    if not result.get("ok"):
        raise SandboxError(result.get("error", "Your bot failed."))
    targets = result["targets"]
    if len(targets) != len(prices) - 1:
        raise SandboxError("Your bot didn't make a decision for every tick.")
    return targets


def run_bot_code(code: str, prices, max_position: int, timeout: float | None = None) -> list[int]:
    check_source(code)
    return run_untrusted(code, prices, max_position, timeout)
