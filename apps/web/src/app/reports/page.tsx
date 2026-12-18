"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Download, FileCheck2, ShieldAlert } from "lucide-react";
import {
  apiFetch,
  CaseItem,
  EvidenceRecordItem,
  ReviewDecisionItem,
} from "@/lib/api";
import { EmptyState, ErrorState, LoadingState } from "@/components/StateViews";

export default function ReportsPage() {
  const [cases, setCases] = useState<CaseItem[]>([]);
  const [evidence, setEvidence] = useState<EvidenceRecordItem[]>([]);
  const [reviews, setReviews] = useState<ReviewDecisionItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [c, ev, rev] = await Promise.all([
        apiFetch<CaseItem[]>("/api/v1/cases"),
        apiFetch<EvidenceRecordItem[]>("/api/v1/evidence"),
        apiFetch<ReviewDecisionItem[]>("/api/v1/reviews"),
      ]);
      setCases(c);
      setEvidence(ev);
      setReviews(rev);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load report data");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const downloadCaseDossier = async (c: CaseItem) => {
    const dossier = await apiFetch<Record<string, unknown>>(
      `/api/v1/cases/${c.id}/report`
    );

    const blob = new Blob([JSON.stringify(dossier, null, 2)], {
      type: "application/json",
    });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${c.case_number}_approved_report.json`;
    a.click();
    URL.revokeObjectURL(url);
  };

  if (loading) return <LoadingState />;
  if (error) return <ErrorState message={error} onRetry={load} />;
  if (cases.length === 0) {
    return (
      <EmptyState
        title="No Reportable Cases"
        description="No accessible cases found for dossier export."
      />
    );
  }

  return (
    <div className="space-y-4">
      <div className="rounded-xl border border-[#D29B37]/40 bg-vyuh-amberPale px-4 py-3 flex items-center gap-3 text-xs text-vyuh-navy">
        <ShieldAlert className="h-4 w-4 text-vyuh-amberText shrink-0" />
        <span>
          BSA 2023 Section 63(4) Part B certificates must always be independently
          verified and signed by a qualified human forensic expert, never by an
          automated service.
        </span>
      </div>

      <div className="space-y-3">
        {cases.map((c) => {
          const evCount = evidence.filter((e) => e.case_id === c.id).length;
          const partBSigned = evidence.filter(
            (e) => e.case_id === c.id && e.bsa_63_part_b_signed_by_id
          ).length;

          return (
            <div
              key={c.id}
              className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm flex flex-wrap items-center justify-between gap-4"
            >
              <div className="space-y-1">
                <div className="flex items-center gap-2">
                  <FileCheck2 className="h-4 w-4 text-vyuh-teal" />
                  <span className="text-xs font-mono font-bold text-vyuh-teal">
                    {c.case_number}
                  </span>
                  <span className="text-sm font-bold text-vyuh-navy">
                    {c.title}
                  </span>
                </div>
                <p className="text-xs text-slate-600">
                  Sealed evidence records: <strong>{evCount}</strong> · Part B
                  forensic sign-offs: <strong>{partBSigned}</strong> · Unit:{" "}
                  {c.jurisdiction_unit}
                </p>
              </div>

              <button
                type="button"
                onClick={() => downloadCaseDossier(c)}
                className="inline-flex items-center gap-1.5 rounded-lg bg-vyuh-teal px-3.5 py-2 text-xs font-semibold text-white hover:bg-vyuh-tealHover"
              >
                <Download className="h-3.5 w-3.5" />
                <span>Export JSON Dossier</span>
              </button>
            </div>
          );
        })}
      </div>
    </div>
  );
}
