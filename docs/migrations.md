# Database Migration Instructions (Alembic)

Migrations in `services/api/alembic/versions/`:
1. `409428a950e8_initial_vyuh_schema.py` — Phase 1 core tables (12 tables)
2. `b9fbd634b50f_phase2_durable_jobs.py` — Phase 2 durable jobs, attempts, worker heartbeats
3. `b0863b1d4e87_phase3_4_extraction_temporal.py` — Phase 3 & 4 `extraction_runs`, `observation_revisions`, `relationship_revisions`, and span/classification/temporal columns on `observations` and `relationships`

## Apply Migrations
```powershell
cd services/api
.\.venv\Scripts\alembic.exe upgrade head
```
