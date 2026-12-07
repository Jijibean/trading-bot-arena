#!/bin/zsh
set -euo pipefail
cd -- "${0:A:h}"
if [[ ! -x .venv/bin/python ]]; then
  if ! command -v uv >/dev/null; then
    print 'Install uv first: https://docs.astral.sh/uv/getting-started/installation/'
    exit 1
  fi
  uv venv --python 3.12 .venv
  uv pip install --python .venv/bin/python -r requirements.txt
fi
exec .venv/bin/python scripts/local_server.py start --open
