"use client";

import React, { useCallback, useEffect, useState } from "react";
import { apiFetch, ReviewDecisionItem } from "@/lib/api";
import { EmptyState, ErrorState, LoadingState } from "@/components/StateViews";

export default function ReviewPage() {
  const [reviews, setReviews] = useState<ReviewDecisionItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [rationales, setRationales] = useState<Record<string, string>>({});

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await apiFetch<ReviewDecisionItem[]>("/api/v1/reviews");
      setReviews(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load review queue");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const handleDecision = async (reviewId: string, decision: "approved" | "rejected") => {
    setActionError(null);
    const rationale = (rationales[reviewId] || "").trim() || "Verified in Phase 1 review queue.";
    try {
      await apiFetch(`/api/v1/reviews/${reviewId}/decide`, {
        method: "POST",
        body: JSON.stringify({ decision, rationale }),
      });
      await load();
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Failed to submit decision");
    }
  };

  if (loading) return <LoadingState />;
  if (error) return <ErrorState message={error} onRetry={load} />;
  if (reviews.length === 0) {
    return (
      <EmptyState
        title="Review Queue Empty"
        description="No pending or completed human review decisions for your accessible cases."
      />
    );
  }

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-xl font-bold text-navy-900">Human Review Queue</h2>
        <p className="text-sm text-slate-600">
          Mandatory officer and forensic expert verification gate. BSA Sec 63 Part B requires a Forensic Expert identity.
        </p>
      </div>

      {actionError && (
        <div className="rounded bg-red-50 border border-red-200 px-4 py-2 text-xs text-red-800">
          {actionError}
        </div>
      )}

      <div className="space-y-3">
        {reviews.map((rev) => (
          <div key={rev.id} className="rounded-lg border border-slate-200 bg-white p-5 shadow-sm">
            <div className="flex items-center justify-between">
              <div>
                <span className="text-xs font-semibold uppercase text-teal-600">
                  {rev.target_type}
                </span>
                <p className="font-mono text-xs text-slate-500">Target ID: {rev.target_id}</p>
              </div>
              <span
                className={`rounded-full px-3 py-1 text-xs font-semibold uppercase ${
                  rev.decision === "approved"
                    ? "bg-teal-50 text-teal-600 border border-teal-500/30"
                    : rev.decision === "rejected"
                    ? "bg-red-50 text-red-700 border border-red-200"
                    : "bg-navy-900 text-white"
                }`}
              >
                {rev.decision}
              </span>
            </div>

            {rev.decision === "pending" ? (
              <div className="mt-3 flex flex-col gap-2 sm:flex-row sm:items-center">
                <input
                  value={rationales[rev.id] || ""}
                  onChange={(e) =>
                    setRationales((prev) => ({ ...prev, [rev.id]: e.target.value }))
                  }
                  placeholder="Enter review rationale..."
                  className="flex-1 rounded border border-slate-300 px-3 py-1.5 text-xs focus:border-teal-600 focus:outline-none"
                />
                <div className="flex gap-2">
                  <button
                    onClick={() => handleDecision(rev.id, "approved")}
                    className="rounded bg-teal-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-teal-500"
                  >
                    Approve
                  </button>
                  <button
                    onClick={() => handleDecision(rev.id, "rejected")}
                    className="rounded bg-navy-900 px-3 py-1.5 text-xs font-semibold text-white hover:bg-navy-800"
                  >
                    Reject
                  </button>
                </div>
              </div>
            ) : (
              <p className="mt-2 text-xs text-slate-600">
                Rationale: {rev.rationale || "—"}
              </p>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}
