"use client";

import React, { useCallback, useEffect, useState } from "react";
import { apiFetch, EvidenceRecordItem } from "@/lib/api";
import { EmptyState, ErrorState, LoadingState } from "@/components/StateViews";

export default function EvidencePage() {
  const [records, setRecords] = useState<EvidenceRecordItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await apiFetch<EvidenceRecordItem[]>("/api/v1/evidence");
      setRecords(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load evidence");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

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
    <div className="space-y-6">
      <div>
        <h2 className="text-xl font-bold text-navy-900">Evidence Vault</h2>
        <p className="text-sm text-slate-600">
          Immutable T0-hashed original artifacts stored separately from derived observations.
        </p>
      </div>

      <div className="space-y-3">
        {records.map((rec) => (
          <div key={rec.id} className="rounded-lg border border-slate-200 bg-white p-5 shadow-sm">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-bold text-navy-900">{rec.title}</h3>
              <span className="rounded bg-teal-50 border border-teal-500/30 px-2.5 py-0.5 text-xs font-medium text-teal-600">
                {rec.evidence_type}
              </span>
            </div>
            <p className="mt-2 text-xs text-slate-700">{rec.raw_content}</p>
            <div className="mt-3 border-t border-slate-100 pt-2 text-[11px] text-slate-500 space-y-1">
              <p className="font-mono text-teal-600 break-all">
                {rec.hash_algorithm.toUpperCase()}: {rec.sha256_digest}
              </p>
              <p>
                BSA Sec 63 Part A: {rec.bsa_63_part_a_ready ? "Populated" : "Missing"} · Part B:{" "}
                {rec.bsa_63_part_b_signed_by_id ? "Signed by Forensic Expert" : "Awaiting Forensic Expert"}
              </p>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
