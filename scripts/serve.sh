#!/usr/bin/env bash
# Local run helper: loads .env (or .env.example) and starts the API or the MCP server.
# usage: scripts/serve.sh api|mcp
set -euo pipefail
cd "$(dirname "$0")/.."
set -a; if [ -f .env ]; then . ./.env; else . ./.env.example; fi; set +a
case "${1:-api}" in
  api) exec .venv/bin/uvicorn app.api.main:app --host 127.0.0.1 --port "${API_PORT:-8000}" ;;
  mcp) exec .venv/bin/python -m app.mcp_server.server --transport http --host 127.0.0.1 --port "${MCP_PORT:-8001}" ;;
  *) echo "usage: $0 api|mcp" >&2; exit 2 ;;
esac
