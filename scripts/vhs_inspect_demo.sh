#!/usr/bin/env bash
set -euo pipefail
mcpforge inspect /tmp/vhs-mcpforge-demo/myserver/src/myserver/server.py \
  --call ping \
  --args '{"message":"hello forge"}' \
  --no-trace