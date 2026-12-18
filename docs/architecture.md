# VYUH Architecture (Phases 1–6)

## Phase 5: Evidence Review Engine
Implemented in [review_engine.py](file:///c:/Users/motis/Downloads/TN_Polics/services/api/app/services/review_engine.py) and [routes.py](file:///c:/Users/motis/Downloads/TN_Polics/services/api/app/api/routes.py):
- **Hypothesis Lifecycle:** Explicit states `PROPOSED`, `UNDER_REVIEW`, `NEEDS_INFORMATION`, `ACCEPTED`, `REJECTED`, `SUPERSEDED` with enforced state-transition validation, optimistic concurrency (`expected_version`), idempotency (`idempotency_key`), and cross-case source evidence access checks.
- **Contradiction Review:** Persists inconsistencies in `contradictions` with reviewer dispositions (`CONFIRMED`, `EXPLAINED`, `CLARIFICATION_REQUESTED`, `REJECTED`) while keeping original evidence immutable.
- **Evidence Gap Review:** Persists transparent completeness gaps in `evidence_gaps` with `resolution_history` (`OPEN` -> `IN_REVIEW` -> `RESOLVED` / `WAIVED`).

## Phase 6: Police Command Centre Frontend
Implemented in [AppShell.tsx](file:///c:/Users/motis/Downloads/TN_Polics/apps/web/src/components/AppShell.tsx), [overview/page.tsx](file:///c:/Users/motis/Downloads/TN_Polics/apps/web/src/app/overview/page.tsx), [evidence/page.tsx](file:///c:/Users/motis/Downloads/TN_Polics/apps/web/src/app/evidence/page.tsx), and [cases/[id]/page.tsx](file:///c:/Users/motis/Downloads/TN_Polics/apps/web/src/app/cases/%5Bid%5D/page.tsx):
- **Design System:** Navy sidebar (`#102438`), deep navy profile card (`#0B1B2B`), `#F3F6F9` canvas, `#087F83` teal accents, evidence blue (`#2563A6`), pending amber (`#A66A12`), grouped navigation (`COMMAND`, `EVIDENCE`, `WORKSPACE`), and CSS Grid `minmax(0, 1fr)` layout with `fitView` padding (`0.2`) to prevent graph clipping and horizontal overflow.
