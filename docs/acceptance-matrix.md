# VYUH Requirement & Acceptance Matrix (Phases 1–4)

| Phase / Module | Implementation Status | Verification & Live Acceptance Status |
| :--- | :--- | :--- |
| **Phase 3: Deterministic & Language Extraction** | **COMPLETE** (spans, normalization, EN/TA/Tanglish/Mixed, classification) | Verified in `test_vyuh_phase3_4.py` (SQLite) |
| **Phase 3: Validated Contextual Interface & Versioning** | **COMPLETE** (span-verified proposals, `ExtractionRun` versioning, dedupe) | Verified in `test_vyuh_phase3_4.py`; external LLM weights not connected |
| **Phase 4: Temporal History & Relationship Revisions** | **COMPLETE** (`ObservationRevision`, `RelationshipRevision`, unknown timestamp preservation) | Verified in `test_vyuh_phase3_4.py` |
| **Phase 4: Historical Case Replay (`/replay`)** | **COMPLETE** (excludes later-recorded items, restores revisions as-of, RBAC enforced) | Verified in `test_vyuh_phase3_4.py` |
| **Phase 4: Frontend Evidence Detail & Replay UI** | **COMPLETE** (highlighted source spans, `as_of` replay form, chronological timeline) | Verified via `tsc --noEmit` & `npm run build` |
| **PostgreSQL Live Integration Run** | **PARTIAL (Implemented, Not Executed on Live PG)** | Automated `pytest` ran on SQLite (`TEST_DATABASE_URL` not set) |
| **External Messaging APIs (WhatsApp / Telegram)** | **DISABLED STUB** | **NOT LIVE / NOT COMPLETE** |
