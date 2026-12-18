"""Development-only synthetic seed data (consenting test accounts & synthetic cases)."""

from datetime import datetime, timedelta, timezone
import hashlib
from sqlalchemy.orm import Session

from app.models.entities import (
    AuditEvent,
    Case,
    CaseMembership,
    Contradiction,
    Conversation,
    EvidenceEvent,
    EvidenceGap,
    EvidenceRecord,
    Hypothesis,
    Message,
    Observation,
    Relationship,
    ReviewDecision,
    User,
)

DEV_INVESTIGATOR_ID = "00000000-0000-4000-8000-000000000101"
DEV_FORENSIC_ID = "00000000-0000-4000-8000-000000000102"
DEV_VIEWER_ID = "00000000-0000-4000-8000-000000000103"
DEV_OUTSIDER_ID = "00000000-0000-4000-8000-000000000104"


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def ensure_dev_seed_data(db: Session) -> None:
    """Idempotently seed synthetic Phase 1 test users and cases in development."""
    existing = db.get(User, DEV_INVESTIGATOR_ID)
    if existing is not None:
        return

    now = datetime.now(timezone.utc)

    users = [
        User(
            id=DEV_INVESTIGATOR_ID,
            username="dev_investigator",
            full_name="Inspector K. Aravind (Investigator)",
            role="investigator",
            unit="Chennai Cyber Crime Wing",
            is_dev_identity=True,
        ),
        User(
            id=DEV_FORENSIC_ID,
            username="dev_forensic",
            full_name="Dr. S. Meenakshi (Forensic Expert)",
            role="forensic_expert",
            unit="TN Cyber Forensic Lab",
            is_dev_identity=True,
        ),
        User(
            id=DEV_VIEWER_ID,
            username="dev_viewer",
            full_name="Audit Observer (Viewer)",
            role="viewer",
            unit="TN CCW Oversight",
            is_dev_identity=True,
        ),
        User(
            id=DEV_OUTSIDER_ID,
            username="dev_outsider",
            full_name="Unassigned Officer (Outsider)",
            role="investigator",
            unit="Madurai Cyber Cell",
            is_dev_identity=True,
        ),
    ]
    db.add_all(users)
    db.flush()

    case1 = Case(
        case_number="VY-1042",
        title="Online financial fraud",
        scam_category="financial_fraud",
        status="triage",
        jurisdiction_unit="Chennai Cyber Crime Wing",
        reported_loss_inr=485000.0,
        summary="Synthetic complainant report of WhatsApp/Telegram investment group leading to Layer-1 UPI transfers and shared identifier REF-0081.",
        created_by_id=DEV_INVESTIGATOR_ID,
    )
    case2 = Case(
        case_number="VY-1043",
        title="Impersonation scam",
        scam_category="digital_arrest",
        status="open",
        jurisdiction_unit="Avadi Cyber Crime Wing",
        reported_loss_inr=210000.0,
        summary="Synthetic 1930 helpline intake involving impersonation of enforcement officers over video call.",
        created_by_id=DEV_INVESTIGATOR_ID,
    )
    case3 = Case(
        case_number="VY-1044",
        title="UPI fraud and related activity",
        scam_category="financial_fraud",
        status="open",
        jurisdiction_unit="Coimbatore Cyber Cell",
        reported_loss_inr=128500.0,
        summary="Synthetic UPI mule account cascade sharing downstream account metadata E-109.",
        created_by_id=DEV_INVESTIGATOR_ID,
    )
    db.add_all([case1, case2, case3])
    db.flush()

    memberships = [
        CaseMembership(case_id=case1.id, user_id=DEV_INVESTIGATOR_ID, case_role="lead_io"),
        CaseMembership(case_id=case1.id, user_id=DEV_FORENSIC_ID, case_role="forensic_expert"),
        CaseMembership(case_id=case1.id, user_id=DEV_VIEWER_ID, case_role="viewer"),
        CaseMembership(case_id=case2.id, user_id=DEV_INVESTIGATOR_ID, case_role="lead_io"),
        CaseMembership(case_id=case2.id, user_id=DEV_FORENSIC_ID, case_role="forensic_expert"),
        CaseMembership(case_id=case3.id, user_id=DEV_INVESTIGATOR_ID, case_role="lead_io"),
        CaseMembership(case_id=case3.id, user_id=DEV_FORENSIC_ID, case_role="forensic_expert"),
    ]
    db.add_all(memberships)

    conv1 = Conversation(
        case_id=case1.id,
        provider="whatsapp_cloud",
        external_thread_id="wa-syn-thread-9001",
        participant_label="Consenting Test Complainant (+91-90000-00001)",
        consent_opt_in=True,
        csw_expires_at=now + timedelta(hours=18),
        status="active",
    )
    conv2 = Conversation(
        case_id=case2.id,
        provider="telegram_bot",
        external_thread_id="tg-syn-thread-9002",
        participant_label="Consenting Test Victim (@syn_victim_02)",
        consent_opt_in=True,
        csw_expires_at=now + timedelta(hours=12),
        status="active",
    )
    db.add_all([conv1, conv2])
    db.flush()

    msg1_text = (
        "Sir, they asked me to transfer INR 485000 via UPI to mule.test@okaxis "
        "IFSC HDFC0001234 ref UTR20261218000123 from phone +91 9876543210. "
        "Shared reference REF-0081 and IMEI 490154203237518."
    )
    msg1 = Message(
        conversation_id=conv1.id,
        provider="whatsapp_cloud",
        provider_message_id="wamid.syn.0001",
        direction="inbound",
        sender_external_id="919000000001",
        body_text=msg1_text,
        delivery_status="received",
        occurred_at=now - timedelta(hours=2),
    )
    msg2 = Message(
        conversation_id=conv2.id,
        provider="telegram_bot",
        provider_message_id="tgmsg.syn.0002",
        direction="inbound",
        sender_external_id="tg_9000002",
        body_text="Caller claimed CBI digital arrest warrant; asked transfer to escrow.syn@icici IFSC ICIC0000456 UTR998877665544.",
        delivery_status="received",
        occurred_at=now - timedelta(hours=1),
    )
    db.add_all([msg1, msg2])
    db.flush()

    ev1 = EvidenceRecord(
        case_id=case1.id,
        source_message_id=msg1.id,
        evidence_type="bank_ledger",
        title="E-104: Transaction log (UPI)",
        raw_content=msg1_text,
        sha256_digest=_sha256(msg1_text),
        hash_algorithm="sha256",
        device_particulars={"record_code": "E-104", "make": "NPCI/UPI Sandbox", "imei": "490154203237518"},
        acquired_by_id=DEV_INVESTIGATOR_ID,
        bsa_63_part_a_ready=True,
    )
    ev2_raw = "Account metadata for mule.test@okaxis (IFSC HDFC0001234): shared device/payment handle REF-0081 observed across VY-1043 and VY-1044."
    ev2 = EvidenceRecord(
        case_id=case2.id,
        evidence_type="cdr",
        title="E-109: Account metadata",
        raw_content=ev2_raw,
        sha256_digest=_sha256(ev2_raw),
        hash_algorithm="sha256",
        device_particulars={"record_code": "E-109", "source_system": "Test Bank API Sandbox", "format": "JSON"},
        acquired_by_id=DEV_INVESTIGATOR_ID,
        bsa_63_part_a_ready=True,
    )
    db.add_all([ev1, ev2])
    db.flush()

    db.add_all([
        EvidenceEvent(
            evidence_record_id=ev1.id,
            event_type="t0_ingested",
            actor_id=DEV_INVESTIGATOR_ID,
            notes="Evidence record E-104 added (Transaction log)",
        ),
        EvidenceEvent(
            evidence_record_id=ev2.id,
            event_type="t0_ingested",
            actor_id=DEV_INVESTIGATOR_ID,
            notes="Evidence record E-109 ingested (Account metadata)",
        ),
    ])

    obs1 = Observation(
        case_id=case1.id,
        evidence_record_id=ev1.id,
        observation_type="indicator_extraction",
        tier="tier_1_deterministic",
        indicator_type="shared_ref",
        indicator_value="REF-0081",
        summary_text="Shared reference in two records: E-104 (Transaction log) and E-109 (Account metadata).",
        confidence=0.88,
        is_derived=True,
    )
    obs2 = Observation(
        case_id=case2.id,
        evidence_record_id=ev2.id,
        observation_type="indicator_extraction",
        tier="tier_1_deterministic",
        indicator_type="vpa",
        indicator_value="mule.test@okaxis",
        summary_text="UPI handle linked to account metadata E-109.",
        confidence=0.95,
        is_derived=True,
    )
    db.add_all([obs1, obs2])
    db.flush()

    rel1 = Relationship(
        case_id=case1.id,
        source_observation_id=obs1.id,
        from_entity="E-104",
        relation_type="shared_reference",
        to_entity="REF-0081",
        tier="tier_1_deterministic",
        lifecycle_state="Analyzing",
    )
    rel2 = Relationship(
        case_id=case2.id,
        source_observation_id=obs2.id,
        from_entity="E-109",
        relation_type="shared_reference",
        to_entity="REF-0081",
        tier="tier_2_probabilistic",
        lifecycle_state="New",
    )
    rel3 = Relationship(
        case_id=case3.id,
        source_observation_id=obs2.id,
        from_entity="VY-1044",
        relation_type="references",
        to_entity="E-109",
        tier="tier_2_probabilistic",
        lifecycle_state="New",
    )
    db.add_all([rel1, rel2, rel3])

    hyp1 = Hypothesis(
        case_id=case1.id,
        hypothesis_code="H4_INNOCENT_DOWNSTREAM_MERCHANT",
        subject_identifier="REF-0081",
        title="Shared reference in two records",
        proposed_explanation="A matching reference (REF-0081) appears in E-104 (Transaction log) and E-109 (Account metadata) and requires independent verification.",
        supporting_observation_ids=[obs1.id, obs2.id],
        conflicting_observation_ids=[],
        source_evidence_ids=[ev1.id, ev2.id],
        alternative_explanations=[
            "The reference could be a reused identifier (e.g., common device or payment handle) not necessarily linked to the same actor.",
            "Downstream merchant POS terminal receiving both legitimate and disputed UPI transfers.",
        ],
        unresolved_questions=[
            "Confirm whether E-104 and E-109 share a physical device IMEI or only a merchant payment handle.",
        ],
        analysis_version=1,
        review_status="PROPOSED",
        supporting_score=2,
        refuting_score=1,
        rationale="The reference could be a reused identifier (e.g., common device or payment handle) not necessarily linked to the same actor.",
        status="pending_review",
    )
    db.add(hyp1)
    db.flush()

    db.add(
        Contradiction(
            case_id=case1.id,
            earlier_observation_id=obs1.id,
            later_observation_id=obs2.id,
            source_evidence_ids=[ev1.id, ev2.id],
            earlier_timestamp=now - timedelta(hours=2),
            later_timestamp=now - timedelta(hours=1),
            explanation="E-104 alleges fraudulent UPI transfer while E-109 shows regular retail POS settlement baseline on the same handle.",
            disposition="PENDING",
        )
    )
    db.add(
        EvidenceGap(
            case_id=case1.id,
            gap_type="missing_corroboration",
            reason="BSA Section 63 Part B human forensic expert signature is pending for E-104.",
            evidence_ids=[ev1.id],
            review_status="OPEN",
        )
    )

    rev1 = ReviewDecision(
        case_id=case1.id,
        target_type="hypothesis",
        target_id=hyp1.id,
        decision="pending",
        rationale="Shared reference in two records — A matching reference requires independent verification.",
    )
    rev2 = ReviewDecision(
        case_id=case1.id,
        target_type="bsa_63_part_b",
        target_id=ev1.id,
        decision="pending",
        rationale="BSA Sec 63 Part B forensic verification for E-104.",
    )
    db.add_all([rev1, rev2])

    db.add_all([
        AuditEvent(
            case_id=case1.id,
            actor_id=DEV_INVESTIGATOR_ID,
            action="evidence_ingested",
            resource_type="evidence_record",
            resource_id=ev1.id,
            details={"event_text": "Evidence record E-104 added (Transaction log)", "status": "completed"},
            created_at=now - timedelta(minutes=15),
        ),
        AuditEvent(
            case_id=case2.id,
            actor_id=DEV_INVESTIGATOR_ID,
            action="shared_reference_detected",
            resource_type="observation",
            resource_id=obs1.id,
            details={"event_text": "Shared reference REF-0081 detected across E-104 and E-109", "status": "pending_review"},
            created_at=now - timedelta(minutes=45),
        ),
        AuditEvent(
            case_id=case2.id,
            actor_id=DEV_INVESTIGATOR_ID,
            action="evidence_ingested",
            resource_type="evidence_record",
            resource_id=ev2.id,
            details={"event_text": "Evidence record E-109 ingested (Account metadata)", "status": "completed"},
            created_at=now - timedelta(hours=2),
        ),
    ])
    db.commit()
