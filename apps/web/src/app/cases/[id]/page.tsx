"use client";

import { useParams } from "next/navigation";
import React, { useCallback, useEffect, useState } from "react";
import { Clock, Download, History, ShieldCheck } from "lucide-react";
import {
  apiFetch,
  CaseItem,
  CaseReplayResponse,
  ContradictionItem,
  EvidenceGapItem,
  EvidenceRecordItem,
  HypothesisDetailItem,
  ObservationItem,
  TimelineEntryItem,
} from "@/lib/api";
import { EmptyState, ErrorState, LoadingState } from "@/components/StateViews";

type CaseTab = "evidence" | "findings" | "timeline" | "reports";

export default function CaseDetailPage() {
  const params = useParams<{ id: string }>();
  const caseId = params.id;

  const [tab, setTab] = useState<CaseTab>("evidence");
  const [caseData, setCaseData] = useState<CaseItem | null>(null);
  const [evidence, setEvidence] = useState<EvidenceRecordItem[]>([]);
  const [observations, setObservations] = useState<ObservationItem[]>([]);
  const [hypotheses, setHypotheses] = useState<HypothesisDetailItem[]>([]);
  const [contradictions, setContradictions] = useState<ContradictionItem[]>([]);
  const [gaps, setGaps] = useState<EvidenceGapItem[]>([]);
  const [timeline, setTimeline] = useState<TimelineEntryItem[]>([]);
  const [selectedObs, setSelectedObs] = useState<ObservationItem | null>(null);
  const [replayAsOf, setReplayAsOf] = useState("");
  const [replayData, setReplayData] = useState<CaseReplayResponse | null>(null);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  const [evTitle, setEvTitle] = useState("");
  const [evContent, setEvContent] = useState("");

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [c, ev, obs, tl, hyps, contr, gs] = await Promise.all([
        apiFetch<CaseItem>(`/api/v1/cases/${caseId}`),
        apiFetch<EvidenceRecordItem[]>(`/api/v1/cases/${caseId}/evidence`),
        apiFetch<ObservationItem[]>(`/api/v1/cases/${caseId}/observations`),
        apiFetch<TimelineEntryItem[]>(`/api/v1/cases/${caseId}/timeline`).catch(
          () => [] as TimelineEntryItem[]
        ),
        apiFetch<HypothesisDetailItem[]>(`/api/v1/cases/${caseId}/hypotheses`).catch(
          () => [] as HypothesisDetailItem[]
        ),
        apiFetch<ContradictionItem[]>(`/api/v1/cases/${caseId}/contradictions`).catch(
          () => [] as ContradictionItem[]
        ),
        apiFetch<EvidenceGapItem[]>(`/api/v1/cases/${caseId}/gaps`).catch(
          () => [] as EvidenceGapItem[]
        ),
      ]);
      setCaseData(c);
      setEvidence(ev);
      setObservations(obs);
      setTimeline(tl);
      setHypotheses(hyps);
      setContradictions(contr);
      setGaps(gs);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load case");
    } finally {
      setLoading(false);
    }
  }, [caseId]);

  useEffect(() => {
    load();
  }, [load]);

  const handleIngestEvidence = async (e: React.FormEvent) => {
    e.preventDefault();
    setActionError(null);
    try {
      await apiFetch(`/api/v1/cases/${caseId}/evidence`, {
        method: "POST",
        body: JSON.stringify({
          evidence_type: "chat_export",
          title: evTitle,
          raw_content: evContent,
          device_particulars: { source: "VYUH Web UI" },
        }),
      });
      setEvTitle("");
      setEvContent("");
      await load();
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Failed to ingest evidence");
    }
  };

  const handleReplay = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!replayAsOf) return;
    setActionError(null);
    try {
      const iso = new Date(replayAsOf).toISOString();
      const res = await apiFetch<CaseReplayResponse>(
        `/api/v1/cases/${caseId}/replay?as_of=${encodeURIComponent(iso)}`
      );
      setReplayData(res);
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Replay failed");
    }
  };

  const exportReport = async () => {
    if (!caseData) return;
    const dossier = await apiFetch<Record<string, unknown>>(
      `/api/v1/cases/${caseData.id}/report`
    );
    const blob = new Blob([JSON.stringify(dossier, null, 2)], {
      type: "application/json",
    });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${caseData.case_number}_approved_report.json`;
    a.click();
    URL.revokeObjectURL(url);
  };

  if (loading) return <LoadingState />;
  if (error) return <ErrorState message={error} onRetry={load} />;
  if (!caseData) {
    return <EmptyState title="Case Not Found" description="No case data returned." />;
  }

  const tabs: Array<{ id: CaseTab; label: string }> = [
    { id: "evidence", label: `Evidence & Observations (${evidence.length})` },
    { id: "findings", label: `Findings & Gaps (${hypotheses.length + gaps.length})` },
    { id: "timeline", label: `Temporal Timeline (${timeline.length})` },
    { id: "reports", label: "Report Export" },
  ];

  return (
    <div className="space-y-5 min-w-0">
      <div className="rounded-xl border border-vyuh-border bg-white p-5 shadow-sm">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <span className="text-xs font-mono font-bold text-vyuh-teal">
              {caseData.case_number}
            </span>
            <h2 className="text-lg font-bold text-vyuh-text">{caseData.title}</h2>
            <p className="mt-1 text-xs text-vyuh-muted">{caseData.summary}</p>
          </div>
          <span className="rounded-full bg-vyuh-navy px-3 py-1 text-xs font-semibold text-white uppercase">
            {caseData.status}
          </span>
        </div>

        <div className="mt-4 flex flex-wrap gap-2 border-t border-vyuh-border pt-3">
          {tabs.map((t) => (
            <button
              key={t.id}
              type="button"
              onClick={() => setTab(t.id)}
              className={`rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
                tab === t.id
                  ? "bg-vyuh-teal text-white"
                  : "bg-slate-100 text-vyuh-text hover:bg-slate-200"
              }`}
            >
              {t.label}
            </button>
          ))}
        </div>

        {actionError && (
          <div className="mt-3 rounded bg-red-50 border border-red-200 px-3 py-2 text-xs text-vyuh-rejected">
            {actionError}
          </div>
        )}
      </div>

      {tab === "evidence" && (
        <div className="space-y-5">
          <form
            onSubmit={handleIngestEvidence}
            className="rounded-xl border border-vyuh-border bg-white p-5 shadow-sm space-y-3"
          >
            <h3 className="text-sm font-bold text-vyuh-text">
              Ingest Immutable Evidence Record (T0 SHA-256 Sealed)
            </h3>
            <input
              required
              value={evTitle}
              onChange={(e) => setEvTitle(e.target.value)}
              placeholder="Evidence title"
              className="w-full rounded-lg border border-vyuh-border px-3 py-1.5 text-sm focus:border-vyuh-teal focus:outline-none"
            />
            <textarea
              required
              rows={3}
              value={evContent}
              onChange={(e) => setEvContent(e.target.value)}
              placeholder="Paste raw evidence text (English, Tamil, or Tanglish)..."
              className="w-full rounded-lg border border-vyuh-border px-3 py-1.5 text-sm focus:border-vyuh-teal focus:outline-none"
            />
            <button
              type="submit"
              className="rounded-lg bg-vyuh-teal px-4 py-1.5 text-xs font-semibold text-white hover:bg-vyuh-tealHover"
            >
              Seal Evidence &amp; Enqueue Extraction
            </button>
          </form>

          <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
            <div className="space-y-3">
              {evidence.map((ev) => (
                <div
                  key={ev.id}
                  className="rounded-xl border border-vyuh-blueBorder bg-vyuh-bluePale/40 p-4 shadow-sm space-y-2"
                >
                  <div className="flex items-center justify-between gap-2">
                    <p className="text-sm font-bold text-vyuh-text">{ev.title}</p>
                    <button
                      type="button"
                      onClick={async () => {
                        await apiFetch(`/api/v1/evidence/${ev.id}/extract`, {
                          method: "POST",
                          body: JSON.stringify({ force_new_version: true }),
                        });
                        await load();
                      }}
                      className="rounded-md bg-vyuh-navy px-2.5 py-1 text-[11px] font-semibold text-white"
                    >
                      Re-extract
                    </button>
                  </div>
                  <p className="text-xs text-vyuh-text bg-white rounded-lg border border-vyuh-border p-2.5">
                    {selectedObs &&
                    selectedObs.evidence_record_id === ev.id &&
                    selectedObs.span_start != null &&
                    selectedObs.span_end != null ? (
                      <>
                        {ev.raw_content.slice(0, selectedObs.span_start)}
                        <mark className="rounded bg-[#FDF3DC] px-1 font-semibold">
                          {ev.raw_content.slice(
                            selectedObs.span_start,
                            selectedObs.span_end
                          )}
                        </mark>
                        {ev.raw_content.slice(selectedObs.span_end)}
                      </>
                    ) : (
                      ev.raw_content
                    )}
                  </p>
                  <div className="flex items-center gap-1.5 text-[11px] font-mono text-vyuh-teal break-all">
                    <ShieldCheck className="h-3.5 w-3.5 shrink-0" />
                    <span>{ev.sha256_digest}</span>
                  </div>
                </div>
              ))}
            </div>

            <div className="space-y-3">
              {observations.map((obs) => (
                <button
                  key={obs.id}
                  type="button"
                  onClick={() => setSelectedObs(obs)}
                  className={`w-full text-left rounded-xl border p-4 shadow-sm transition ${
                    selectedObs?.id === obs.id
                      ? "border-vyuh-teal bg-vyuh-tealPale"
                      : "border-vyuh-border bg-white hover:border-vyuh-teal"
                  }`}
                >
                  <div className="flex justify-between gap-2 text-[11px]">
                    <span className="font-bold uppercase text-vyuh-teal">
                      {obs.observation_category || "OBSERVED_IDENTIFIER"} ·{" "}
                      {obs.indicator_type || obs.observation_type}
                    </span>
                    <span className="text-vyuh-muted">
                      v{obs.extraction_version || 1} · {obs.language_code || "en"}
                    </span>
                  </div>
                  <p className="mt-1 text-xs text-vyuh-text">{obs.summary_text}</p>
                </button>
              ))}
            </div>
          </div>
        </div>
      )}

      {tab === "findings" && (
        <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
          <div className="space-y-3">
            <h3 className="text-sm font-bold text-vyuh-text">
              Proposed Hypotheses ({hypotheses.length})
            </h3>
            {hypotheses.length === 0 ? (
              <EmptyState title="No Hypotheses" description="No proposed findings for this case." />
            ) : (
              hypotheses.map((h) => (
                <div
                  key={h.id}
                  className="rounded-xl border border-vyuh-border bg-white p-4 shadow-sm space-y-2"
                >
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-bold text-vyuh-text">
                      {h.title || h.subject_identifier}
                    </span>
                    <span className="rounded-full bg-vyuh-amberPale px-2.5 py-0.5 text-[11px] font-semibold text-vyuh-amber">
                      {h.review_status} (v{h.version})
                    </span>
                  </div>
                  <p className="text-xs text-vyuh-muted">
                    {h.proposed_explanation || h.rationale}
                  </p>
                </div>
              ))
            )}
          </div>

          <div className="space-y-3">
            <h3 className="text-sm font-bold text-vyuh-text">
              Contradictions ({contradictions.length}) &amp; Gaps ({gaps.length})
            </h3>
            {contradictions.map((c) => (
              <div
                key={c.id}
                className="rounded-xl border border-vyuh-border bg-white p-4 shadow-sm text-xs space-y-1.5"
              >
                <span className="font-bold text-vyuh-amber uppercase">
                  Contradiction · {c.disposition}
                </span>
                <p className="text-vyuh-text">{c.explanation}</p>
              </div>
            ))}
            {gaps.map((g) => (
              <div
                key={g.id}
                className="rounded-xl border border-vyuh-amberBorder/50 bg-vyuh-amberPale p-4 text-xs space-y-1"
              >
                <span className="font-bold text-vyuh-amber uppercase">
                  Gap ({g.gap_type}) · {g.review_status}
                </span>
                <p className="text-vyuh-text">{g.reason}</p>
              </div>
            ))}
          </div>
        </div>
      )}

      {tab === "timeline" && (
        <div className="rounded-xl border border-vyuh-border bg-white p-5 shadow-sm space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2">
              <History className="h-4 w-4 text-vyuh-teal" />
              <h3 className="text-sm font-bold text-vyuh-text">
                Temporal Timeline &amp; Historical Replay
              </h3>
            </div>
            <form onSubmit={handleReplay} className="flex items-center gap-2">
              <input
                type="datetime-local"
                value={replayAsOf}
                onChange={(e) => setReplayAsOf(e.target.value)}
                className="rounded-lg border border-vyuh-border px-2.5 py-1 text-xs"
              />
              <button
                type="submit"
                className="rounded-lg bg-vyuh-navy px-3 py-1.5 text-xs font-semibold text-white"
              >
                Replay As-Of
              </button>
            </form>
          </div>

          {replayData && (
            <div className="rounded-lg border border-vyuh-amberBorder/50 bg-vyuh-amberPale p-3 text-xs">
              <strong>Snapshot ({new Date(replayData.as_of).toLocaleString()}):</strong>{" "}
              {replayData.evidence_count} evidence, {replayData.observations.length}{" "}
              observations, {replayData.relationships.length} relationships.
            </div>
          )}

          <div className="space-y-2">
            {timeline.map((item) => (
              <div
                key={item.id}
                className="flex flex-wrap items-start justify-between gap-2 rounded-lg border border-slate-100 bg-slate-50 px-3.5 py-2.5 text-xs"
              >
                <div>
                  <p className="font-semibold text-vyuh-text">{item.title}</p>
                  <p className="text-vyuh-muted">{item.details}</p>
                </div>
                <div className="text-[11px] text-vyuh-muted flex items-center gap-1">
                  <Clock className="h-3 w-3" />
                  <span>Rec: {new Date(item.system_time).toLocaleString()}</span>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {tab === "reports" && (
        <div className="rounded-xl border border-vyuh-border bg-white p-5 shadow-sm flex flex-wrap items-center justify-between gap-3">
          <div>
            <h3 className="text-sm font-bold text-vyuh-text">
              Approved Findings &amp; Integrity Manifest Export
            </h3>
            <p className="text-xs text-vyuh-muted">
              Includes only approved findings, evidence SHA-256 hashes, and review history.
            </p>
          </div>
          <button
            type="button"
            onClick={exportReport}
            className="inline-flex items-center gap-1.5 rounded-lg bg-vyuh-teal px-4 py-2 text-xs font-semibold text-white hover:bg-vyuh-tealHover"
          >
            <Download className="h-4 w-4" />
            <span>Export Approved Report</span>
          </button>
        </div>
      )}
    </div>
  );
}
