"use client";

import Link from "next/link";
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
  HelpCircle,
  Layers,
  Share2,
  XCircle,
} from "lucide-react";
import {
  ActivityLogItem,
  apiFetch,
  CaseItem,
  EvidenceGapItem,
  EvidenceRecordItem,
  GraphNodeData,
  GraphResponse,
  HypothesisDetailItem,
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
  const [cases, setCases] = useState<CaseItem[]>([]);
  const [hypotheses, setHypotheses] = useState<HypothesisDetailItem[]>([]);
  const [gaps, setGaps] = useState<EvidenceGapItem[]>([]);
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
  const [rationaleNote, setRationaleNote] = useState("");
  const reqSeqRef = React.useRef(0);

  const loadAll = useCallback(async (isPoll = false) => {
    const seq = ++reqSeqRef.current;
    if (!isPoll) {
      setLoading(true);
      setError(null);
    }
    try {
      const [m, g, cs, r, ev, act] = await Promise.all([
        apiFetch<OverviewMetrics>("/api/v1/overview"),
        apiFetch<GraphResponse>("/api/v1/graph"),
        apiFetch<CaseItem[]>("/api/v1/cases"),
        apiFetch<ReviewDecisionItem[]>("/api/v1/reviews"),
        apiFetch<EvidenceRecordItem[]>("/api/v1/evidence"),
        apiFetch<ActivityLogItem[]>("/api/v1/activity"),
      ]);
      if (seq !== reqSeqRef.current) return;

      setMetrics(m);
      setGraph(g);
      setCases(cs);
      setReviews(r);
      setEvidenceList(ev);
      setActivity(act);
      setStaleWarning(false);

      if (cs.length > 0) {
        const primaryCaseId = cs[0].id;
        const [hyps, caseGaps] = await Promise.all([
          apiFetch<HypothesisDetailItem[]>(
            `/api/v1/cases/${primaryCaseId}/hypotheses`
          ).catch(() => [] as HypothesisDetailItem[]),
          apiFetch<EvidenceGapItem[]>(
            `/api/v1/cases/${primaryCaseId}/gaps`
          ).catch(() => [] as EvidenceGapItem[]),
        ]);
        if (seq === reqSeqRef.current) {
          setHypotheses(hyps);
          setGaps(caseGaps);
        }
      }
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

  const activeHypothesis =
    hypotheses.find((h) => h.review_status === "PROPOSED") ||
    hypotheses.find((h) => h.review_status === "NEEDS_INFORMATION") ||
    hypotheses[0] ||
    null;

  const activeReview =
    reviews.find((r) => r.decision === "pending" && r.target_type === "hypothesis") ||
    reviews.find((r) => r.decision === "pending") ||
    reviews[0] ||
    null;

  const handleHypothesisDecision = async (
    targetStatus: "ACCEPTED" | "REJECTED" | "NEEDS_INFORMATION"
  ) => {
    if (submitting) return;
    setSubmitting(true);
    setReviewError(null);
    const defaultNote =
      targetStatus === "ACCEPTED"
        ? "Verified shared reference across E-104 and E-109."
        : targetStatus === "NEEDS_INFORMATION"
        ? "Requested additional telecom/bank subscriber corroboration."
        : "Rejected uncorroborated link pending further evidence.";

    try {
      if (activeHypothesis) {
        await apiFetch(`/api/v1/hypotheses/${activeHypothesis.id}/decide`, {
          method: "POST",
          body: JSON.stringify({
            target_status: targetStatus,
            rationale: rationaleNote.trim() || defaultNote,
            expected_version: activeHypothesis.version,
            idempotency_key: `ov-${activeHypothesis.id}-v${activeHypothesis.version}-${targetStatus}`,
          }),
        });
      } else if (activeReview) {
        await apiFetch(`/api/v1/reviews/${activeReview.id}/decide`, {
          method: "POST",
          body: JSON.stringify({
            decision:
              targetStatus === "ACCEPTED"
                ? "approved"
                : targetStatus === "NEEDS_INFORMATION"
                ? "needs_more_evidence"
                : "rejected",
            rationale: rationaleNote.trim() || defaultNote,
          }),
        });
      }
      setRationaleNote("");
      await loadAll(false);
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

  const openEvidenceByIdOrCode = (idOrCode: string, fallbackIdx: number) => {
    const matched =
      evidenceList.find((e) => e.id === idOrCode || e.title.includes(idOrCode)) ||
      evidenceList[fallbackIdx] ||
      evidenceList[0];
    if (matched) setPreviewRecord(matched);
  };

  if (loading) return <LoadingState />;
  if (error) return <ErrorState message={error} onRetry={() => loadAll(false)} />;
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
      borderLeft: "border-l-vyuh-teal",
      iconColor: "text-vyuh-teal",
    },
    {
      label: "Evidence records",
      value: metrics.total_evidence_records,
      icon: Layers,
      bg: "bg-[#EFF6FA]",
      borderLeft: "border-l-vyuh-blue",
      iconColor: "text-vyuh-blue",
    },
    {
      label: "Pending reviews",
      value: metrics.pending_reviews,
      icon: ClipboardCheck,
      bg: "bg-vyuh-amberPale",
      borderLeft: "border-l-vyuh-amber",
      iconColor: "text-vyuh-amber",
    },
    {
      label: "Possible links",
      value: metrics.possible_links,
      icon: Share2,
      bg: "bg-[#EFF8F7]",
      borderLeft: "border-l-vyuh-teal",
      iconColor: "text-vyuh-teal",
    },
  ];

  const currentStatus =
    activeHypothesis?.review_status ||
    (activeReview?.decision === "approved"
      ? "ACCEPTED"
      : activeReview?.decision === "rejected"
      ? "REJECTED"
      : "PROPOSED");

  const isTerminal = currentStatus === "ACCEPTED" || currentStatus === "REJECTED" || currentStatus === "SUPERSEDED";

  return (
    <div className="space-y-5 min-w-0">
      {(staleWarning ||
        (metrics.processing_pending || 0) > 0 ||
        (metrics.processing_running || 0) > 0 ||
        (metrics.processing_failed || 0) > 0) && (
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-vyuh-border bg-white px-4 py-2 text-xs text-vyuh-text shadow-sm">
          <div className="flex items-center gap-3">
            <span className="font-semibold text-vyuh-teal">Worker queue:</span>
            <span>Pending: {metrics.processing_pending || 0}</span>
            <span>Running: {metrics.processing_running || 0}</span>
            <span
              className={
                (metrics.processing_failed || 0) > 0
                  ? "font-semibold text-vyuh-rejected"
                  : ""
              }
            >
              Failed: {metrics.processing_failed || 0}
            </span>
          </div>
          {staleWarning && (
            <span className="text-vyuh-amber font-medium">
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
              className={`flex items-center gap-4 rounded-xl border border-vyuh-border border-l-4 ${card.borderLeft} ${card.bg} px-5 py-4 shadow-sm min-w-0`}
            >
              <Icon className={`h-6 w-6 shrink-0 stroke-[1.7] ${card.iconColor}`} />
              <div className="min-w-0">
                <p className="text-[12.5px] font-medium text-vyuh-muted truncate">
                  {card.label}
                </p>
                <p className="text-[28px] font-bold leading-tight text-vyuh-text">
                  {card.value}
                </p>
              </div>
            </div>
          );
        })}
      </section>

      {/* Central Workspace: CSS Grid with minmax(0, 1fr) to prevent clipping */}
      <section className="grid grid-cols-1 gap-5 lg:grid-cols-[minmax(0,1.7fr)_minmax(0,1fr)] items-start">
        <div className="min-w-0">
          {graph && graph.nodes.length > 0 ? (
            <EvidenceGraphCanvas
              graph={graph}
              onSelectNode={handleSelectGraphNode}
              heightClass="h-[290px] sm:h-[410px]"
            />
          ) : (
            <EmptyState
              title="No Relationship Graph Nodes"
              description="Ingest evidence or run extraction to populate the graph."
            />
          )}
        </div>

        <div className="min-w-0 rounded-xl border border-vyuh-border bg-white shadow-sm overflow-hidden">
          <div className="flex items-center justify-between gap-2 border-b border-vyuh-border px-4 py-3">
            <div className="flex items-center gap-2">
              <ClipboardCheck className="h-4 w-4 text-vyuh-teal" />
              <h2 className="text-[15px] font-bold text-vyuh-text">
                Review workspace
              </h2>
            </div>
            {activeHypothesis && (
              <span className="text-[11px] font-mono text-vyuh-muted">
                v{activeHypothesis.version}
              </span>
            )}
          </div>

          <div className="p-4 space-y-3.5">
            {activeHypothesis || activeReview ? (
              <>
                <div>
                  <span
                    className={`inline-block rounded-md px-2.5 py-0.5 text-[11px] font-semibold ${
                      currentStatus === "ACCEPTED"
                        ? "bg-[#E2F5F0] text-vyuh-success"
                        : currentStatus === "REJECTED"
                        ? "bg-red-50 text-vyuh-rejected"
                        : "bg-[#FDF3DC] text-vyuh-amber"
                    }`}
                  >
                    {currentStatus.replace("_", " ")}
                  </span>

                  <h3 className="mt-2 text-[15.5px] font-bold text-vyuh-text leading-snug">
                    {activeHypothesis?.title || "Shared reference in two records"}
                  </h3>
                  <p className="mt-1 text-[12.5px] text-vyuh-muted leading-relaxed">
                    {activeHypothesis?.proposed_explanation ||
                      "A matching reference requires independent verification."}
                  </p>
                </div>

                <div>
                  <p className="text-[11.5px] font-semibold text-vyuh-text mb-1.5">
                    Supporting source records
                  </p>
                  <div className="space-y-1.5">
                    <button
                      type="button"
                      onClick={() => openEvidenceByIdOrCode("E-104", 0)}
                      className="w-full flex items-center justify-between rounded-lg border border-vyuh-border bg-white px-3 py-2 text-left text-xs hover:border-vyuh-teal hover:bg-slate-50 transition"
                    >
                      <span className="flex items-center gap-2 min-w-0">
                        <FileText className="h-4 w-4 text-vyuh-blue shrink-0" />
                        <span className="font-bold text-vyuh-text">E-104</span>
                        <span className="text-vyuh-muted truncate">
                          Transaction log (UPI)
                        </span>
                      </span>
                      <ChevronRight className="h-4 w-4 text-slate-400 shrink-0" />
                    </button>

                    <button
                      type="button"
                      onClick={() => openEvidenceByIdOrCode("E-109", 1)}
                      className="w-full flex items-center justify-between rounded-lg border border-vyuh-border bg-white px-3 py-2 text-left text-xs hover:border-vyuh-teal hover:bg-slate-50 transition"
                    >
                      <span className="flex items-center gap-2 min-w-0">
                        <FileText className="h-4 w-4 text-vyuh-blue shrink-0" />
                        <span className="font-bold text-vyuh-text">E-109</span>
                        <span className="text-vyuh-muted truncate">
                          Account metadata
                        </span>
                      </span>
                      <ChevronRight className="h-4 w-4 text-slate-400 shrink-0" />
                    </button>
                  </div>
                </div>

                <div>
                  <p className="text-[11.5px] font-semibold text-vyuh-text mb-1">
                    Alternative explanation
                  </p>
                  <div className="rounded-lg border border-vyuh-border bg-slate-50 px-3 py-2 text-[11.5px] leading-relaxed text-vyuh-text">
                    {activeHypothesis?.alternative_explanations?.[0] ||
                      "The reference could be a reused identifier (e.g., common device or payment handle) not necessarily linked to the same actor."}
                  </div>
                </div>

                {gaps.filter((g) => g.review_status === "OPEN").length > 0 && (
                  <div className="rounded-lg border border-vyuh-amberBorder/40 bg-vyuh-amberPale px-3 py-2 text-[11px] text-vyuh-text">
                    <span className="font-semibold text-vyuh-amber">
                      Evidence gap:{" "}
                    </span>
                    {gaps.find((g) => g.review_status === "OPEN")?.reason}
                  </div>
                )}

                <input
                  type="text"
                  value={rationaleNote}
                  onChange={(e) => setRationaleNote(e.target.value)}
                  placeholder="Optional officer rationale..."
                  className="w-full rounded-lg border border-vyuh-border px-3 py-1.5 text-xs focus:border-vyuh-teal focus:outline-none"
                />

                {reviewError && (
                  <div className="rounded-md border border-red-200 bg-red-50 px-2.5 py-1.5 text-[11px] text-vyuh-rejected">
                    {reviewError}
                  </div>
                )}

                <div className="flex flex-wrap gap-2 pt-0.5">
                  <button
                    type="button"
                    disabled={submitting || isTerminal}
                    onClick={() => handleHypothesisDecision("REJECTED")}
                    className="flex-1 min-w-[80px] rounded-lg border border-vyuh-border bg-white px-2.5 py-2 text-[11.5px] font-semibold text-vyuh-text hover:bg-slate-50 disabled:opacity-50"
                  >
                    Reject
                  </button>
                  <button
                    type="button"
                    disabled={submitting || isTerminal}
                    onClick={() => handleHypothesisDecision("NEEDS_INFORMATION")}
                    className="flex-1 min-w-[105px] inline-flex items-center justify-center gap-1 rounded-lg border border-vyuh-amberBorder/60 bg-vyuh-amberPale px-2.5 py-2 text-[11.5px] font-semibold text-vyuh-amber hover:bg-[#FCECC9] disabled:opacity-50"
                  >
                    <HelpCircle className="h-3.5 w-3.5 shrink-0" />
                    <span>Request info</span>
                  </button>
                  <button
                    type="button"
                    disabled={submitting || isTerminal}
                    onClick={() => handleHypothesisDecision("ACCEPTED")}
                    className="flex-1 min-w-[105px] inline-flex items-center justify-center gap-1 rounded-lg bg-vyuh-teal px-2.5 py-2 text-[11.5px] font-semibold text-white hover:bg-vyuh-tealHover disabled:opacity-50"
                  >
                    <Check className="h-3.5 w-3.5 shrink-0" />
                    <span>Accept finding</span>
                  </button>
                </div>
              </>
            ) : (
              <EmptyState
                title="No Active Findings"
                description="All findings have been adjudicated."
              />
            )}
          </div>
        </div>
      </section>

      {/* Activity Table */}
      <section className="rounded-xl border border-vyuh-border bg-white shadow-sm overflow-hidden min-w-0">
        <div className="flex items-center gap-2 border-b border-vyuh-border px-5 py-3">
          <Clock className="h-4 w-4 text-vyuh-text" />
          <h2 className="text-[15px] font-bold text-vyuh-text">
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
                <tr className="border-b border-vyuh-border bg-slate-50/70 text-[12px] font-semibold text-vyuh-muted">
                  <th className="px-5 py-2.5">Timestamp</th>
                  <th className="px-5 py-2.5">Case</th>
                  <th className="px-5 py-2.5">Event</th>
                  <th className="px-5 py-2.5">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 text-[13px]">
                {activity.slice(0, 8).map((row) => {
                  const isPending = row.status === "pending_review";
                  const isRejected = row.status === "rejected";
                  const caseMatch = cases.find((c) => c.id === row.case_id);
                  return (
                    <tr key={row.id} className="hover:bg-slate-50/70">
                      <td className="px-5 py-2.5 whitespace-nowrap text-vyuh-muted text-[12.5px]">
                        {formatEventTime(row.created_at)}
                      </td>
                      <td className="px-5 py-2.5 whitespace-nowrap">
                        {caseMatch ? (
                          <Link
                            href={`/cases/${caseMatch.id}`}
                            className="inline-flex items-center gap-1.5 font-semibold text-vyuh-teal hover:underline"
                          >
                            <Folder className="h-4 w-4" />
                            <span>{row.case_number}</span>
                          </Link>
                        ) : (
                          <span className="inline-flex items-center gap-1.5 font-semibold text-vyuh-text">
                            <Folder className="h-4 w-4 text-vyuh-teal" />
                            <span>{row.case_number}</span>
                          </span>
                        )}
                      </td>
                      <td className="px-5 py-2.5 text-vyuh-text">
                        {row.event_text}
                      </td>
                      <td className="px-5 py-2.5 whitespace-nowrap">
                        {isPending ? (
                          <span className="inline-flex items-center gap-1 rounded-full bg-[#FDF3DC] px-2.5 py-0.5 text-[11.5px] font-semibold text-vyuh-amber">
                            <Clock className="h-3 w-3" />
                            <span>Pending review</span>
                          </span>
                        ) : isRejected ? (
                          <span className="inline-flex items-center gap-1 rounded-full bg-red-50 px-2.5 py-0.5 text-[11.5px] font-semibold text-vyuh-rejected">
                            <XCircle className="h-3 w-3" />
                            <span>Rejected</span>
                          </span>
                        ) : (
                          <span className="inline-flex items-center gap-1 rounded-full bg-[#E1F5EE] px-2.5 py-0.5 text-[11.5px] font-semibold text-vyuh-success">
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
