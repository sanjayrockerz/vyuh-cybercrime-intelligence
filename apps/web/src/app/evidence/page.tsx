"use client";

import Link from "next/link";
import React, { useCallback, useEffect, useState } from "react";
import { FileText, ShieldCheck } from "lucide-react";
import { apiFetch, EvidenceRecordItem, ObservationItem } from "@/lib/api";
import { EmptyState, ErrorState, LoadingState } from "@/components/StateViews";

export default function EvidencePage() {
  const [records, setRecords] = useState<EvidenceRecordItem[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [observations, setObservations] = useState<ObservationItem[]>([]);
  const [selectedSpanObs, setSelectedSpanObs] = useState<ObservationItem | null>(
    null
  );
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await apiFetch<EvidenceRecordItem[]>("/api/v1/evidence");
      setRecords(data);
      if (data.length > 0 && !selectedId) {
        setSelectedId(data[0].id);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load evidence");
    } finally {
      setLoading(false);
    }
  }, [selectedId]);

  useEffect(() => {
    load();
  }, [load]);

  const selectedRecord = records.find((r) => r.id === selectedId) || records[0] || null;

  useEffect(() => {
    if (!selectedRecord) return;
    apiFetch<ObservationItem[]>(
      `/api/v1/cases/${selectedRecord.case_id}/observations`
    )
      .then((obs) => {
        setObservations(
          obs.filter((o) => o.evidence_record_id === selectedRecord.id)
        );
        setSelectedSpanObs(null);
      })
      .catch(() => setObservations([]));
  }, [selectedRecord]);

  if (loading) return <LoadingState />;
  if (error) return <ErrorState message={error} onRetry={load} />;
  if (records.length === 0) {
    return (
      <EmptyState
        title="No Evidence Records"
        description="No immutable evidence records are accessible for your current identity."
      />
    );
  }

  return (
    <div className="grid grid-cols-1 gap-5 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.4fr)] items-start">
      <div className="space-y-2.5 min-w-0">
        {records.map((rec) => {
          const active = selectedRecord?.id === rec.id;
          return (
            <button
              key={rec.id}
              type="button"
              onClick={() => setSelectedId(rec.id)}
              className={`w-full text-left rounded-xl border p-4 shadow-sm transition ${
                active
                  ? "border-vyuh-teal bg-vyuh-tealPale"
                  : "border-vyuh-border bg-white hover:border-vyuh-teal"
              }`}
            >
              <div className="flex items-center justify-between gap-2">
                <span className="inline-flex items-center gap-1.5 text-xs font-bold text-vyuh-text">
                  <FileText className="h-4 w-4 text-vyuh-blue shrink-0" />
                  <span className="truncate">{rec.title}</span>
                </span>
                <span className="rounded bg-vyuh-bluePale px-2 py-0.5 text-[10.5px] font-semibold text-vyuh-blue shrink-0">
                  {rec.evidence_type}
                </span>
              </div>
              <p className="mt-1.5 text-[11px] text-vyuh-muted">
                Recorded: {new Date(rec.acquired_at).toLocaleString()} · BSA Part B:{" "}
                {rec.bsa_63_part_b_signed_by_id ? "Signed" : "Pending"}
              </p>
            </button>
          );
        })}
      </div>

      {selectedRecord && (
        <div className="rounded-xl border border-vyuh-border bg-white p-5 shadow-sm space-y-4 min-w-0">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-vyuh-border pb-3">
            <div>
              <span className="text-[11px] font-mono text-vyuh-muted">
                ID: {selectedRecord.id}
              </span>
              <h2 className="text-base font-bold text-vyuh-text">
                {selectedRecord.title}
              </h2>
            </div>
            <Link
              href={`/cases/${selectedRecord.case_id}`}
              className="rounded-lg bg-vyuh-teal px-3 py-1.5 text-xs font-semibold text-white hover:bg-vyuh-tealHover"
            >
              Open Case Dossier
            </Link>
          </div>

          <div>
            <p className="text-xs font-semibold text-vyuh-text mb-1">
              Original Source Record (Immutable)
            </p>
            <div className="rounded-lg border border-vyuh-blueBorder/60 bg-vyuh-bluePale/40 p-3.5 text-xs leading-relaxed text-vyuh-text">
              {selectedSpanObs &&
              selectedSpanObs.span_start != null &&
              selectedSpanObs.span_end != null &&
              selectedSpanObs.span_end <= selectedRecord.raw_content.length ? (
                <>
                  {selectedRecord.raw_content.slice(0, selectedSpanObs.span_start)}
                  <mark className="rounded bg-[#FDF3DC] px-1 font-semibold text-vyuh-text">
                    {selectedRecord.raw_content.slice(
                      selectedSpanObs.span_start,
                      selectedSpanObs.span_end
                    )}
                  </mark>
                  {selectedRecord.raw_content.slice(selectedSpanObs.span_end)}
                </>
              ) : (
                selectedRecord.raw_content
              )}
            </div>
          </div>

          <div className="rounded-lg border border-vyuh-border bg-slate-50 p-3 space-y-1 text-xs">
            <div className="flex items-center gap-1.5 font-semibold text-vyuh-teal">
              <ShieldCheck className="h-4 w-4" />
              <span>
                Integrity Hash ({selectedRecord.hash_algorithm.toUpperCase()})
              </span>
            </div>
            <p className="font-mono text-[11px] text-vyuh-muted break-all">
              {selectedRecord.sha256_digest}
            </p>
          </div>

          <div>
            <p className="text-xs font-semibold text-vyuh-text mb-2">
              Derived Observations ({observations.length})
            </p>
            {observations.length === 0 ? (
              <EmptyState
                title="No Derived Observations"
                description="Run extraction in the case workspace to inspect source spans."
              />
            ) : (
              <div className="space-y-2">
                {observations.map((obs) => (
                  <button
                    key={obs.id}
                    type="button"
                    onClick={() => setSelectedSpanObs(obs)}
                    className={`w-full text-left rounded-lg border p-3 text-xs transition ${
                      selectedSpanObs?.id === obs.id
                        ? "border-vyuh-teal bg-vyuh-tealPale"
                        : "border-vyuh-border bg-white hover:border-vyuh-teal"
                    }`}
                  >
                    <div className="flex justify-between gap-2">
                      <span className="font-bold text-vyuh-teal uppercase">
                        {obs.observation_category || "OBSERVED_IDENTIFIER"} ·{" "}
                        {obs.indicator_type || obs.observation_type}
                      </span>
                      <span className="text-[10.5px] text-vyuh-muted">
                        v{obs.extraction_version || 1} · {obs.language_code || "en"}
                      </span>
                    </div>
                    <p className="mt-1 text-vyuh-text">{obs.summary_text}</p>
                  </button>
                ))}
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
