# VYUH Architecture (Phases 1–4)

## Phase 3: Hybrid Evidence Extraction Engine
Implemented in [hybrid_extraction.py](file:///c:/Users/motis/Downloads/TN_Polics/services/api/app/services/hybrid_extraction.py):
- **Deterministic Parser:** Extracts phone numbers (`+91` normalized), emails, URLs, UPI VPAs, IFSCs, UTRs, `REF-*` tokens, and Luhn-checked 15-digit IMEIs with 0-based `[span_start, span_end)` Unicode code-point offsets and separate `normalized_value`. Invalid Luhn IMEIs are classified as `UNVERIFIED_CLAIM` with `ambiguity_flag=True` and queued for human review.
- **Language Analysis:** Classifies `en`, `ta` (Tamil Unicode `\u0B80-\u0BFF`), `tanglish`, and `mixed`, preserving untouched original Unicode and flagging uncertain vernacular interpretations (`tanglish`, `mixed`) for human review.
- **Validated Contextual Extraction:** Validates optional structured proposals against exact source slices (`raw_content[span_start:span_end] == source_span_text`), rejecting unsupported spans or hallucinations.
- **Versioning & Deduplication:** Tracks `ExtractionRun` (`version = 1, 2, ...`), computes deterministic `stable_key`s, and prevents duplicate accepted observations on reprocessing while preserving earlier versions.

## Phase 4: Temporal Evidence Intelligence & Replay
Implemented in [intelligence_pipeline.py](file:///c:/Users/motis/Downloads/TN_Polics/services/api/app/services/intelligence_pipeline.py) and [routes.py](file:///c:/Users/motis/Downloads/TN_Polics/services/api/app/api/routes.py):
- **Temporal Distinction:** Separates `observed_at` (never fabricated when unknown), `acquired_at` / `recorded_at`, and `revised_at` across `EvidenceRecord`, `EvidenceEvent`, `ObservationRevision`, and `RelationshipRevision`.
- **Temporal Relationship History:** Stores `supporting_evidence_ids`, `source_observation_ids`, `first_observed_at`, `last_observed_at`, `verification_status`, `alternative_explanations`, `contradictory_evidence_ids`, and `review_decision_id`; preserves rejected and superseded relationships.
- **Historical Case Replay:** `GET /api/v1/cases/{case_id}/replay?as_of=...` reconstructs case state as recorded at `as_of` (excluding records recorded later even if their claimed `observed_at` is earlier) while enforcing current access permissions.
