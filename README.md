# VYUH — Cybercrime Evidence Intelligence Prototype (Phases 1–6)

**Purpose:** TN Police Hackathon cybercrime evidence intelligence prototype.  
**Status:** Non-production prototype using synthetic case data and consenting test identities only. External messaging APIs remain **disabled by default** until authorized test credentials are configured.

## Running Tests

```powershell
.\services\api\.venv\Scripts\pytest.exe tests/test_vyuh_phase1.py tests/test_vyuh_phase2.py tests/test_vyuh_phase3_4.py tests/test_vyuh_phase5.py -v
```

## Reproducible Startup Commands

1. **Apply Migrations & Start FastAPI Backend:**
   ```powershell
   cd services/api
   .\.venv\Scripts\alembic.exe upgrade head
   .\.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8000
   ```
2. **Start Durable Worker:**
   ```powershell
   cd services/worker
   ..\api\.venv\Scripts\python.exe -m worker.main
   ```
3. **Start Next.js Command Centre:**
   ```powershell
   cd apps/web
   npm install
   npm run build
   npm run start
   ```
   Open `http://localhost:3000/overview`.
