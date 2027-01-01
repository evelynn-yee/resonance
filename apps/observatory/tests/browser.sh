#!/bin/sh
set -eu
t=$(mktemp -d)
export OBSERVATORY_CONFIG="$t/config" OBSERVATORY_DATA="$t/data"
export OBSERVATORY_PASSWORD=synthetic-browser-test OBSERVATORY_INGEST='' LLAMA_ORIGIN=''
export URL=http://127.0.0.1:18765
python -m uvicorn observatory.main:app --host 127.0.0.1 --port 18765 --no-access-log >"$t/server.log" 2>&1 &
pid=$!
trap 'kill "$pid" 2>/dev/null || true; wait "$pid" || true' EXIT
sleep 1
kill -0 "$pid"
node tests/browser.cjs
node tests/browser_cards.cjs
node tests/model_plan.cjs
