"use client";

import { useParams } from "next/navigation";
import React, { useCallback, useEffect, useState } from "react";
import { Clock, History, ShieldCheck } from "lucide-react";
import {
  apiFetch,
  CaseItem,
  CaseReplayResponse,
  EvidenceRecordItem,
  ObservationItem,
  TimelineEntryItem,
} from "@/lib/api";
import { EmptyState, ErrorState, LoadingState } from "@/components/StateViews";

function HighlightedSourceText({
  raw,
  spanStart,
  spanEnd,
}: {
  raw: string;
  spanStart?: number | null;
  spanEnd?: number | null;
}) {
  if (
    spanStart == null ||
    spanEnd == null ||
    spanStart < 0 ||
    spanEnd <= spanStart ||
    spanEnd > raw.length
  ) {
    return <span>{raw}</span>;
  }
  return (
    <span>
      {raw.slice(0, spanStart)}
      <mark className="rounded bg-[#FDF3DC] px-1 font-semibold text-vyuh-navy">
        {raw.slice(spanStart, spanEnd)}
      </mark>
      {raw.slice(spanEnd)}
    </span>
  );
}

export default function CaseDetailPage() {
  const params = useParams<{ id: string }>();
  const caseId = params.id;

  const [caseData, setCaseData] = useState<CaseItem | null>(null);
  const [evidence, setEvidence] = useState<EvidenceRecordItem[]>([]);
  const [observations, setObservations] = useState<ObservationItem[]>([]);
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
      const [c, ev, obs, tl] = await Promise.all([
        apiFetch<CaseItem>(`/api/v1/cases/${caseId}`),
        apiFetch<EvidenceRecordItem[]>(`/api/v1/cases/${caseId}/evidence`),
        apiFetch<ObservationItem[]>(`/api/v1/cases/${caseId}/observations`),
        apiFetch<TimelineEntryItem[]>(`/api/v1/cases/${caseId}/timeline`).catch(
          () => [] as TimelineEntryItem[]
        ),
      ]);
      setCaseData(c);
      setEvidence(ev);
      setObservations(obs);
      setTimeline(tl);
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

  const handleRunExtraction = async (evId: string) => {
    setActionError(null);
    try {
      await apiFetch(`/api/v1/evidence/${evId}/extract`, {
        method: "POST",
        body: JSON.stringify({ force_new_version: true }),
      });
      await load();
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Extraction failed");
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

  if (loading) return <LoadingState />;
  if (error) return <ErrorState message={error} onRetry={load} />;
  if (!caseData) {
    return <EmptyState title="Case Not Found" description="No case data returned." />;
  }

  return (
    <div className="space-y-6">
      <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <div className="flex items-start justify-between">
          <div>
            <span className="text-xs font-mono font-bold text-vyuh-teal">
              {caseData.case_number}
            </span>
            <h2 className="text-lg font-bold text-vyuh-navy">{caseData.title}</h2>
            <p className="mt-1 text-xs text-slate-600">{caseData.summary}</p>
          </div>
          <span className="rounded-full bg-vyuh-navy px-3 py-1 text-xs font-semibold text-white uppercase">
            {caseData.status}
          </span>
        </div>
        {actionError && (
          <div className="mt-3 rounded bg-red-50 border border-red-200 px-3 py-2 text-xs text-red-800">
            {actionError}
          </div>
        )}
      </div>

      {/* Ingest Evidence */}
      <form
        onSubmit={handleIngestEvidence}
        className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm space-y-3"
      >
        <h3 className="text-sm font-bold text-vyuh-navy">
          Ingest Immutable Evidence Record (T0 SHA-256 Sealed)
        </h3>
        <input
          required
          value={evTitle}
          onChange={(e) => setEvTitle(e.target.value)}
          placeholder="Evidence title (e.g. E-112: Complainant UPI Receipt)"
          className="w-full rounded-lg border border-slate-300 px-3 py-1.5 text-sm focus:border-vyuh-teal focus:outline-none"
        />
        <textarea
          required
          rows={3}
          value={evContent}
          onChange={(e) => setEvContent(e.target.value)}
          placeholder="Paste raw evidence text (English, Tamil, or Tanglish with VPAs/IFSCs/UTRs)..."
          className="w-full rounded-lg border border-slate-300 px-3 py-1.5 text-sm focus:border-vyuh-teal focus:outline-none"
        />
        <button
          type="submit"
          className="rounded-lg bg-vyuh-teal px-4 py-1.5 text-xs font-semibold text-white hover:bg-vyuh-tealHover"
        >
          Seal Evidence &amp; Enqueue Extraction
        </button>
      </form>

      {/* Evidence + Span-Highlighted Observations */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <div className="space-y-3">
          <h3 className="text-sm font-bold text-vyuh-navy">
            Original Evidence Records ({evidence.length})
          </h3>
          {evidence.length === 0 ? (
            <EmptyState title="No Evidence" description="No original evidence sealed yet." />
          ) : (
            evidence.map((ev) => (
              <div
                key={ev.id}
                className="rounded-xl border border-[#78A6DC] bg-[#EAF2FC]/50 p-4 shadow-sm space-y-2"
              >
                <div className="flex items-center justify-between gap-2">
                  <p className="text-sm font-bold text-vyuh-navy">{ev.title}</p>
                  <button
                    type="button"
                    onClick={() => handleRunExtraction(ev.id)}
                    className="rounded-md bg-vyuh-navy px-2.5 py-1 text-[11px] font-semibold text-white hover:bg-vyuh-navyHover"
                  >
                    Re-run Extraction
                  </button>
                </div>
                <p className="text-xs text-vyuh-navy bg-white rounded-lg border border-slate-200 p-2.5 leading-relaxed">
                  {selectedObs && selectedObs.evidence_record_id === ev.id ? (
                    <HighlightedSourceText
                      raw={ev.raw_content}
                      spanStart={selectedObs.span_start}
                      spanEnd={selectedObs.span_end}
                    />
                  ) : (
                    ev.raw_content
                  )}
                </p>
                <div className="flex items-center gap-1.5 text-[11px] font-mono text-vyuh-teal break-all">
                  <ShieldCheck className="h-3.5 w-3.5 shrink-0" />
                  <span>{ev.sha256_digest}</span>
                </div>
              </div>
            ))
          )}
        </div>

        <div className="space-y-3">
          <h3 className="text-sm font-bold text-vyuh-navy">
            Source-Linked Observations ({observations.length})
          </h3>
          {observations.length === 0 ? (
            <EmptyState
              title="No Derived Observations"
              description="Worker extraction will populate observations here."
            />
          ) : (
            observations.map((obs) => (
              <button
                key={obs.id}
                type="button"
                onClick={() => setSelectedObs(obs)}
                className={`w-full text-left rounded-xl border p-4 shadow-sm transition ${
                  selectedObs?.id === obs.id
                    ? "border-vyuh-teal bg-vyuh-tealPale"
                    : "border-slate-200 bg-white hover:border-vyuh-teal"
                }`}
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="text-[11px] font-bold uppercase text-vyuh-teal">
                    {obs.observation_category || "OBSERVED_IDENTIFIER"} ·{" "}
                    {obs.indicator_type || obs.observation_type}
                  </span>
                  <span className="rounded bg-slate-100 px-2 py-0.5 text-[10px] font-medium text-slate-600">
                    v{obs.extraction_version || 1} · {obs.language_code || "en"} ·{" "}
                    {obs.review_status || "pending_review"}
                  </span>
                </div>
                {obs.indicator_value && (
                  <p className="mt-1 font-mono text-xs font-bold text-vyuh-navy">
                    {obs.indicator_value}
                  </p>
                )}
                <p className="mt-1 text-xs text-slate-600">{obs.summary_text}</p>
                {obs.span_start != null && obs.span_end != null && (
                  <p className="mt-1 text-[10px] text-slate-400">
                    Span [{obs.span_start}, {obs.span_end}) · Click to highlight in source
                  </p>
                )}
              </button>
            ))
          )}
        </div>
      </div>

      {/* Temporal Timeline & Historical Replay */}
      <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <History className="h-4 w-4 text-vyuh-teal" />
            <h3 className="text-sm font-bold text-vyuh-navy">
              Temporal Timeline &amp; Historical Snapshot Replay
            </h3>
          </div>

          <form onSubmit={handleReplay} className="flex items-center gap-2">
            <input
              type="datetime-local"
              value={replayAsOf}
              onChange={(e) => setReplayAsOf(e.target.value)}
              className="rounded-lg border border-slate-300 px-2.5 py-1 text-xs focus:border-vyuh-teal focus:outline-none"
            />
            <button
              type="submit"
              className="rounded-lg bg-vyuh-navy px-3 py-1.5 text-xs font-semibold text-white hover:bg-vyuh-navyHover"
            >
              Replay As-Of
            </button>
          </form>
        </div>

        {replayData && (
          <div className="rounded-lg border border-[#D29B37]/40 bg-vyuh-amberPale p-3 text-xs text-vyuh-navy">
            <strong>Historical Snapshot ({new Date(replayData.as_of).toLocaleString()}):</strong>{" "}
            {replayData.evidence_count} evidence record(s),{" "}
            {replayData.observations.length} observation(s),{" "}
            {replayData.relationships.length} relationship(s),{" "}
            {replayData.review_decisions.length} review(s).
          </div>
        )}

        {timeline.length === 0 ? (
          <EmptyState
            title="No Timeline Events"
            description="Evidence events, observations, and review decisions will appear chronologically."
          />
        ) : (
          <div className="space-y-2">
            {timeline.map((item) => (
              <div
                key={item.id}
                className="flex flex-wrap items-start justify-between gap-2 rounded-lg border border-slate-100 bg-slate-50 px-3.5 py-2.5 text-xs"
              >
                <div>
                  <p className="font-semibold text-vyuh-navy">{item.title}</p>
                  <p className="text-slate-600">{item.details}</p>
                </div>
                <div className="text-right text-[11px] text-slate-500 flex items-center gap-1">
                  <Clock className="h-3 w-3" />
                  <span>
                    Obs: {new Date(item.valid_time).toLocaleString()} · Rec:{" "}
                    {new Date(item.system_time).toLocaleString()}
                  </span>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
