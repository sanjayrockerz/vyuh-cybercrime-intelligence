"""API request and response schemas."""

from datetime import datetime
from typing import Any, Optional
from pydantic import BaseModel, Field, field_validator


class UserOut(BaseModel):
    id: str
    username: str
    full_name: str
    role: str
    unit: str
    is_dev_identity: bool


class OverviewMetricsOut(BaseModel):
    total_cases: int
    open_cases: int
    total_conversations: int
    total_messages: int
    total_evidence_records: int
    pending_reviews: int
    approved_reviews: int
    possible_links: int = 0
    processing_pending: int = 0
    processing_running: int = 0
    processing_failed: int = 0
    audit_events_count: int
    external_messaging_enabled: bool
    environment: str


class GraphNodeOut(BaseModel):
    id: str
    node_type: str  # case | evidence | shared_ref
    code: str
    subtitle: str
    description: str
    case_id: Optional[str] = None
    evidence_id: Optional[str] = None


class GraphEdgeOut(BaseModel):
    id: str
    source: str
    target: str
    label: str


class GraphResponseOut(BaseModel):
    nodes: list[GraphNodeOut]
    edges: list[GraphEdgeOut]


class ActivityLogOut(BaseModel):
    id: str
    case_id: Optional[str] = None
    case_number: str
    event_text: str
    status: str  # completed | pending_review | rejected
    created_at: datetime


class ProcessingJobOut(BaseModel):
    id: str
    idempotency_key: str
    job_type: str
    case_id: str
    evidence_record_id: str
    status: str
    attempts: int
    max_attempts: int
    worker_id: Optional[str] = None
    last_error: Optional[str] = None
    created_at: datetime
    updated_at: datetime
    completed_at: Optional[datetime] = None


class WorkerHeartbeatOut(BaseModel):
    worker_id: str
    status: str
    last_heartbeat_at: datetime
    processed_count: int
    failed_count: int


class OperationsStatusOut(BaseModel):
    counts_by_status: dict[str, int]
    workers: list[WorkerHeartbeatOut]
    failed_jobs: list[ProcessingJobOut]


class TimelineEntryOut(BaseModel):
    id: str
    entry_type: str  # evidence_event | observation | review_decision | audit_event
    title: str
    details: str
    valid_time: datetime
    system_time: datetime


class CaseCreateIn(BaseModel):
    case_number: str = Field(..., min_length=3, max_length=64)
    title: str = Field(..., min_length=3, max_length=256)
    scam_category: str = Field(default="financial_fraud", max_length=64)
    jurisdiction_unit: str = Field(default="Chennai Cyber Crime Wing", max_length=128)
    reported_loss_inr: float = Field(default=0.0, ge=0.0)
    summary: str = Field(default="", max_length=4000)

    @field_validator("case_number", "title")
    @classmethod
    def not_blank(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("Field must not be blank")
        return cleaned


class CaseOut(BaseModel):
    id: str
    case_number: str
    title: str
    scam_category: str
    status: str
    jurisdiction_unit: str
    reported_loss_inr: float
    summary: str
    created_by_id: str
    created_at: datetime
    updated_at: datetime


class EvidenceCreateIn(BaseModel):
    evidence_type: str = Field(..., min_length=2, max_length=64)
    title: str = Field(..., min_length=2, max_length=256)
    raw_content: str = Field(..., min_length=1, max_length=50000)
    device_particulars: dict[str, Any] = Field(default_factory=dict)
    observed_at: Optional[datetime] = None


class EvidenceCorrectionIn(BaseModel):
    notes: str = Field(..., min_length=3, max_length=2000)
    valid_time: Optional[datetime] = None


class EvidenceRecordOut(BaseModel):
    id: str
    case_id: str
    source_message_id: Optional[str] = None
    evidence_type: str
    title: str
    raw_content: str
    sha256_digest: str
    hash_algorithm: str
    device_particulars: dict[str, Any]
    acquired_at: datetime
    acquired_by_id: str
    bsa_63_part_a_ready: bool
    bsa_63_part_b_signed_by_id: Optional[str] = None


class EvidenceEventOut(BaseModel):
    id: str
    evidence_record_id: str
    event_type: str
    actor_id: str
    notes: str
    valid_time: datetime
    system_time: datetime


class ObservationOut(BaseModel):
    id: str
    case_id: str
    evidence_record_id: str
    observation_type: str
    tier: str
    indicator_type: Optional[str] = None
    indicator_value: Optional[str] = None
    summary_text: str
    confidence: float
    language_code: Optional[str] = None
    observed_at: Optional[datetime] = None
    is_derived: bool
    extraction_version: int = 1
    observation_category: str = "OBSERVED_IDENTIFIER"
    normalized_value: Optional[str] = None
    source_span_text: Optional[str] = None
    span_start: Optional[int] = None
    span_end: Optional[int] = None
    extraction_method: str = "deterministic_parser"
    parser_version: str = "1.0.0"
    review_status: str = "pending_review"
    ambiguity_flag: bool = False
    created_at: datetime


class ConversationOut(BaseModel):
    id: str
    case_id: str
    provider: str
    external_thread_id: str
    participant_label: str
    consent_opt_in: bool
    csw_expires_at: Optional[datetime] = None
    status: str
    created_at: datetime


class MessageOut(BaseModel):
    id: str
    conversation_id: str
    provider: str
    provider_message_id: str
    direction: str
    sender_external_id: str
    body_text: str
    delivery_status: str
    error_code: Optional[str] = None
    error_detail: Optional[str] = None
    occurred_at: datetime


class ReviewDecisionOut(BaseModel):
    id: str
    case_id: str
    target_type: str
    target_id: str
    decision: str
    reviewer_id: Optional[str] = None
    rationale: str
    decided_at: Optional[datetime] = None
    created_at: datetime


class ReviewSubmitIn(BaseModel):
    decision: str = Field(..., pattern="^(approved|rejected|needs_more_evidence)$")
    rationale: str = Field(..., min_length=3, max_length=2000)


class AnalysisRunIn(BaseModel):
    task_type: str = Field(..., pattern="^(summarization|extraction|contradiction_review|evidence_completeness)$")


class CaseReportOut(BaseModel):
    generated_at: datetime
    case: CaseOut
    integrity_manifest: list[dict[str, Any]]
    approved_findings: list[dict[str, Any]]
    review_history: list[ReviewDecisionOut]


class HypothesisDetailOut(BaseModel):
    id: str
    case_id: str
    hypothesis_code: str
    subject_identifier: str
    title: str
    proposed_explanation: str
    supporting_observation_ids: list[str]
    conflicting_observation_ids: list[str]
    source_evidence_ids: list[str]
    alternative_explanations: list[str]
    unresolved_questions: list[str]
    analysis_version: int
    review_status: str
    version: int
    review_decision_id: Optional[str] = None
    rationale: str
    created_at: datetime


class HypothesisDecideIn(BaseModel):
    target_status: str = Field(..., pattern="^(UNDER_REVIEW|NEEDS_INFORMATION|ACCEPTED|REJECTED|SUPERSEDED)$")
    rationale: str = Field(..., min_length=3, max_length=2000)
    expected_version: Optional[int] = Field(default=None, ge=1)
    idempotency_key: Optional[str] = Field(default=None, max_length=128)
    correction_notes: Optional[str] = Field(default=None, max_length=2000)


class ContradictionOut(BaseModel):
    id: str
    case_id: str
    earlier_observation_id: Optional[str] = None
    later_observation_id: Optional[str] = None
    source_evidence_ids: list[str]
    earlier_timestamp: Optional[datetime] = None
    later_timestamp: Optional[datetime] = None
    explanation: str
    disposition: str
    disposition_reason: str
    reviewer_id: Optional[str] = None
    version: int
    reviewed_at: Optional[datetime] = None
    created_at: datetime


class ContradictionDisposeIn(BaseModel):
    disposition: str = Field(..., pattern="^(CONFIRMED|EXPLAINED|CLARIFICATION_REQUESTED|REJECTED)$")
    reason: str = Field(..., min_length=3, max_length=2000)
    expected_version: Optional[int] = Field(default=None, ge=1)


class EvidenceGapOut(BaseModel):
    id: str
    case_id: str
    gap_type: str
    reason: str
    evidence_ids: list[str]
    review_status: str
    resolution_history: list[dict[str, Any]]
    version: int
    created_at: datetime
    resolved_at: Optional[datetime] = None


class EvidenceGapResolveIn(BaseModel):
    new_status: str = Field(..., pattern="^(IN_REVIEW|RESOLVED|WAIVED)$")
    notes: str = Field(..., min_length=3, max_length=2000)
    expected_version: Optional[int] = Field(default=None, ge=1)


class ExtractionRunOut(BaseModel):
    id: str
    case_id: str
    evidence_record_id: str
    version: int
    extraction_method: str
    parser_version: str
    model_version: Optional[str] = None
    status: str
    language_detected: Optional[str] = None
    error_detail: Optional[str] = None
    created_at: datetime


class ExtractRequestIn(BaseModel):
    force_new_version: bool = True
    contextual_proposals: list[dict[str, Any]] = Field(default_factory=list)


class ObservationReviseIn(BaseModel):
    new_summary: str = Field(..., min_length=3, max_length=2000)
    new_value: Optional[str] = Field(default=None, max_length=256)
    reason: str = Field(..., min_length=3, max_length=1000)
    observed_at: Optional[datetime] = None


class ObservationRevisionOut(BaseModel):
    id: str
    observation_id: str
    case_id: str
    revision_number: int
    extraction_version: int
    previous_summary: Optional[str] = None
    new_summary: str
    previous_value: Optional[str] = None
    new_value: Optional[str] = None
    reason: str
    revised_by_id: Optional[str] = None
    observed_at: Optional[datetime] = None
    recorded_at: datetime
    revised_at: datetime


class RelationshipDetailOut(BaseModel):
    id: str
    case_id: str
    from_entity: str
    relation_type: str
    to_entity: str
    tier: str
    lifecycle_state: str
    verification_status: str
    supporting_evidence_ids: list[str]
    source_observation_ids: list[str]
    first_observed_at: Optional[datetime] = None
    last_observed_at: Optional[datetime] = None
    alternative_explanations: list[str]
    contradictory_evidence_ids: list[str]
    review_decision_id: Optional[str] = None
    valid_time: datetime
    system_time: datetime


class RelationshipRevisionOut(BaseModel):
    id: str
    relationship_id: str
    case_id: str
    revision_number: int
    previous_state: Optional[str] = None
    new_state: str
    previous_verification_status: Optional[str] = None
    new_verification_status: str
    reason: str
    reviewer_id: Optional[str] = None
    recorded_at: datetime


class CaseReplayOut(BaseModel):
    case_id: str
    as_of: datetime
    evidence_count: int
    evidence_records: list[EvidenceRecordOut]
    observations: list[ObservationOut]
    relationships: list[RelationshipDetailOut]
    review_decisions: list[ReviewDecisionOut]
