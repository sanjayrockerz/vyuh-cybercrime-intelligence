"""Bounded analysis contracts for summarization, extraction, contradiction review, and evidence completeness."""

from datetime import datetime
from enum import Enum
from typing import Optional
from pydantic import BaseModel, Field


class AnalysisTaskType(str, Enum):
    SUMMARIZATION = "summarization"
    EXTRACTION = "extraction"
    CONTRADICTION_REVIEW = "contradiction_review"
    EVIDENCE_COMPLETENESS = "evidence_completeness"


class HypothesisCode(str, Enum):
    H1_WILLFUL_MULE = "H1_WILLFUL_SYNDICATE_MULE"
    H2_COERCED_VICTIM = "H2_COERCED_CYBER_SLAVERY_VICTIM"
    H3_COMPROMISED_HOLDER = "H3_COMPROMISED_CREDENTIAL_HOLDER"
    H4_INNOCENT_MERCHANT = "H4_INNOCENT_DOWNSTREAM_MERCHANT"


class SourceReference(BaseModel):
    """Explicit provenance pointer to immutable original evidence."""

    evidence_record_id: str
    sha256_digest: str = Field(..., min_length=64, max_length=64)
    message_id: Optional[str] = None
    excerpt: Optional[str] = Field(default=None, max_length=500)


class ExtractedIndicator(BaseModel):
    indicator_type: str  # vpa, ifsc, utr, imei, phone, bank_account, url
    value: str
    tier: str  # tier_1_deterministic | tier_2_probabilistic
    confidence: float = Field(..., ge=0.0, le=1.0)
    validator_passed: bool
    source_refs: list[SourceReference] = Field(..., min_length=1)


class ContradictionFinding(BaseModel):
    claim_a: str
    claim_b: str
    severity: str  # low | medium | high
    explanation: str
    source_refs: list[SourceReference] = Field(..., min_length=1)


class CompletenessCheckItem(BaseModel):
    requirement: str
    satisfied: bool
    statutory_basis: str  # e.g., BSA Sec 63(4), BNSS Sec 193(3)(i)(i)
    notes: str


class BoundedAnalysisResult(BaseModel):
    """Structured output for bounded analysis; human review is mandatory for significant findings."""

    task_type: AnalysisTaskType
    case_id: str
    summary: str
    indicators: list[ExtractedIndicator] = Field(default_factory=list)
    contradictions: list[ContradictionFinding] = Field(default_factory=list)
    completeness_items: list[CompletenessCheckItem] = Field(default_factory=list)
    source_refs: list[SourceReference] = Field(default_factory=list)
    human_review_required: bool = True
    review_reason: str = "Mandatory officer/forensic verification before evidentiary or freeze action."
    generated_at: datetime
    model_or_engine: str = "deterministic_rule_engine_v1"
