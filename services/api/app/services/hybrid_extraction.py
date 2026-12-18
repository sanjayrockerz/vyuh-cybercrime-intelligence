"""Hybrid Evidence Extraction Engine (Phase 3).

Combines:
A. Deterministic Parser (exact 0-based [start, end) Unicode code-point spans + separate normalization)
B. Language Analysis (English, Tamil Unicode, Tanglish, Mixed)
C. Validated Structured Contextual Extraction interface (rejecting unsupported spans/hallucinations)
D. Stable deduplication & versioned ExtractionRun tracking
"""

from datetime import datetime, timezone
import hashlib
import re
from typing import Optional
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.entities import (
    EvidenceRecord,
    ExtractionRun,
    Observation,
    ObservationRevision,
    ReviewDecision,
)
from app.services.analysis_engine import luhn_valid

PARSER_VERSION = "3.0.0"

TAMIL_UNICODE_RE = re.compile(r"[\u0B80-\u0BFF]")
TANGLISH_MARKERS = {
    "panam",
    "anuppu",
    "anuppunga",
    "anna",
    "bro",
    "kudukka",
    "poda",
    "varum",
    "unga",
    "ennoda",
    "kaasu",
    "panrathu",
}

EMAIL_RE = re.compile(r"\b[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}\b")
VPA_RE = re.compile(r"\b[a-zA-Z0-9._-]{2,64}@[a-zA-Z]{2,32}\b")
URL_RE = re.compile(r"https?://[^\s<>\"']+")
IFSC_RE = re.compile(r"\b[A-Z]{4}0[A-Z0-9]{6}\b")
UTR_RE = re.compile(r"\b(?:UTR[A-Z0-9]{6,20}|[0-9]{12,22})\b")
REF_RE = re.compile(r"\bREF-[0-9A-Za-z_-]{2,32}\b")
IMEI_RE = re.compile(r"\b[0-9]{15}\b")
PHONE_RE = re.compile(r"(?:\+91[-\s]?)?[6-9][0-9]{9}\b")


class ContextualProposal(BaseModel):
    """Validated schema for optional model/contextual extraction output."""

    category: str = Field(..., pattern="^(OBSERVED_IDENTIFIER|UNVERIFIED_CLAIM|AI_INFERENCE)$")
    indicator_type: str = Field(..., min_length=1, max_length=32)
    summary_text: str = Field(..., min_length=3, max_length=1000)
    span_start: int = Field(..., ge=0)
    span_end: int = Field(..., gt=0)
    source_span_text: str = Field(..., min_length=1)
    confidence: float = Field(default=0.7, ge=0.0, le=1.0)
    model_version: str = Field(default="bounded_contextual_v1", max_length=64)


def detect_language(raw_text: str) -> tuple[str, str, bool]:
    """Return (language_code, summary_note, uncertain_flag)."""
    has_tamil = bool(TAMIL_UNICODE_RE.search(raw_text))
    tokens = set(re.findall(r"[a-zA-Z]+", raw_text.lower()))
    tanglish_hits = sorted(tokens & TANGLISH_MARKERS)

    if has_tamil and (tanglish_hits or len(tokens) > 3):
        return (
            "mixed",
            f"Mixed Tamil/Romanized text ({len(tanglish_hits)} Tanglish markers). Original Unicode preserved; human review flagged.",
            True,
        )
    if has_tamil:
        return (
            "ta",
            "Tamil Unicode text detected. Original preserved untouched.",
            False,
        )
    if tanglish_hits:
        return (
            "tanglish",
            f"Tanglish markers detected ({', '.join(tanglish_hits[:5])}). Translation/interpretation requires human review.",
            True,
        )
    return ("en", "English / structured financial text.", False)


def _normalize_identifier(ind_type: str, raw: str) -> str:
    if ind_type == "phone":
        digits = re.sub(r"\D", "", raw)
        if len(digits) == 10:
            return f"+91{digits}"
        if len(digits) == 12 and digits.startswith("91"):
            return f"+{digits}"
        return digits
    if ind_type in {"email", "vpa"}:
        return raw.strip().lower()
    if ind_type in {"ifsc", "utr", "shared_ref"}:
        return raw.strip().upper()
    return raw.strip()


def _stable_key(
    evidence_id: str,
    category: str,
    ind_type: str,
    norm_val: str,
    start: int,
    end: int,
) -> str:
    payload = f"{evidence_id}:{category}:{ind_type}:{norm_val}:{start}:{end}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:40]


def validate_contextual_proposal(
    raw_content: str, proposal: dict
) -> tuple[Optional[ContextualProposal], Optional[str]]:
    """Validate model output and verify exact source span exists in raw_content."""
    try:
        parsed = ContextualProposal.model_validate(proposal)
    except Exception as exc:
        return None, f"Malformed contextual proposal: {exc}"

    if parsed.span_end > len(raw_content) or parsed.span_start >= parsed.span_end:
        return None, "Unsupported source reference: span offsets out of bounds."

    actual_slice = raw_content[parsed.span_start : parsed.span_end]
    if actual_slice != parsed.source_span_text:
        return None, "Unsupported source reference: source_span_text does not match evidence slice."

    return parsed, None


def run_hybrid_extraction(
    db: Session,
    evidence: EvidenceRecord,
    contextual_proposals: list[dict] | None = None,
    force_new_version: bool = False,
) -> tuple[ExtractionRun, list[Observation], list[str]]:
    """Execute deterministic + language + validated contextual extraction with versioning."""
    now = datetime.now(timezone.utc)
    raw = evidence.raw_content

    max_ver = db.scalar(
        select(func.max(ExtractionRun.version)).where(
            ExtractionRun.evidence_record_id == evidence.id
        )
    )
    next_version = (max_ver or 0) + 1 if (force_new_version or not max_ver) else max_ver

    # If not forcing a new version and latest run already completed, return idempotently
    if not force_new_version and max_ver:
        existing_run = db.scalar(
            select(ExtractionRun).where(
                ExtractionRun.evidence_record_id == evidence.id,
                ExtractionRun.version == max_ver,
            )
        )
        if existing_run and existing_run.status == "COMPLETED":
            existing_obs = list(
                db.scalars(
                    select(Observation).where(
                        Observation.evidence_record_id == evidence.id,
                        Observation.extraction_version == max_ver,
                    )
                ).all()
            )
            return existing_run, existing_obs, []

    lang_code, lang_note, lang_uncertain = detect_language(raw)
    run = ExtractionRun(
        case_id=evidence.case_id,
        evidence_record_id=evidence.id,
        version=next_version,
        extraction_method="hybrid_deterministic_v1",
        parser_version=PARSER_VERSION,
        model_version="contextual_validator_v1" if contextual_proposals else None,
        status="COMPLETED",
        language_detected=lang_code,
        created_at=now,
    )
    db.add(run)
    db.flush()

    created_obs: list[Observation] = []
    errors: list[str] = []

    def _persist_observation(
        *,
        obs_type: str,
        category: str,
        ind_type: str,
        raw_val: str,
        norm_val: str,
        start: int,
        end: int,
        summary: str,
        confidence: float,
        method: str,
        ambiguous: bool,
        needs_review: bool,
        tier: str = "tier_1_deterministic",
    ) -> Observation | None:
        s_key = _stable_key(evidence.id, category, ind_type, norm_val, start, end)

        # Deduplicate against already-accepted observations on the same evidence
        accepted_dup = db.scalar(
            select(Observation).where(
                Observation.evidence_record_id == evidence.id,
                Observation.stable_key == s_key,
                Observation.review_status == "approved",
            )
        )
        if accepted_dup:
            return None

        # Also deduplicate within the same extraction version
        same_ver_dup = db.scalar(
            select(Observation).where(
                Observation.evidence_record_id == evidence.id,
                Observation.stable_key == s_key,
                Observation.extraction_version == next_version,
            )
        )
        if same_ver_dup:
            return None

        obs = Observation(
            case_id=evidence.case_id,
            evidence_record_id=evidence.id,
            observation_type=obs_type,
            tier=tier,
            indicator_type=ind_type,
            indicator_value=norm_val,
            normalized_value=norm_val,
            summary_text=summary,
            confidence=confidence,
            language_code=lang_code,
            observed_at=evidence.observed_at,
            valid_from=evidence.observed_at,
            is_derived=True,
            stable_key=s_key,
            extraction_run_id=run.id,
            extraction_version=next_version,
            observation_category=category,
            source_span_text=raw_val,
            span_start=start,
            span_end=end,
            extraction_method=method,
            parser_version=PARSER_VERSION,
            review_status="pending_review" if needs_review else "auto_logged",
            ambiguity_flag=ambiguous,
            created_at=now,
        )
        db.add(obs)
        db.flush()

        db.add(
            ObservationRevision(
                observation_id=obs.id,
                case_id=evidence.case_id,
                revision_number=1,
                extraction_version=next_version,
                previous_summary=None,
                new_summary=summary,
                previous_value=None,
                new_value=norm_val,
                reason=f"Extraction v{next_version} ({method})",
                observed_at=evidence.observed_at,
                recorded_at=now,
                revised_at=now,
            )
        )
        if needs_review:
            db.add(
                ReviewDecision(
                    case_id=evidence.case_id,
                    target_type="observation",
                    target_id=obs.id,
                    decision="pending",
                    rationale=summary,
                )
            )
        created_obs.append(obs)
        return obs

    # 1. Language annotation (always spans full text [0, len(raw)))
    _persist_observation(
        obs_type="language_annotation",
        category="AI_INFERENCE" if lang_uncertain else "OBSERVED_IDENTIFIER",
        ind_type="language",
        raw_val=raw[:120],
        norm_val=lang_code,
        start=0,
        end=min(len(raw), 120),
        summary=lang_note,
        confidence=0.7 if lang_uncertain else 0.95,
        method="language_detector",
        ambiguous=lang_uncertain,
        needs_review=lang_uncertain,
    )

    # 2. Deterministic regex extraction with exact [start, end) spans
    email_spans: set[tuple[int, int]] = set()
    for m in EMAIL_RE.finditer(raw):
        email_spans.add((m.start(), m.end()))
        val = m.group(0)
        norm = _normalize_identifier("email", val)
        _persist_observation(
            obs_type="indicator_extraction",
            category="OBSERVED_IDENTIFIER",
            ind_type="email",
            raw_val=val,
            norm_val=norm,
            start=m.start(),
            end=m.end(),
            summary=f"Observed email format '{val}' (format validated; ownership unverified).",
            confidence=1.0,
            method="deterministic_parser",
            ambiguous=False,
            needs_review=False,
        )

    for m in VPA_RE.finditer(raw):
        if any(m.start() >= es and m.end() <= ee for es, ee in email_spans):
            continue
        val = m.group(0)
        norm = _normalize_identifier("vpa", val)
        _persist_observation(
            obs_type="indicator_extraction",
            category="OBSERVED_IDENTIFIER",
            ind_type="vpa",
            raw_val=val,
            norm_val=norm,
            start=m.start(),
            end=m.end(),
            summary=f"Observed UPI VPA '{val}' (format validated; ownership unverified).",
            confidence=1.0,
            method="deterministic_parser",
            ambiguous=False,
            needs_review=False,
        )

    for ind_type, regex, validator in [
        ("url", URL_RE, lambda _v: True),
        ("ifsc", IFSC_RE, lambda _v: True),
        ("utr", UTR_RE, lambda _v: True),
        ("shared_ref", REF_RE, lambda _v: True),
        ("imei", IMEI_RE, luhn_valid),
        ("phone", PHONE_RE, lambda _v: True),
    ]:
        for m in regex.finditer(raw):
            val = m.group(0)
            norm = _normalize_identifier(ind_type, val)
            valid_fmt = validator(val)
            _persist_observation(
                obs_type="indicator_extraction",
                category="OBSERVED_IDENTIFIER" if valid_fmt else "UNVERIFIED_CLAIM",
                ind_type=ind_type,
                raw_val=val,
                norm_val=norm,
                start=m.start(),
                end=m.end(),
                summary=(
                    f"Observed {ind_type} '{val}' (normalized: {norm}; format valid={valid_fmt})."
                ),
                confidence=1.0 if valid_fmt else 0.45,
                method="deterministic_parser",
                ambiguous=not valid_fmt,
                needs_review=not valid_fmt,
            )

    # 3. Optional Structured Contextual Proposals (strictly validated against source spans)
    for prop in contextual_proposals or []:
        parsed, err = validate_contextual_proposal(raw, prop)
        if err or not parsed:
            errors.append(err or "Invalid proposal")
            continue
        _persist_observation(
            obs_type="contextual_claim",
            category=parsed.category,
            ind_type=parsed.indicator_type,
            raw_val=parsed.source_span_text,
            norm_val=parsed.source_span_text.strip(),
            start=parsed.span_start,
            end=parsed.span_end,
            summary=parsed.summary_text,
            confidence=parsed.confidence,
            method=f"contextual:{parsed.model_version}",
            ambiguous=parsed.category != "OBSERVED_IDENTIFIER",
            needs_review=True,
            tier="tier_2_probabilistic",
        )

    if errors:
        run.error_detail = "; ".join(errors)

    db.flush()
    return run, created_obs, errors
