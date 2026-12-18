export function resolveApiBaseUrl(): string {
  const configured = process.env.NEXT_PUBLIC_API_URL?.trim();
  if (configured) return configured.replace(/\/$/, "");
  if (typeof window !== "undefined") {
    const host = window.location.hostname;
    if (host === "localhost" || host === "127.0.0.1") {
      return `http://${host}:8000`;
    }
    return "";
  }
  return "http://localhost:8000";
}

export function isSyntheticFallbackMode(): boolean {
  if (process.env.NEXT_PUBLIC_API_URL?.trim()) return false;
  if (typeof window === "undefined") return false;
  const host = window.location.hostname;
  return host !== "localhost" && host !== "127.0.0.1";
}

export const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL || "";

export const DEV_IDENTITIES = [
  {
    id: "00000000-0000-4000-8000-000000000101",
    shortLabel: "Investigator",
    label: "Inspector K. Aravind (Investigator)",
    unit: "Chennai Cyber Crime Wing",
  },
  {
    id: "00000000-0000-4000-8000-000000000102",
    shortLabel: "Forensic Expert",
    label: "Dr. S. Meenakshi (Forensic Expert)",
    unit: "TN Cyber Forensic Lab",
  },
  {
    id: "00000000-0000-4000-8000-000000000103",
    shortLabel: "Viewer",
    label: "Audit Observer (Viewer)",
    unit: "TN CCW Oversight",
  },
  {
    id: "00000000-0000-4000-8000-000000000104",
    shortLabel: "Unassigned",
    label: "Unassigned Officer (Outsider)",
    unit: "Madurai Cyber Cell",
  },
];

export function getSelectedDevUserId(): string {
  if (typeof window === "undefined") return DEV_IDENTITIES[0].id;
  return window.localStorage.getItem("vyuh_dev_user_id") || DEV_IDENTITIES[0].id;
}

export function setSelectedDevUserId(id: string): void {
  if (typeof window !== "undefined") {
    window.localStorage.setItem("vyuh_dev_user_id", id);
  }
}

export async function apiFetch<T>(
  path: string,
  options: RequestInit = {}
): Promise<T> {
  const headers = new Headers(options.headers || {});
  if (!headers.has("Content-Type") && options.body) {
    headers.set("Content-Type", "application/json");
  }
  headers.set("X-Dev-User-Id", getSelectedDevUserId());

  const baseUrl = resolveApiBaseUrl();
  const res = await fetch(`${baseUrl}${path}`, {
    ...options,
    headers,
    cache: "no-store",
  });

  if (!res.ok) {
    let detail = `HTTP ${res.status}`;
    try {
      const errBody = await res.json();
      if (errBody?.detail) {
        detail =
          typeof errBody.detail === "string"
            ? errBody.detail
            : JSON.stringify(errBody.detail);
      }
    } catch {
      // ignore json parse failure
    }
    throw new Error(detail);
  }
  return res.json() as Promise<T>;
}

export interface OverviewMetrics {
  total_cases: number;
  open_cases: number;
  total_conversations: number;
  total_messages: number;
  total_evidence_records: number;
  pending_reviews: number;
  approved_reviews: number;
  possible_links: number;
  processing_pending?: number;
  processing_running?: number;
  processing_failed?: number;
  audit_events_count: number;
  external_messaging_enabled: boolean;
  environment: string;
}

export interface OperationsStatus {
  counts_by_status: Record<string, number>;
  workers: Array<{
    worker_id: string;
    status: string;
    last_heartbeat_at: string;
    processed_count: number;
    failed_count: number;
  }>;
  failed_jobs: Array<{
    id: string;
    case_id: string;
    evidence_record_id: string;
    status: string;
    attempts: number;
    max_attempts: number;
    last_error?: string | null;
  }>;
}

export interface CaseReportResponse {
  generated_at: string;
  case: CaseItem;
  integrity_manifest: Array<Record<string, unknown>>;
  approved_findings: Array<Record<string, unknown>>;
  review_history: ReviewDecisionItem[];
}

export interface CaseItem {
  id: string;
  case_number: string;
  title: string;
  scam_category: string;
  status: string;
  jurisdiction_unit: string;
  reported_loss_inr: number;
  summary: string;
  created_by_id: string;
  created_at: string;
  updated_at: string;
}

export interface EvidenceRecordItem {
  id: string;
  case_id: string;
  source_message_id?: string | null;
  evidence_type: string;
  title: string;
  raw_content: string;
  sha256_digest: string;
  hash_algorithm: string;
  device_particulars: Record<string, unknown>;
  acquired_at: string;
  acquired_by_id: string;
  bsa_63_part_a_ready: boolean;
  bsa_63_part_b_signed_by_id?: string | null;
}

export interface ObservationItem {
  id: string;
  case_id: string;
  evidence_record_id: string;
  observation_type: string;
  tier: string;
  indicator_type?: string | null;
  indicator_value?: string | null;
  summary_text: string;
  confidence: number;
  language_code?: string | null;
  observed_at?: string | null;
  is_derived: boolean;
  extraction_version?: number;
  observation_category?: string;
  normalized_value?: string | null;
  source_span_text?: string | null;
  span_start?: number | null;
  span_end?: number | null;
  extraction_method?: string;
  parser_version?: string;
  review_status?: string;
  ambiguity_flag?: boolean;
  created_at: string;
}

export interface TimelineEntryItem {
  id: string;
  entry_type: string;
  title: string;
  details: string;
  valid_time: string;
  system_time: string;
}

export interface CaseReplayResponse {
  case_id: string;
  as_of: string;
  evidence_count: number;
  evidence_records: EvidenceRecordItem[];
  observations: ObservationItem[];
  relationships: Array<{
    id: string;
    from_entity: string;
    relation_type: string;
    to_entity: string;
    lifecycle_state: string;
    verification_status: string;
    alternative_explanations: string[];
  }>;
  review_decisions: ReviewDecisionItem[];
}

export interface HypothesisDetailItem {
  id: string;
  case_id: string;
  hypothesis_code: string;
  subject_identifier: string;
  title: string;
  proposed_explanation: string;
  supporting_observation_ids: string[];
  conflicting_observation_ids: string[];
  source_evidence_ids: string[];
  alternative_explanations: string[];
  unresolved_questions: string[];
  analysis_version: number;
  review_status: string;
  version: number;
  review_decision_id?: string | null;
  rationale: string;
  created_at: string;
}

export interface ContradictionItem {
  id: string;
  case_id: string;
  explanation: string;
  disposition: string;
  disposition_reason: string;
  source_evidence_ids: string[];
  version: number;
  created_at: string;
}

export interface EvidenceGapItem {
  id: string;
  case_id: string;
  gap_type: string;
  reason: string;
  evidence_ids: string[];
  review_status: string;
  version: number;
  created_at: string;
}

export interface ConversationItem {
  id: string;
  case_id: string;
  provider: string;
  external_thread_id: string;
  participant_label: string;
  consent_opt_in: boolean;
  csw_expires_at?: string | null;
  status: string;
  created_at: string;
}

export interface MessageItem {
  id: string;
  conversation_id: string;
  provider: string;
  provider_message_id: string;
  direction: string;
  sender_external_id: string;
  body_text: string;
  delivery_status: string;
  error_code?: string | null;
  error_detail?: string | null;
  occurred_at: string;
}

export interface ReviewDecisionItem {
  id: string;
  case_id: string;
  target_type: string;
  target_id: string;
  decision: string;
  reviewer_id?: string | null;
  rationale: string;
  decided_at?: string | null;
  created_at: string;
}

export interface GraphNodeData {
  id: string;
  node_type: "case" | "evidence" | "shared_ref";
  code: string;
  subtitle: string;
  description: string;
  case_id?: string | null;
  evidence_id?: string | null;
}

export interface GraphEdgeData {
  id: string;
  source: string;
  target: string;
  label: string;
}

export interface GraphResponse {
  nodes: GraphNodeData[];
  edges: GraphEdgeData[];
}

export interface ActivityLogItem {
  id: string;
  case_id?: string | null;
  case_number: string;
  event_text: string;
  status: string;
  created_at: string;
}
