#!/bin/sh
set -eu
t=$(mktemp -d)
export FORGE_DATA="$t/db" FORGE_HOME="$t/worker" OWNER_PASSWORD=local-browser-only-fixture
export SHOT="$t/preview.png" URL=http://127.0.0.1:18767
mkdir "$FORGE_HOME"
echo "$t"
python -m uvicorn forge.controller:factory --factory --host 127.0.0.1 --port 18767 --no-access-log >"$t/server.log" 2>&1 &
pid=$!
trap 'kill "$pid" 2>/dev/null || true; wait "$pid" || true' EXIT
sleep 1
kill -0 "$pid"
node tests/browser.cjs
