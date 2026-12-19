#!/usr/bin/env bash
# One command: fake Telegram + API + worker + scripted end-to-end demo. Run from repo root.
set -e
ROOT="$(cd "$(dirname "$0")/.." && pwd)"; cd "$ROOT"
export PYTHONPATH="$ROOT/services/api:$ROOT" VYUH_ENV=development DATABASE_URL="sqlite+pysqlite:///$ROOT/demo_stack.db" \
  TELEGRAM_BOT_API_ENABLED=true TELEGRAM_BOT_TOKEN=abc TELEGRAM_WEBHOOK_SECRET=s3cret TELEGRAM_API_BASE=http://127.0.0.1:8099
rm -f "$ROOT/demo_stack.db"
python3 scripts/fake_tg.py > /tmp/fake_tg.log 2>&1 & P1=$!
python3 -m uvicorn app.main:app --app-dir services/api --port 8000 > /tmp/api.log 2>&1 & P2=$!
for i in $(seq 1 30); do curl -s localhost:8000/docs >/dev/null && break; sleep 1; done
(cd services/worker && python3 -m worker.main > /tmp/worker.log 2>&1) & P3=$!
trap 'kill $P1 $P2 $P3 2>/dev/null' EXIT
python3 scripts/run_demo.py "${1:-/tmp/demo_report.pdf}"
