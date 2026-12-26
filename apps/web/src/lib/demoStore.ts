/**
 * Synthetic Demonstration Store for Vercel deployments where NEXT_PUBLIC_API_URL
 * is not configured. Never used when NEXT_PUBLIC_API_URL is set or on localhost.
 */

import {
  ActivityLogItem,
  CaseItem,
  ConversationItem,
  EvidenceRecordItem,
  GraphResponse,
  MessageItem,
  ObservationItem,
  OperationsStatus,
  OverviewMetrics,
  ReviewDecisionItem,
} from "./api";

interface DemoEngagement {
  id: string;
  case_id: string;
  conversation_id: string;
  status: string;
  status_reason?: string;
  replies_sent: number;
  max_autonomous_replies: number;
  objective: string;
}

interface DemoState {
  cases: CaseItem[];
  evidence: EvidenceRecordItem[];
  observations: ObservationItem[];
  conversations: ConversationItem[];
  messages: MessageItem[];
  reviews: ReviewDecisionItem[];
  activity: ActivityLogItem[];
  engagements: DemoEngagement[];
}

function createInitialState(): DemoState {
  const now = new Date();
  const iso = (minsAgo: number) =>
    new Date(now.getTime() - minsAgo * 60_000).toISOString();

  const cases: CaseItem[] = [
    {
      id: "case-vy-1042",
      case_number: "VY-1042",
      title: "Online financial fraud",
      scam_category: "financial_fraud",
      status: "triage",
      jurisdiction_unit: "Chennai Cyber Crime Wing",
      reported_loss_inr: 485000,
      summary:
        "Synthetic complainant report of WhatsApp/Telegram investment group leading to Layer-1 UPI transfers and shared identifier REF-0081.",
      created_by_id: "00000000-0000-4000-8000-000000000101",
      created_at: iso(180),
      updated_at: iso(15),
    },
    {
      id: "case-vy-1043",
      case_number: "VY-1043",
      title: "Impersonation scam",
      scam_category: "digital_arrest",
      status: "open",
      jurisdiction_unit: "Avadi Cyber Crime Wing",
      reported_loss_inr: 210000,
      summary:
        "Synthetic 1930 helpline intake involving impersonation of enforcement officers over video call.",
      created_by_id: "00000000-0000-4000-8000-000000000101",
      created_at: iso(240),
      updated_at: iso(45),
    },
    {
      id: "case-vy-1044",
      case_number: "VY-1044",
      title: "UPI fraud and related activity",
      scam_category: "financial_fraud",
      status: "open",
      jurisdiction_unit: "Coimbatore Cyber Cell",
      reported_loss_inr: 128500,
      summary:
        "Synthetic UPI mule account cascade sharing downstream account metadata E-109.",
      created_by_id: "00000000-0000-4000-8000-000000000101",
      created_at: iso(300),
      updated_at: iso(120),
    },
  ];

  const evidence: EvidenceRecordItem[] = [
    {
      id: "ev-104",
      case_id: "case-vy-1042",
      source_message_id: "msg-1",
      evidence_type: "bank_ledger",
      title: "E-104: Transaction log (UPI)",
      raw_content:
        "Sir, they asked me to transfer INR 485000 via UPI to mule.test@okaxis IFSC HDFC0001234 ref UTR20261218000123 from phone +91 9876543210. Shared reference REF-0081 and IMEI 490154203237518.",
      sha256_digest:
        "7f4e9b2a1c8d5e3f604b9a8c1d2e3f4a5b6c7d8e9f0a1b2c3d4e5f60718293a4",
      hash_algorithm: "sha256",
      device_particulars: { record_code: "E-104", make: "NPCI/UPI Sandbox" },
      acquired_at: iso(120),
      acquired_by_id: "00000000-0000-4000-8000-000000000101",
      bsa_63_part_a_ready: true,
      bsa_63_part_b_signed_by_id: null,
    },
    {
      id: "ev-109",
      case_id: "case-vy-1043",
      source_message_id: null,
      evidence_type: "cdr",
      title: "E-109: Account metadata",
      raw_content:
        "Account metadata for mule.test@okaxis (IFSC HDFC0001234): shared device/payment handle REF-0081 observed across VY-1043 and VY-1044.",
      sha256_digest:
        "3c9a1e5b7d2f4081a6b4c2d9e0f1a2b3c4d5e6f708192a3b4c5d6e7f8091a2b3",
      hash_algorithm: "sha256",
      device_particulars: { record_code: "E-109", source_system: "Test Bank API Sandbox" },
      acquired_at: iso(150),
      acquired_by_id: "00000000-0000-4000-8000-000000000101",
      bsa_63_part_a_ready: true,
      bsa_63_part_b_signed_by_id: null,
    },
  ];

  const observations: ObservationItem[] = [
    {
      id: "obs-1",
      case_id: "case-vy-1042",
      evidence_record_id: "ev-104",
      observation_type: "indicator_extraction",
      tier: "tier_1_deterministic",
      indicator_type: "shared_ref",
      indicator_value: "REF-0081",
      summary_text:
        "Shared reference in two records: E-104 (Transaction log) and E-109 (Account metadata).",
      confidence: 0.88,
      is_derived: true,
      created_at: iso(45),
    },
    {
      id: "obs-2",
      case_id: "case-vy-1043",
      evidence_record_id: "ev-109",
      observation_type: "indicator_extraction",
      tier: "tier_1_deterministic",
      indicator_type: "vpa",
      indicator_value: "mule.test@okaxis",
      summary_text: "UPI handle linked to account metadata E-109.",
      confidence: 0.95,
      is_derived: true,
      created_at: iso(60),
    },
  ];

  const conversations: ConversationItem[] = [
    {
      id: "conv-1",
      case_id: "case-vy-1042",
      provider: "whatsapp_cloud",
      external_thread_id: "wa-syn-thread-9001",
      participant_label: "Consenting Test Complainant (+91-90000-00001)",
      consent_opt_in: true,
      csw_expires_at: new Date(now.getTime() + 18 * 3600_000).toISOString(),
      status: "active",
      created_at: iso(130),
    },
    {
      id: "conv-2",
      case_id: "case-vy-1043",
      provider: "telegram_bot",
      external_thread_id: "tg-syn-thread-9002",
      participant_label: "Consenting Test Victim (@syn_victim_02)",
      consent_opt_in: true,
      csw_expires_at: new Date(now.getTime() + 12 * 3600_000).toISOString(),
      status: "active",
      created_at: iso(90),
    },
  ];

  const messages: MessageItem[] = [
    {
      id: "msg-1",
      conversation_id: "conv-1",
      provider: "whatsapp_cloud",
      provider_message_id: "wamid.syn.0001",
      direction: "inbound",
      sender_external_id: "919000000001",
      body_text: evidence[0].raw_content,
      delivery_status: "received",
      occurred_at: iso(125),
    },
    {
      id: "msg-2",
      conversation_id: "conv-2",
      provider: "telegram_bot",
      provider_message_id: "tgmsg.syn.0002",
      direction: "inbound",
      sender_external_id: "tg_9000002",
      body_text:
        "Caller claimed CBI digital arrest warrant; asked transfer to escrow.syn@icici IFSC ICIC0000456 UTR998877665544.",
      delivery_status: "received",
      occurred_at: iso(85),
    },
  ];

  const reviews: ReviewDecisionItem[] = [
    {
      id: "rev-1",
      case_id: "case-vy-1042",
      target_type: "hypothesis",
      target_id: "hyp-1",
      decision: "pending",
      reviewer_id: null,
      rationale:
        "Shared reference in two records — A matching reference requires independent verification.",
      decided_at: null,
      created_at: iso(45),
    },
    {
      id: "rev-2",
      case_id: "case-vy-1042",
      target_type: "bsa_63_part_b",
      target_id: "ev-104",
      decision: "pending",
      reviewer_id: null,
      rationale: "BSA Sec 63 Part B forensic verification for E-104.",
      decided_at: null,
      created_at: iso(40),
    },
  ];

  const activity: ActivityLogItem[] = [
    {
      id: "act-1",
      case_id: "case-vy-1042",
      case_number: "VY-1042",
      event_text: "Evidence record E-104 added (Transaction log)",
      status: "completed",
      created_at: iso(15),
    },
    {
      id: "act-2",
      case_id: "case-vy-1043",
      case_number: "VY-1043",
      event_text: "Shared reference REF-0081 detected across E-104 and E-109",
      status: "pending_review",
      created_at: iso(45),
    },
    {
      id: "act-3",
      case_id: "case-vy-1043",
      case_number: "VY-1043",
      event_text: "Evidence record E-109 ingested (Account metadata)",
      status: "completed",
      created_at: iso(120),
    },
  ];

  const engagements: DemoEngagement[] = [
    {
      id: "eng-1",
      case_id: "case-vy-1042",
      conversation_id: "conv-1",
      status: "pending_approval",
      status_reason: "Awaiting investigator approval before any AI reply.",
      replies_sent: 0,
      max_autonomous_replies: 5,
      objective: "Identify payment and contact details",
    },
    {
      id: "eng-2",
      case_id: "case-vy-1043",
      conversation_id: "conv-2",
      status: "paused",
      status_reason: "Paused by Cyber Cell supervisor.",
      replies_sent: 1,
      max_autonomous_replies: 5,
      objective: "Collect impersonated officer handle & UPI destination",
    },
  ];

  return {
    cases,
    evidence,
    observations,
    conversations,
    messages,
    reviews,
    activity,
    engagements,
  };
}

const g = globalThis as unknown as { __vyuhDemoState?: DemoState };
export function getDemoState(): DemoState {
  if (!g.__vyuhDemoState) {
    g.__vyuhDemoState = createInitialState();
  }
  return g.__vyuhDemoState;
}

export function getDemoOverview(): OverviewMetrics {
  const s = getDemoState();
  return {
    total_cases: s.cases.length,
    open_cases: s.cases.filter((c) => c.status === "open" || c.status === "triage").length,
    total_conversations: s.conversations.length,
    total_messages: s.messages.length,
    total_evidence_records: s.evidence.length,
    pending_reviews: s.reviews.filter((r) => r.decision === "pending").length,
    approved_reviews: s.reviews.filter((r) => r.decision === "approved").length,
    possible_links: 3,
    processing_pending: 0,
    processing_running: 0,
    processing_failed: 0,
    audit_events_count: s.activity.length,
    external_messaging_enabled: false,
    environment: "synthetic_demo_vercel",
  };
}

export function getDemoGraph(): GraphResponse {
  return {
    nodes: [
      {
        id: "case:VY-1042",
        node_type: "case",
        code: "VY-1042",
        subtitle: "Case",
        description: "Online financial fraud",
        case_id: "case-vy-1042",
      },
      {
        id: "case:VY-1043",
        node_type: "case",
        code: "VY-1043",
        subtitle: "Case",
        description: "Impersonation scam",
        case_id: "case-vy-1043",
      },
      {
        id: "case:VY-1044",
        node_type: "case",
        code: "VY-1044",
        subtitle: "Case",
        description: "UPI fraud and related activity",
        case_id: "case-vy-1044",
      },
      {
        id: "ev:E-104",
        node_type: "evidence",
        code: "E-104",
        subtitle: "Evidence record",
        description: "Transaction log (UPI)",
        case_id: "case-vy-1042",
        evidence_id: "ev-104",
      },
      {
        id: "ev:E-109",
        node_type: "evidence",
        code: "E-109",
        subtitle: "Evidence record",
        description: "Account metadata",
        case_id: "case-vy-1043",
        evidence_id: "ev-109",
      },
      {
        id: "ref:REF-0081",
        node_type: "shared_ref",
        code: "REF-0081",
        subtitle: "Shared reference",
        description: "Common identifier across records",
        case_id: "case-vy-1042",
      },
    ],
    edges: [
      { id: "e-1", source: "case:VY-1042", target: "ev:E-104", label: "contains" },
      { id: "e-2", source: "case:VY-1043", target: "ev:E-104", label: "implicated_in" },
      { id: "e-3", source: "case:VY-1043", target: "ev:E-109", label: "contains" },
      { id: "e-4", source: "case:VY-1044", target: "ev:E-109", label: "references" },
      { id: "e-5", source: "ev:E-104", target: "ref:REF-0081", label: "shared_reference" },
      { id: "e-6", source: "ev:E-109", target: "ref:REF-0081", label: "shared_reference" },
    ],
  };
}

export function getDemoOperations(): OperationsStatus {
  return {
    counts_by_status: {
      PENDING: 0,
      RUNNING: 0,
      RETRY_WAIT: 0,
      COMPLETED: 2,
      FAILED: 0,
    },
    workers: [
      {
        worker_id: "synthetic-demo-worker",
        status: "healthy",
        last_heartbeat_at: new Date().toISOString(),
        processed_count: 2,
        failed_count: 0,
      },
    ],
    failed_jobs: [],
  };
}

export function getDemoIntegrationsStatus() {
  return [
    {
      provider: "telegram_bot",
      display_name: "Telegram Bot API",
      state: "disabled",
      detail: "Disabled until authorized BotFather test token is configured.",
      live_verified: false,
      missing_requirements: ["TELEGRAM_BOT_TOKEN"],
    },
    {
      provider: "whatsapp_cloud",
      display_name: "WhatsApp Cloud API",
      state: "disabled",
      detail: "Disabled until Meta Business portfolio & approved templates are configured.",
      live_verified: false,
      missing_requirements: ["WHATSAPP_ACCESS_TOKEN", "WHATSAPP_PHONE_NUMBER_ID"],
    },
    {
      provider: "social_restricted",
      display_name: "Instagram / Social DM",
      state: "restricted",
      detail: "Inbound-only cyber patrolling; outbound bot initiation prohibited.",
      live_verified: false,
      missing_requirements: ["Official API authorization"],
    },
  ];
}
