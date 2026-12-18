"use client";

import React, { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import {
  apiFetch,
  EvidenceRecordItem,
  GraphNodeData,
  GraphResponse,
} from "@/lib/api";
import { EmptyState, ErrorState, LoadingState } from "@/components/StateViews";
import { EvidenceGraphCanvas } from "@/components/EvidenceGraphCanvas";
import { EvidencePreviewModal } from "@/components/EvidencePreviewModal";

export default function GraphPage() {
  const router = useRouter();
  const [graph, setGraph] = useState<GraphResponse | null>(null);
  const [evidenceList, setEvidenceList] = useState<EvidenceRecordItem[]>([]);
  const [selectedNode, setSelectedNode] = useState<GraphNodeData | null>(null);
  const [previewRecord, setPreviewRecord] = useState<EvidenceRecordItem | null>(
    null
  );
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [g, ev] = await Promise.all([
        apiFetch<GraphResponse>("/api/v1/graph"),
        apiFetch<EvidenceRecordItem[]>("/api/v1/evidence"),
      ]);
      setGraph(g);
      setEvidenceList(ev);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load graph");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const handleSelectNode = (node: GraphNodeData) => {
    setSelectedNode(node);
    if (node.evidence_id) {
      const found = evidenceList.find((e) => e.id === node.evidence_id);
      if (found) setPreviewRecord(found);
    }
  };

  if (loading) return <LoadingState />;
  if (error) return <ErrorState message={error} onRetry={load} />;
  if (!graph || graph.nodes.length === 0) {
    return (
      <EmptyState
        title="No Graph Entities"
        description="No cases or evidence relationships are available for your current identity."
      />
    );
  }

  return (
    <div className="space-y-4">
      <EvidenceGraphCanvas
        graph={graph}
        onSelectNode={handleSelectNode}
        heightClass="h-[520px]"
      />

      {selectedNode && (
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm flex flex-wrap items-center justify-between gap-3">
          <div>
            <span className="text-[11px] font-semibold uppercase tracking-wider text-vyuh-teal">
              Selected {selectedNode.subtitle}
            </span>
            <h3 className="text-sm font-bold text-vyuh-navy">
              {selectedNode.code} — {selectedNode.description}
            </h3>
          </div>
          {selectedNode.case_id && (
            <button
              type="button"
              onClick={() => router.push(`/cases/${selectedNode.case_id}`)}
              className="rounded-lg bg-vyuh-teal px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-vyuh-tealHover"
            >
              Open case dossier
            </button>
          )}
        </div>
      )}

      <EvidencePreviewModal
        record={previewRecord}
        onClose={() => setPreviewRecord(null)}
      />
    </div>
  );
}
