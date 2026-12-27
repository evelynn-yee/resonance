#!/bin/sh
set -eu
t=$(mktemp -d)
export DATA_DIR="$t/data" CONFIG_DIR="$t/config" OWNER_PASSWORD=synthetic-browser-test
export URL=http://127.0.0.1:18766 SHOT="$t/preview.png" ENABLE_OPENAI=no LLAMA_ORIGIN=''
echo "$t"
python -m uvicorn distillery.main:app --host 127.0.0.1 --port 18766 >"$t/server.log" 2>&1 &
pid=$!
trap 'kill "$pid" 2>/dev/null || true; wait "$pid" || true' EXIT
sleep 1
kill -0 "$pid"
node tests/browser.cjs
python -m zipfile -t "$SHOT.zip"
