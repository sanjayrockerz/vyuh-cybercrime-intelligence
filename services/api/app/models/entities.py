"""SQLAlchemy models for VYUH Phase 1.

All 12 required tables with explicit foreign keys and strict separation
between immutable original evidence and derived analytical observations.
"""

from datetime import datetime, timezone
from uuid import uuid4
from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


def _uuid() -> str:
    return str(uuid4())


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    username: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    full_name: Mapped[str] = mapped_column(String(128), nullable=False)
    role: Mapped[str] = mapped_column(
        String(32), nullable=False, default="investigator"
    )  # admin | supervisor | investigator | forensic_expert | viewer
    unit: Mapped[str] = mapped_column(String(128), nullable=False, default="TN-CCW")
    is_dev_identity: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)

    memberships: Mapped[list["CaseMembership"]] = relationship(back_populates="user")


class Case(Base):
    __tablename__ = "cases"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    case_number: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    title: Mapped[str] = mapped_column(String(256), nullable=False)
    scam_category: Mapped[str] = mapped_column(String(64), nullable=False, default="financial_fraud")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="open")  # open | triage | review | closed
    jurisdiction_unit: Mapped[str] = mapped_column(String(128), nullable=False, default="Chennai Cyber Crime Wing")
    reported_loss_inr: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    summary: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_by_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False)

    memberships: Mapped[list["CaseMembership"]] = relationship(back_populates="case", cascade="all, delete-orphan")
    conversations: Mapped[list["Conversation"]] = relationship(back_populates="case", cascade="all, delete-orphan")
    evidence_records: Mapped[list["EvidenceRecord"]] = relationship(back_populates="case", cascade="all, delete-orphan")


class CaseMembership(Base):
    __tablename__ = "case_memberships"
    __table_args__ = (UniqueConstraint("case_id", "user_id", name="uq_case_user_membership"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    case_id: Mapped[str] = mapped_column(String(36), ForeignKey("cases.id", ondelete="CASCADE"), nullable=False)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    case_role: Mapped[str] = mapped_column(
        String(32), nullable=False, default="investigator"
    )  # lead_io | investigator | forensic_expert | viewer
    assigned_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)

    case: Mapped["Case"] = relationship(back_populates="memberships")
    user: Mapped["User"] = relationship(back_populates="memberships")


class Conversation(Base):
    __tablename__ = "conversations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    case_id: Mapped[str] = mapped_column(String(36), ForeignKey("cases.id", ondelete="CASCADE"), nullable=False)
    provider: Mapped[str] = mapped_column(String(32), nullable=False)  # whatsapp_cloud | telegram_bot | manual_import
    external_thread_id: Mapped[str] = mapped_column(String(128), nullable=False)
    participant_label: Mapped[str] = mapped_column(String(128), nullable=False)
    consent_opt_in: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    csw_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="active")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)

    case: Mapped["Case"] = relationship(back_populates="conversations")
    messages: Mapped[list["Message"]] = relationship(back_populates="conversation", cascade="all, delete-orphan")


class Message(Base):
    __tablename__ = "messages"
    __table_args__ = (
        UniqueConstraint("provider", "provider_message_id", name="uq_provider_message_id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    conversation_id: Mapped[str] = mapped_column(String(36), ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False)
    provider: Mapped[str] = mapped_column(String(32), nullable=False)
    provider_message_id: Mapped[str] = mapped_column(String(128), nullable=False)
    direction: Mapped[str] = mapped_column(String(16), nullable=False)  # inbound | outbound
    sender_external_id: Mapped[str] = mapped_column(String(128), nullable=False)
    body_text: Mapped[str] = mapped_column(Text, nullable=False)
    delivery_status: Mapped[str] = mapped_column(String(32), nullable=False, default="received")
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    error_detail: Mapped[str | None] = mapped_column(Text, nullable=True)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)

    conversation: Mapped["Conversation"] = relationship(back_populates="messages")


class EvidenceRecord(Base):
    """Immutable original evidence store (separated from derived observations)."""

    __tablename__ = "evidence_records"
    __table_args__ = (UniqueConstraint("case_id", "sha256_digest", name="uq_case_evidence_sha256"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    case_id: Mapped[str] = mapped_column(String(36), ForeignKey("cases.id", ondelete="CASCADE"), nullable=False)
    source_message_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("messages.id", ondelete="SET NULL"), nullable=True)
    evidence_type: Mapped[str] = mapped_column(String(64), nullable=False)  # chat_export | bank_ledger | cdr | esakshya_clip | intake_transcript
    title: Mapped[str] = mapped_column(String(256), nullable=False)
    raw_content: Mapped[str] = mapped_column(Text, nullable=False)
    sha256_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    hash_algorithm: Mapped[str] = mapped_column(String(16), nullable=False, default="sha256")
    device_particulars: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    acquired_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    observed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    acquired_by_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    bsa_63_part_a_ready: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    bsa_63_part_b_signed_by_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)

    case: Mapped["Case"] = relationship(back_populates="evidence_records")
    events: Mapped[list["EvidenceEvent"]] = relationship(back_populates="evidence_record", cascade="all, delete-orphan")
    observations: Mapped[list["Observation"]] = relationship(back_populates="evidence_record", cascade="all, delete-orphan")


class EvidenceEvent(Base):
    """Append-only custody and verification timeline (BNSS Sec 193(3)(i)(i))."""

    __tablename__ = "evidence_events"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    evidence_record_id: Mapped[str] = mapped_column(String(36), ForeignKey("evidence_records.id", ondelete="CASCADE"), nullable=False)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)  # t0_ingested | hash_verified | transferred | part_b_signed
    actor_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    valid_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    system_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)

    evidence_record: Mapped["EvidenceRecord"] = relationship(back_populates="events")


class Observation(Base):
    """Derived analytical observations / investigative leads (never mutates original evidence)."""

    __tablename__ = "observations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    case_id: Mapped[str] = mapped_column(String(36), ForeignKey("cases.id", ondelete="CASCADE"), nullable=False)
    evidence_record_id: Mapped[str] = mapped_column(String(36), ForeignKey("evidence_records.id", ondelete="CASCADE"), nullable=False)
    observation_type: Mapped[str] = mapped_column(String(64), nullable=False)  # indicator_extraction | summary | contradiction | completeness_gap
    tier: Mapped[str] = mapped_column(String(32), nullable=False, default="tier_1_deterministic")
    indicator_type: Mapped[str | None] = mapped_column(String(32), nullable=True)
    indicator_value: Mapped[str | None] = mapped_column(String(256), nullable=True)
    summary_text: Mapped[str] = mapped_column(Text, nullable=False)
    confidence: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    language_code: Mapped[str | None] = mapped_column(String(32), nullable=True)  # ta | tanglish | en | mixed
    observed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    is_derived: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    stable_key: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    extraction_run_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("extraction_runs.id", name="fk_observations_extraction_run_id", ondelete="SET NULL"), nullable=True)
    extraction_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    observation_category: Mapped[str] = mapped_column(String(32), nullable=False, default="OBSERVED_IDENTIFIER")  # OBSERVED_IDENTIFIER | UNVERIFIED_CLAIM | AI_INFERENCE
    normalized_value: Mapped[str | None] = mapped_column(String(256), nullable=True)
    source_span_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    span_start: Mapped[int | None] = mapped_column(Integer, nullable=True)
    span_end: Mapped[int | None] = mapped_column(Integer, nullable=True)
    extraction_method: Mapped[str] = mapped_column(String(64), nullable=False, default="deterministic_parser")
    parser_version: Mapped[str] = mapped_column(String(32), nullable=False, default="1.0.0")
    review_status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending_review")
    ambiguity_flag: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    valid_from: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    valid_to: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)

    evidence_record: Mapped["EvidenceRecord"] = relationship(back_populates="observations")


class Relationship(Base):
    """Bitemporal investigative graph edge between entities/indicators."""

    __tablename__ = "relationships"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    case_id: Mapped[str] = mapped_column(String(36), ForeignKey("cases.id", ondelete="CASCADE"), nullable=False)
    source_observation_id: Mapped[str] = mapped_column(String(36), ForeignKey("observations.id", ondelete="CASCADE"), nullable=False)
    from_entity: Mapped[str] = mapped_column(String(128), nullable=False)
    relation_type: Mapped[str] = mapped_column(String(64), nullable=False)  # transferred_to | impersonated | linked_device
    to_entity: Mapped[str] = mapped_column(String(128), nullable=False)
    tier: Mapped[str] = mapped_column(String(32), nullable=False, default="tier_1_deterministic")
    lifecycle_state: Mapped[str] = mapped_column(String(32), nullable=False, default="New")  # New | Analyzing | Validated | Deprecated
    valid_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    system_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    supporting_evidence_ids: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    source_observation_ids: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    first_observed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_observed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    verification_status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending_review")
    alternative_explanations: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    contradictory_evidence_ids: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    review_decision_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("review_decisions.id", name="fk_relationships_review_decision_id", ondelete="SET NULL"), nullable=True)
    valid_from: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    valid_to: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Hypothesis(Base):
    """Analysis of Competing Hypotheses (ACH) record for transparent attribution."""

    __tablename__ = "hypotheses"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    case_id: Mapped[str] = mapped_column(String(36), ForeignKey("cases.id", ondelete="CASCADE"), nullable=False)
    hypothesis_code: Mapped[str] = mapped_column(String(64), nullable=False)  # H1_WILLFUL_SYNDICATE_MULE | H2_COERCED_CYBER_SLAVERY_VICTIM | H3_COMPROMISED_CREDENTIAL_HOLDER | H4_INNOCENT_DOWNSTREAM_MERCHANT
    subject_identifier: Mapped[str] = mapped_column(String(128), nullable=False)
    supporting_score: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    refuting_score: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    rationale: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending_review")
    title: Mapped[str] = mapped_column(String(256), nullable=False, default="")
    proposed_explanation: Mapped[str] = mapped_column(Text, nullable=False, default="")
    supporting_observation_ids: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    conflicting_observation_ids: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    source_evidence_ids: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    alternative_explanations: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    unresolved_questions: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    analysis_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    review_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="PROPOSED"
    )  # PROPOSED | UNDER_REVIEW | NEEDS_INFORMATION | ACCEPTED | REJECTED | SUPERSEDED
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    review_decision_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("review_decisions.id", name="fk_hypotheses_review_decision_id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)


class ReviewDecision(Base):
    """Mandatory human-in-the-loop review gate for significant findings."""

    __tablename__ = "review_decisions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    case_id: Mapped[str] = mapped_column(String(36), ForeignKey("cases.id", ondelete="CASCADE"), nullable=False)
    target_type: Mapped[str] = mapped_column(String(32), nullable=False)  # observation | relationship | hypothesis | bsa_63_part_b
    target_id: Mapped[str] = mapped_column(String(36), nullable=False)
    decision: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")  # pending | approved | rejected | needs_more_evidence
    reviewer_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    rationale: Mapped[str] = mapped_column(Text, nullable=False, default="")
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    idempotency_key: Mapped[str | None] = mapped_column(String(128), nullable=True)
    correction_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)


class Contradiction(Base):
    """Persisted inconsistency between supplied records with reviewer disposition."""

    __tablename__ = "contradictions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    case_id: Mapped[str] = mapped_column(String(36), ForeignKey("cases.id", ondelete="CASCADE"), nullable=False, index=True)
    earlier_observation_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("observations.id", name="fk_contradictions_earlier_obs", ondelete="SET NULL"), nullable=True
    )
    later_observation_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("observations.id", name="fk_contradictions_later_obs", ondelete="SET NULL"), nullable=True
    )
    source_evidence_ids: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    earlier_timestamp: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    later_timestamp: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    disposition: Mapped[str] = mapped_column(
        String(32), nullable=False, default="PENDING"
    )  # PENDING | CONFIRMED | EXPLAINED | CLARIFICATION_REQUESTED | REJECTED
    disposition_reason: Mapped[str] = mapped_column(Text, nullable=False, default="")
    reviewer_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", name="fk_contradictions_reviewer", ondelete="SET NULL"), nullable=True
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)


class EvidenceGap(Base):
    """Transparent evidence completeness gap with resolution history."""

    __tablename__ = "evidence_gaps"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    case_id: Mapped[str] = mapped_column(String(36), ForeignKey("cases.id", ondelete="CASCADE"), nullable=False, index=True)
    gap_type: Mapped[str] = mapped_column(String(64), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    evidence_ids: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    review_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="OPEN"
    )  # OPEN | IN_REVIEW | RESOLVED | WAIVED
    resolution_history: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AuditEvent(Base):
    """Immutable audit log (DPDP Rule 6 & BNSS accountability)."""

    __tablename__ = "audit_events"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    case_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("cases.id", ondelete="SET NULL"), nullable=True)
    actor_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    action: Mapped[str] = mapped_column(String(64), nullable=False)
    resource_type: Mapped[str] = mapped_column(String(64), nullable=False)
    resource_id: Mapped[str] = mapped_column(String(64), nullable=False)
    details: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)


class ProcessingJob(Base):
    """Durable background processing job persisted in PostgreSQL/SQLite."""

    __tablename__ = "processing_jobs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    idempotency_key: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    job_type: Mapped[str] = mapped_column(String(64), nullable=False, default="evidence_pipeline")
    case_id: Mapped[str] = mapped_column(String(36), ForeignKey("cases.id", ondelete="CASCADE"), nullable=False)
    evidence_record_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("evidence_records.id", ondelete="CASCADE"), nullable=False
    )
    status: Mapped[str] = mapped_column(
        String(24), nullable=False, default="PENDING"
    )  # PENDING | RUNNING | RETRY_WAIT | COMPLETED | FAILED
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    max_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    worker_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    lease_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    next_run_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    payload: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    attempt_history: Mapped[list["JobAttempt"]] = relationship(
        back_populates="job", cascade="all, delete-orphan"
    )


class JobAttempt(Base):
    """Per-attempt execution log for durable processing jobs."""

    __tablename__ = "job_attempts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    job_id: Mapped[str] = mapped_column(String(36), ForeignKey("processing_jobs.id", ondelete="CASCADE"), nullable=False)
    attempt_number: Mapped[int] = mapped_column(Integer, nullable=False)
    worker_id: Mapped[str] = mapped_column(String(128), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False)  # RUNNING | COMPLETED | RETRY_WAIT | FAILED
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    job: Mapped["ProcessingJob"] = relationship(back_populates="attempt_history")


class WorkerHeartbeat(Base):
    """Persisted worker health and backlog telemetry."""

    __tablename__ = "worker_heartbeats"

    worker_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="healthy")
    last_heartbeat_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    processed_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    failed_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    details: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)


class ExtractionRun(Base):
    """Versioned hybrid extraction execution record."""

    __tablename__ = "extraction_runs"
    __table_args__ = (UniqueConstraint("evidence_record_id", "version", name="uq_evidence_extraction_version"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    case_id: Mapped[str] = mapped_column(String(36), ForeignKey("cases.id", ondelete="CASCADE"), nullable=False, index=True)
    evidence_record_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("evidence_records.id", ondelete="CASCADE"), nullable=False, index=True
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    extraction_method: Mapped[str] = mapped_column(String(64), nullable=False, default="hybrid_deterministic_v1")
    parser_version: Mapped[str] = mapped_column(String(32), nullable=False, default="2.0.0")
    model_version: Mapped[str | None] = mapped_column(String(64), nullable=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="COMPLETED")
    language_detected: Mapped[str | None] = mapped_column(String(32), nullable=True)
    error_detail: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)


class ObservationRevision(Base):
    """Immutable revision history for observation edits and re-extractions."""

    __tablename__ = "observation_revisions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    observation_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("observations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    case_id: Mapped[str] = mapped_column(String(36), ForeignKey("cases.id", ondelete="CASCADE"), nullable=False, index=True)
    revision_number: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    extraction_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    previous_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    new_summary: Mapped[str] = mapped_column(Text, nullable=False)
    previous_value: Mapped[str | None] = mapped_column(String(256), nullable=True)
    new_value: Mapped[str | None] = mapped_column(String(256), nullable=True)
    reason: Mapped[str] = mapped_column(Text, nullable=False, default="")
    revised_by_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    observed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    revised_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)


class RelationshipRevision(Base):
    """Immutable revision history for proposed, accepted, rejected, and superseded relationships."""

    __tablename__ = "relationship_revisions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    relationship_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("relationships.id", ondelete="CASCADE"), nullable=False, index=True
    )
    case_id: Mapped[str] = mapped_column(String(36), ForeignKey("cases.id", ondelete="CASCADE"), nullable=False, index=True)
    revision_number: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    previous_state: Mapped[str | None] = mapped_column(String(32), nullable=True)
    new_state: Mapped[str] = mapped_column(String(32), nullable=False)
    previous_verification_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    new_verification_status: Mapped[str] = mapped_column(String(32), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False, default="")
    reviewer_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
