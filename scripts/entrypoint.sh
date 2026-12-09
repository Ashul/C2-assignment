#!/usr/bin/env bash
# Seed the hashed keystore, build the index on first run (skipped if current), then run the command.
set -euo pipefail
python -m app.cli seed-keys
python -m app.cli ingest > /dev/null
exec "$@"
