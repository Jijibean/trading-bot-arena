SHELL := /bin/sh
PYTHON ?= python3
COMPOSE ?= docker compose
.PHONY: help setup install dev run stop status up down logs check check-config test package editor

help:
	@printf '%s\n' 'make run     Start the simple Arena at http://127.0.0.1:8778' 'make up      Build/start Arena + Prometheus + Grafana in Docker' 'make down    Stop Docker services; preserve named volumes' 'make check   Exercise the running Docker stack' 'make test    Run the full local Python test suite' 'make package Create the small AWS course artifact'

# A random admin secret is generated once; never print it or put it in Compose.
setup:
	@$(PYTHON) -c 'import os,secrets; from pathlib import Path; p=Path(os.environ.get("GRAFANA_PASSWORD_FILE","data/grafana-admin-password")); p.parent.mkdir(parents=True,exist_ok=True); fd=os.open(p,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600) if not p.exists() else None; os.write(fd,(secrets.token_urlsafe(36)+"\n").encode()) if fd is not None else None; os.close(fd) if fd is not None else None; p.chmod(0o600); print("Grafana secret ready (0600):",p)'

install:
	@if [ ! -x .venv/bin/python ]; then if command -v uv >/dev/null 2>&1; then uv venv --python 3.12; elif command -v python3.12 >/dev/null 2>&1; then python3.12 -m venv .venv; else $(PYTHON) -m venv .venv; fi; fi
	@if command -v uv >/dev/null 2>&1; then uv pip install --python .venv/bin/python -r requirements-runtime.txt; else .venv/bin/python -m pip install -r requirements-runtime.txt; fi

dev: install
	@if command -v uv >/dev/null 2>&1; then uv pip install --python .venv/bin/python -r requirements-dev.txt; else .venv/bin/python -m pip install -r requirements-dev.txt; fi

run: install setup
	ARENA_MODE=local .venv/bin/python scripts/local_server.py start --open

stop:
	.venv/bin/python scripts/local_server.py stop

status:
	.venv/bin/python scripts/local_server.py status

up: setup
	$(COMPOSE) up -d --build --wait --wait-timeout 180

down:
	$(COMPOSE) down

logs:
	$(COMPOSE) logs --tail=100 -f

check-config: dev setup
	.venv/bin/python scripts/check_stack.py --static
	$(COMPOSE) config --quiet
	$(COMPOSE) -f compose.yaml -f compose.aws.yaml config --quiet

check:
	.venv/bin/python scripts/check_stack.py --runtime

test: dev
	.venv/bin/python -m pytest -q

package:
	$(PYTHON) scripts/package_course.py

editor:
	npm ci
	npm run build:editor
	.venv/bin/python scripts/vendor_python.py
