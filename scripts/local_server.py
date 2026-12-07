"""Start the local strategy tester; never stop unrelated processes."""
import argparse
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.request
import webbrowser

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
PIDFILE = DATA / "server.json"
PORT = 8778
URL = f"http://127.0.0.1:{PORT}"


def read_json(url):
    # Local traffic must not use any inherited corporate HTTP proxy.
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(url, timeout=2) as response:
        return json.load(response)


def healthy():
    try:
        return read_json(URL + "/api/ops").get("service") == "bot-arena-local"
    except (OSError, ValueError):
        return False


def matches(pid):
    try:
        command = subprocess.check_output(["ps", "-p", str(pid), "-o", "command="], text=True).strip()
        return "uvicorn" in command and "main:app" in command and str(PORT) in command and str(ROOT) in command
    except (OSError, subprocess.CalledProcessError):
        return False


def stop():
    if not PIDFILE.exists():
        print("No tracked BotArena process to stop.")
        return
    try:
        info = json.loads(PIDFILE.read_text())
        pid = int(info["pid"])
    except (ValueError, KeyError, TypeError):
        print("The project PID file is invalid; no process was stopped.")
        return
    if matches(pid):
        os.kill(pid, signal.SIGTERM)
        for _ in range(30):
            if not matches(pid):
                break
            time.sleep(.2)
        print("Stopped BotArena.")
    else:
        print("The tracked BotArena process has already exited; no other process was stopped.")
    PIDFILE.unlink(missing_ok=True)


def start(open_browser=False):
    DATA.mkdir(exist_ok=True)
    if healthy():
        print(f"BotArena is already running: {URL}")
        if open_browser:
            webbrowser.open(URL)
        return
    # Reject a port occupied by another application instead of taking it over.
    import socket
    with socket.socket() as sock:
        if sock.connect_ex(("127.0.0.1", PORT)) == 0:
            raise SystemExit(f"Port {PORT} belongs to another process. Stop it or choose another port in this launcher.")
    env = {**os.environ, "ARENA_DATA_DIR": str(DATA),
           "DATABASE_URL": "sqlite:///" + str(DATA / "arena.db"),
           "ROUND_INTERVAL_SECONDS": "0", "PYTHONUNBUFFERED": "1"}
    with (DATA / "server.log").open("ab") as log:
        process = subprocess.Popen([str(ROOT / ".venv/bin/python"), "-m", "uvicorn", "main:app",
            "--app-dir", str(ROOT), "--host", "127.0.0.1", "--port", str(PORT), "--no-access-log"],
            cwd=ROOT, stdin=subprocess.DEVNULL, stdout=log, stderr=log, env=env, start_new_session=True)
    PIDFILE.write_text(json.dumps({"pid": process.pid, "url": URL}))
    for _ in range(80):
        if healthy():
            print(f"Trading Bot Arena is running locally: {URL}")
            print(f"Logs and databases: {DATA}")
            if open_browser:
                webbrowser.open(URL)
            return
        if process.poll() is not None:
            raise SystemExit(f"Server exited. Read {DATA / 'server.log'} for details.")
        time.sleep(.25)
    raise SystemExit(f"Startup is taking longer than expected. Read {DATA / 'server.log'}.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["start", "stop", "status"])
    parser.add_argument("--open", action="store_true")
    args = parser.parse_args()
    if args.action == "stop":
        stop()
    elif args.action == "status":
        print(URL if healthy() else "BotArena is stopped.")
    else:
        start(args.open)
