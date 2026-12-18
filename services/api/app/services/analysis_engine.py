"""Bounded deterministic analysis engine for Phase 1.

Produces structured outputs with explicit source references and mandatory human review.
Never mutates original EvidenceRecord rows.
"""

from datetime import datetime, timezone
import re
import sys
from pathlib import Path

# Ensure packages/contracts is importable
CONTRACTS_PARENT = str(Path(__file__).resolve().parents[4])
if CONTRACTS_PARENT not in sys.path:
    sys.path.insert(0, CONTRACTS_PARENT)

from packages.contracts.analysis import (
    AnalysisTaskType,
    BoundedAnalysisResult,
    CompletenessCheckItem,
    ContradictionFinding,
    ExtractedIndicator,
    SourceReference,
)
from app.models.entities import EvidenceEvent, EvidenceRecord

VPA_RE = re.compile(r"\b[a-zA-Z0-9._-]{2,64}@[a-zA-Z]{2,32}\b")
IFSC_RE = re.compile(r"\b[A-Z]{4}0[A-Z0-9]{6}\b")
UTR_RE = re.compile(r"\b(?:UTR[A-Z0-9]{6,20}|[0-9]{12,22})\b")
IMEI_RE = re.compile(r"\b[0-9]{15}\b")
PHONE_RE = re.compile(r"(?:\+91[-\s]?)?[6-9][0-9]{9}\b")
URL_RE = re.compile(r"https?://[^\s<>\"']+")


def luhn_valid(number_str: str) -> bool:
    """Validate 15-digit IMEI using the Luhn checksum."""
    digits = [int(d) for d in number_str]
    checksum = 0
    for idx, digit in enumerate(reversed(digits)):
        if idx % 2 == 1:
            doubled = digit * 2
            checksum += doubled - 9 if doubled > 9 else doubled
        else:
            checksum += digit
    return checksum % 10 == 0


def run_bounded_analysis(
    task_type: AnalysisTaskType,
    case_id: str,
    evidence_records: list[EvidenceRecord],
    evidence_events: list[EvidenceEvent],
    reported_loss_inr: float,
) -> BoundedAnalysisResult:
    now = datetime.now(timezone.utc)
    source_refs = [
        SourceReference(
            evidence_record_id=rec.id,
            sha256_digest=rec.sha256_digest,
            message_id=rec.source_message_id,
            excerpt=rec.raw_content[:180],
        )
        for rec in evidence_records
    ]

    indicators: list[ExtractedIndicator] = []
    contradictions: list[ContradictionFinding] = []
    completeness_items: list[CompletenessCheckItem] = []

    if task_type in (AnalysisTaskType.EXTRACTION, AnalysisTaskType.SUMMARIZATION):
        seen: set[tuple[str, str]] = set()
        for rec in evidence_records:
            ref = SourceReference(
                evidence_record_id=rec.id,
                sha256_digest=rec.sha256_digest,
                message_id=rec.source_message_id,
                excerpt=rec.raw_content[:180],
            )
            patterns = [
                ("vpa", VPA_RE, lambda _v: True),
                ("ifsc", IFSC_RE, lambda _v: True),
                ("utr", UTR_RE, lambda _v: True),
                ("imei", IMEI_RE, luhn_valid),
                ("phone", PHONE_RE, lambda _v: True),
                ("url", URL_RE, lambda _v: True),
            ]
            for ind_type, regex, validator in patterns:
                for match in regex.findall(rec.raw_content):
                    key = (ind_type, match)
                    if key in seen:
                        continue
                    seen.add(key)
                    passed = validator(match)
                    indicators.append(
                        ExtractedIndicator(
                            indicator_type=ind_type,
                            value=match,
                            tier="tier_1_deterministic",
                            confidence=1.0 if passed else 0.5,
                            validator_passed=passed,
                            source_refs=[ref],
                        )
                    )

    if task_type == AnalysisTaskType.CONTRADICTION_REVIEW:
        has_merchant_baseline = any("POS" in r.raw_content or "merchant" in r.raw_content.lower() for r in evidence_records)
        has_fraud_claim = any("fraud" in r.raw_content.lower() or "scam" in r.raw_content.lower() for r in evidence_records)
        if has_merchant_baseline and has_fraud_claim and source_refs:
            contradictions.append(
                ContradictionFinding(
                    claim_a="Evidence references legitimate retail POS/merchant activity.",
                    claim_b="Intake record alleges fraudulent/scam transfer.",
                    severity="high",
                    explanation="Possible downstream innocent merchant (H4); requires bitemporal slice review before full-account lien.",
                    source_refs=source_refs[:2],
                )
            )

    if task_type == AnalysisTaskType.EVIDENCE_COMPLETENESS:
        has_evidence = len(evidence_records) > 0
        all_hashed = all(len(r.sha256_digest) == 64 for r in evidence_records)
        part_a_ready = all(r.bsa_63_part_a_ready for r in evidence_records) if has_evidence else False
        part_b_signed = any(r.bsa_63_part_b_signed_by_id is not None for r in evidence_records)
        has_custody_log = len(evidence_events) > 0

        completeness_items = [
            CompletenessCheckItem(
                requirement="T0 SHA-256 integrity hash at acquisition",
                satisfied=has_evidence and all_hashed,
                statutory_basis="BSA 2023 Sec 63(4) Part A",
                notes=f"{len(evidence_records)} evidence record(s) hashed." if has_evidence else "No evidence records ingested yet.",
            ),
            CompletenessCheckItem(
                requirement="BSA Section 63 Part A device particulars & metadata",
                satisfied=part_a_ready,
                statutory_basis="BSA 2023 Sec 63(4) Schedule Part A",
                notes="Part A metadata populated." if part_a_ready else "Missing Part A metadata.",
            ),
            CompletenessCheckItem(
                requirement="BSA Section 63 Part B human forensic expert signature",
                satisfied=part_b_signed,
                statutory_basis="BSA 2023 Sec 63(4) Schedule Part B",
                notes="Signed by forensic expert." if part_b_signed else "Pending human forensic expert sign-off (never automated).",
            ),
            CompletenessCheckItem(
                requirement="Electronic device sequence of custody log",
                satisfied=has_custody_log,
                statutory_basis="BNSS 2023 Sec 193(3)(i)(i)",
                notes=f"{len(evidence_events)} custody event(s) recorded." if has_custody_log else "No custody events recorded.",
            ),
            CompletenessCheckItem(
                requirement="e-Zero FIR eligibility check (> INR 1,00,000)",
                satisfied=reported_loss_inr > 100000,
                statutory_basis="BNSS 2023 Sec 173(1) / TN e-Zero FIR",
                notes=f"Reported loss: INR {reported_loss_inr:,.2f}.",
            ),
        ]

    if task_type == AnalysisTaskType.SUMMARIZATION:
        summary = (
            f"Bounded summary across {len(evidence_records)} immutable evidence record(s): "
            f"extracted {len(indicators)} deterministic indicator(s). "
            "All derived leads require officer review before action."
        )
    elif task_type == AnalysisTaskType.EXTRACTION:
        summary = f"Deterministic extraction yielded {len(indicators)} indicator(s) from {len(evidence_records)} record(s)."
    elif task_type == AnalysisTaskType.CONTRADICTION_REVIEW:
        summary = f"Contradiction review identified {len(contradictions)} potential conflict(s) requiring human adjudication."
    else:
        satisfied_count = sum(1 for item in completeness_items if item.satisfied)
        summary = f"Evidence completeness check: {satisfied_count}/{len(completeness_items)} statutory checks satisfied."

    return BoundedAnalysisResult(
        task_type=task_type,
        case_id=case_id,
        summary=summary,
        indicators=indicators,
        contradictions=contradictions,
        completeness_items=completeness_items,
        source_refs=source_refs,
        human_review_required=True,
        review_reason="Mandatory officer/forensic verification before evidentiary or freeze action.",
        generated_at=now,
    )
