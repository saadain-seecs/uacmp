#!/bin/sh
# Starts the API (demo data, simulated providers) and the web app. Ctrl+C stops both.
set -e
cd "$(dirname "$0")/backend"
[ -f uacmp.db ] || UACMP_MOCK_PROVIDERS=1 python3 -m uacmp.seed
UACMP_MOCK_PROVIDERS=1 python3 -m uvicorn uacmp.main:app --port 8000 &
API=$!
trap "kill $API" EXIT
cd ../frontend && [ -d node_modules ] || npm install
npm run dev
