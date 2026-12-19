# Run the combined prototype

Backend (Python 3.12): `pip install -r services/api/requirements.txt`

1. **API first** (creates tables in dev): `cd services/api && uvicorn app.main:app --port 8000`
2. **Worker** (extraction/correlation jobs): `cd services/worker && python -m worker.main`
3. **Web**: `cd apps/web && npm install && npm run dev` then open http://localhost:3000/honeypot
4. **One-command scripted demo** (fake Telegram + API + worker): `./scripts/run_demo_stack.sh`

Live platforms: copy `.env.example` to `.env`, fill the Telegram and/or WhatsApp values, expose
`/webhooks/telegram` and `/webhooks/whatsapp` publicly (e.g. ngrok), then `alembic upgrade head` for non-dev databases.
`TELEGRAM_API_BASE` is for local fake-server testing only. Leave it unset for the real Telegram.
