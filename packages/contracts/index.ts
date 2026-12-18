export type MessagingProvider = "whatsapp_cloud" | "telegram_bot";

export type DeliveryStatus =
  | "queued"
  | "sent"
  | "delivered"
  | "read"
  | "failed"
  | "blocked_policy"
  | "disabled_stub";

export type AnalysisTaskType =
  | "summarization"
  | "extraction"
  | "contradiction_review"
  | "evidence_completeness";

export interface SourceReference {
  evidence_record_id: string;
  sha256_digest: string;
  message_id?: string | null;
  excerpt?: string | null;
}

export interface OverviewMetrics {
  total_cases: number;
  open_cases: number;
  total_conversations: number;
  total_messages: number;
  total_evidence_records: number;
  pending_reviews: number;
  approved_reviews: number;
  audit_events_count: number;
  external_messaging_enabled: boolean;
  environment: string;
}
