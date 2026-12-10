#!/usr/bin/env bash
# README 60-second quickstart smoke test (offline, no API keys).
set -euo pipefail
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

PYTHON="${PYTHON:-python3}"
VENV="$REPO_ROOT/.venv"
if [[ ! -d "$VENV" ]]; then
  "$PYTHON" -m venv "$VENV"
fi
# shellcheck disable=SC1091
source "$VENV/bin/activate"
python -m pip install --upgrade pip >/dev/null
pip install -e ".[dev]" >/dev/null

SMOKE_ROOT="$(mktemp -d)"
cleanup() { rm -rf "$SMOKE_ROOT"; }
trap cleanup EXIT

mcpforge new quick-srv -o "$SMOKE_ROOT"
mcpforge check "$SMOKE_ROOT/quick-srv/src/quick_srv/server.py"
mcpforge inspect "$SMOKE_ROOT/quick-srv/src/quick_srv/server.py" \
  --call ping \
  --args '{"message":"ok"}' \
  --no-trace

echo "README quickstart smoke test passed."