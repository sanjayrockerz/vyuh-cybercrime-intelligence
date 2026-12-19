"use client";

import React, { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import {
  Check,
  CheckCircle2,
  ChevronRight,
  ClipboardCheck,
  Clock,
  FileText,
  Folder,
  Layers,
  Share2,
  XCircle,
} from "lucide-react";
import {
  ActivityLogItem,
  apiFetch,
  EvidenceRecordItem,
  GraphNodeData,
  GraphResponse,
  OverviewMetrics,
  ReviewDecisionItem,
} from "@/lib/api";
import { EmptyState, ErrorState, LoadingState } from "@/components/StateViews";
import { EvidenceGraphCanvas } from "@/components/EvidenceGraphCanvas";
import { EvidencePreviewModal } from "@/components/EvidencePreviewModal";

function formatEventTime(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString("en-GB", {
    day: "2-digit",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  });
}

export default function OverviewPage() {
  const router = useRouter();
  const [metrics, setMetrics] = useState<OverviewMetrics | null>(null);
  const [graph, setGraph] = useState<GraphResponse | null>(null);
  const [reviews, setReviews] = useState<ReviewDecisionItem[]>([]);
  const [evidenceList, setEvidenceList] = useState<EvidenceRecordItem[]>([]);
  const [activity, setActivity] = useState<ActivityLogItem[]>([]);
  const [previewRecord, setPreviewRecord] = useState<EvidenceRecordItem | null>(
    null
  );
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [reviewError, setReviewError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [staleWarning, setStaleWarning] = useState(false);
  const reqSeqRef = React.useRef(0);

  const loadAll = useCallback(async (isPoll = false) => {
    const seq = ++reqSeqRef.current;
    if (!isPoll) {
      setLoading(true);
      setError(null);
    }
    try {
      const [m, g, r, ev, act] = await Promise.all([
        apiFetch<OverviewMetrics>("/api/v1/overview"),
        apiFetch<GraphResponse>("/api/v1/graph"),
        apiFetch<ReviewDecisionItem[]>("/api/v1/reviews"),
        apiFetch<EvidenceRecordItem[]>("/api/v1/evidence"),
        apiFetch<ActivityLogItem[]>("/api/v1/activity"),
      ]);
      if (seq !== reqSeqRef.current) return;
      setMetrics(m);
      setGraph(g);
      setReviews(r);
      setEvidenceList(ev);
      setActivity(act);
      setStaleWarning(false);
    } catch (err) {
      if (seq !== reqSeqRef.current) return;
      if (isPoll) {
        setStaleWarning(true);
      } else {
        setError(err instanceof Error ? err.message : "Failed to load overview");
      }
    } finally {
      if (!isPoll && seq === reqSeqRef.current) {
        setLoading(false);
      }
    }
  }, []);

  useEffect(() => {
    loadAll(false);
    const timer = setInterval(() => {
      loadAll(true);
    }, 5000);
    return () => clearInterval(timer);
  }, [loadAll]);

  const activeReview =
    reviews.find((r) => r.decision === "pending" && r.target_type === "hypothesis") ||
    reviews.find((r) => r.decision === "pending") ||
    reviews[0] ||
    null;

  const handleReviewDecision = async (decision: "approved" | "rejected") => {
    if (!activeReview) return;
    setSubmitting(true);
    setReviewError(null);
    try {
      await apiFetch(`/api/v1/reviews/${activeReview.id}/decide`, {
        method: "POST",
        body: JSON.stringify({
          decision,
          rationale:
            decision === "approved"
              ? "Verified shared reference REF-0081 across E-104 and E-109."
              : "Rejected link pending further corroborating evidence.",
        }),
      });
      await loadAll();
    } catch (err) {
      setReviewError(
        err instanceof Error ? err.message : "Failed to submit review decision"
      );
    } finally {
      setSubmitting(false);
    }
  };

  const handleSelectGraphNode = (node: GraphNodeData) => {
    if (node.evidence_id) {
      const found = evidenceList.find((e) => e.id === node.evidence_id);
      if (found) {
        setPreviewRecord(found);
        return;
      }
    }
    if (node.case_id && node.node_type === "case") {
      router.push(`/cases/${node.case_id}`);
    }
  };

  const openEvidenceByCode = (code: string, fallbackIndex: number) => {
    const matched =
      evidenceList.find((e) => e.title.includes(code)) ||
      evidenceList[fallbackIndex] ||
      evidenceList[0];
    if (matched) setPreviewRecord(matched);
  };

  if (loading) return <LoadingState />;
  if (error) return <ErrorState message={error} onRetry={loadAll} />;
  if (!metrics) {
    return (
      <EmptyState
        title="No Overview Data"
        description="Backend returned no metrics for the current identity."
      />
    );
  }

  const metricCards = [
    {
      label: "Active cases",
      value: metrics.open_cases,
      icon: Folder,
      bg: "bg-[#EFF8F7]",
      borderLeft: "border-l-[#087F83]",
      iconColor: "text-[#087F83]",
    },
    {
      label: "Evidence records",
      value: metrics.total_evidence_records,
      icon: Layers,
      bg: "bg-[#EFF6FA]",
      borderLeft: "border-l-[#3E76A8]",
      iconColor: "text-[#3E76A8]",
    },
    {
      label: "Pending reviews",
      value: metrics.pending_reviews,
      icon: ClipboardCheck,
      bg: "bg-[#FDF6E8]",
      borderLeft: "border-l-[#C58320]",
      iconColor: "text-[#8A5610]",
    },
    {
      label: "Possible links",
      value: metrics.possible_links,
      icon: Share2,
      bg: "bg-[#EFF8F7]",
      borderLeft: "border-l-[#087F83]",
      iconColor: "text-[#087F83]",
    },
  ];

  return (
    <div className="space-y-5">
      {(staleWarning ||
        (metrics.processing_pending || 0) > 0 ||
        (metrics.processing_running || 0) > 0 ||
        (metrics.processing_failed || 0) > 0) && (
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-200 bg-white px-4 py-2 text-xs text-vyuh-navy shadow-sm">
          <div className="flex items-center gap-3">
            <span className="font-semibold text-vyuh-teal">Worker queue:</span>
            <span>Pending: {metrics.processing_pending || 0}</span>
            <span>Running: {metrics.processing_running || 0}</span>
            <span className={(metrics.processing_failed || 0) > 0 ? "font-semibold text-red-700" : ""}>
              Failed: {metrics.processing_failed || 0}
            </span>
          </div>
          {staleWarning && (
            <span className="text-vyuh-amberText font-medium">
              Reconnecting to live API...
            </span>
          )}
        </div>
      )}
      {/* 4 Equal-Width Metric Cards */}
      <section
        aria-label="Investigation metrics"
        className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4"
      >
        {metricCards.map((card) => {
          const Icon = card.icon;
          return (
            <div
              key={card.label}
              className={`flex items-center gap-4 rounded-xl border border-slate-200 border-l-4 ${card.borderLeft} ${card.bg} px-5 py-4 shadow-sm`}
            >
              <Icon className={`h-7 w-7 shrink-0 stroke-[1.6] ${card.iconColor}`} />
              <div>
                <p className="text-[13px] font-medium text-vyuh-navy">
                  {card.label}
                </p>
                <p className="text-[28px] font-bold leading-tight text-vyuh-navy">
                  {card.value}
                </p>
              </div>
            </div>
          );
        })}
      </section>

      {/* Central Workspace: ~65% Graph + ~35% Review Workspace */}
      <section className="grid grid-cols-1 gap-5 lg:grid-cols-12 items-start">
        <div className="lg:col-span-8">
          {graph && graph.nodes.length > 0 ? (
            <EvidenceGraphCanvas
              graph={graph}
              onSelectNode={handleSelectGraphNode}
              heightClass="h-[360px]"
            />
          ) : (
            <EmptyState
              title="No Relationship Graph Nodes"
              description="Ingest evidence or run bounded analysis to populate the graph."
            />
          )}
        </div>

        <div className="lg:col-span-4 rounded-xl border border-slate-200 bg-white shadow-sm overflow-hidden">
          <div className="flex items-center gap-2 border-b border-slate-200 px-4 py-3">
            <ClipboardCheck className="h-4 w-4 text-vyuh-teal" />
            <h2 className="text-[15px] font-bold text-vyuh-navy">
              Review workspace
            </h2>
          </div>

          <div className="p-4 space-y-3.5">
            {activeReview ? (
              <>
                <div>
                  <span
                    className={`inline-block rounded-md px-2.5 py-0.5 text-[11px] font-semibold ${
                      activeReview.decision === "pending"
                        ? "bg-[#FDF3DC] text-[#9E6311]"
                        : activeReview.decision === "approved"
                        ? "bg-[#E2F5F0] text-[#0E6D5A]"
                        : "bg-red-50 text-red-700"
                    }`}
                  >
                    {activeReview.decision === "pending"
                      ? "Pending review"
                      : activeReview.decision === "approved"
                      ? "Accepted"
                      : "Rejected"}
                  </span>

                  <h3 className="mt-2 text-[16px] font-bold text-vyuh-navy leading-snug">
                    Shared reference in two records
                  </h3>
                  <p className="mt-1 text-[12.5px] text-slate-600 leading-relaxed">
                    A matching reference requires independent verification.
                  </p>
                </div>

                <div>
                  <p className="text-[12px] font-semibold text-vyuh-navy mb-1.5">
                    Source records
                  </p>
                  <div className="space-y-1.5">
                    <button
                      type="button"
                      onClick={() => openEvidenceByCode("E-104", 0)}
                      className="w-full flex items-center justify-between rounded-lg border border-slate-200 bg-white px-3 py-2 text-left text-xs hover:border-vyuh-teal hover:bg-slate-50 transition"
                    >
                      <span className="flex items-center gap-2 min-w-0">
                        <FileText className="h-4 w-4 text-[#224B7A] shrink-0" />
                        <span className="font-bold text-vyuh-navy">E-104</span>
                        <span className="text-slate-600 truncate">
                          Transaction log (UPI)
                        </span>
                      </span>
                      <ChevronRight className="h-4 w-4 text-slate-400 shrink-0" />
                    </button>

                    <button
                      type="button"
                      onClick={() => openEvidenceByCode("E-109", 1)}
                      className="w-full flex items-center justify-between rounded-lg border border-slate-200 bg-white px-3 py-2 text-left text-xs hover:border-vyuh-teal hover:bg-slate-50 transition"
                    >
                      <span className="flex items-center gap-2 min-w-0">
                        <FileText className="h-4 w-4 text-[#224B7A] shrink-0" />
                        <span className="font-bold text-vyuh-navy">E-109</span>
                        <span className="text-slate-600 truncate">
                          Account metadata
                        </span>
                      </span>
                      <ChevronRight className="h-4 w-4 text-slate-400 shrink-0" />
                    </button>
                  </div>
                </div>

                <div>
                  <p className="text-[12px] font-semibold text-vyuh-navy mb-1.5">
                    Alternative explanation
                  </p>
                  <div className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-2.5 text-[11.5px] leading-relaxed text-vyuh-navy">
                    The reference could be a reused identifier (e.g., common
                    device or payment handle) not necessarily linked to the same
                    actor.
                  </div>
                </div>

                {reviewError && (
                  <div className="rounded-md border border-red-200 bg-red-50 px-2.5 py-1.5 text-[11px] text-red-800">
                    {reviewError}
                  </div>
                )}

                <div className="grid grid-cols-2 gap-2.5 pt-1">
                  <button
                    type="button"
                    disabled={submitting || activeReview.decision !== "pending"}
                    onClick={() => handleReviewDecision("rejected")}
                    className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-semibold text-vyuh-navy hover:bg-slate-50 disabled:opacity-50"
                  >
                    Reject
                  </button>
                  <button
                    type="button"
                    disabled={submitting || activeReview.decision !== "pending"}
                    onClick={() => handleReviewDecision("approved")}
                    className="inline-flex items-center justify-center gap-1.5 rounded-lg bg-vyuh-teal px-3 py-2 text-xs font-semibold text-white hover:bg-vyuh-tealHover disabled:opacity-50"
                  >
                    <Check className="h-3.5 w-3.5" />
                    <span>Accept finding</span>
                  </button>
                </div>
              </>
            ) : (
              <EmptyState
                title="No Active Reviews"
                description="All findings have been adjudicated."
              />
            )}
          </div>
        </div>
      </section>

      {/* Activity Table */}
      <section className="rounded-xl border border-slate-200 bg-white shadow-sm overflow-hidden">
        <div className="flex items-center gap-2 border-b border-slate-200 px-5 py-3">
          <Clock className="h-4 w-4 text-vyuh-navy" />
          <h2 className="text-[15px] font-bold text-vyuh-navy">
            Recent evidence activity
          </h2>
        </div>

        {activity.length === 0 ? (
          <div className="p-6">
            <EmptyState
              title="No Recent Activity"
              description="Audit and evidence events will appear here."
            />
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse">
              <thead>
                <tr className="border-b border-slate-200 bg-slate-50/60 text-[12px] font-semibold text-slate-600">
                  <th className="px-5 py-2.5">Time</th>
                  <th className="px-5 py-2.5">Case</th>
                  <th className="px-5 py-2.5">Event</th>
                  <th className="px-5 py-2.5">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 text-[13px]">
                {activity.slice(0, 6).map((row) => {
                  const isPending = row.status === "pending_review";
                  const isRejected = row.status === "rejected";
                  return (
                    <tr key={row.id} className="hover:bg-slate-50/70">
                      <td className="px-5 py-2.5 whitespace-nowrap text-slate-600 text-[12.5px]">
                        {formatEventTime(row.created_at)}
                      </td>
                      <td className="px-5 py-2.5 whitespace-nowrap">
                        <span className="inline-flex items-center gap-1.5 font-semibold text-vyuh-navy">
                          <Folder className="h-4 w-4 text-[#175B5E]" />
                          <span>{row.case_number}</span>
                        </span>
                      </td>
                      <td className="px-5 py-2.5 text-vyuh-navy">
                        {row.event_text}
                      </td>
                      <td className="px-5 py-2.5 whitespace-nowrap">
                        {isPending ? (
                          <span className="inline-flex items-center gap-1 rounded-full bg-[#FDF3DC] px-2.5 py-0.5 text-[11.5px] font-semibold text-[#9E6311]">
                            <Clock className="h-3 w-3" />
                            <span>Pending review</span>
                          </span>
                        ) : isRejected ? (
                          <span className="inline-flex items-center gap-1 rounded-full bg-red-50 px-2.5 py-0.5 text-[11.5px] font-semibold text-red-700">
                            <XCircle className="h-3 w-3" />
                            <span>Rejected</span>
                          </span>
                        ) : (
                          <span className="inline-flex items-center gap-1 rounded-full bg-[#E1F5EE] px-2.5 py-0.5 text-[11.5px] font-semibold text-[#0E6D5A]">
                            <CheckCircle2 className="h-3 w-3" />
                            <span>Completed</span>
                          </span>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <EvidencePreviewModal
        record={previewRecord}
        onClose={() => setPreviewRecord(null)}
      />
    </div>
  );
}
