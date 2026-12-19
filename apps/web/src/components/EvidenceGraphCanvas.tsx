"use client";

import React, { useMemo, useState } from "react";
import {
  Background,
  BackgroundVariant,
  Edge,
  Handle,
  Node,
  NodeProps,
  Position,
  ReactFlow,
  ReactFlowProvider,
  useReactFlow,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import {
  FileText,
  Folder,
  Link2,
  Maximize2,
  Search,
  Share2,
  SlidersHorizontal,
} from "lucide-react";
import { GraphNodeData, GraphResponse } from "@/lib/api";

type CustomNodePayload = {
  nodeData: GraphNodeData;
};

function CaseGraphNode({ data }: NodeProps<Node<CustomNodePayload>>) {
  const d = data.nodeData;
  return (
    <div className="w-[186px] rounded-xl border border-[#48A19D] bg-[#EEF7F7] px-3.5 py-2.5 shadow-sm transition hover:shadow-md cursor-pointer">
      <div className="flex items-start gap-2">
        <Folder className="h-5 w-5 text-[#175B5E] shrink-0 mt-0.5 stroke-[1.75]" />
        <div className="min-w-0">
          <p className="text-[13.5px] font-bold text-vyuh-navy leading-tight">
            {d.code}
          </p>
          <p className="text-[11px] text-slate-600 leading-tight mt-0.5">
            {d.subtitle}
          </p>
        </div>
      </div>
      <p className="mt-1.5 text-[11.5px] text-vyuh-navy leading-snug line-clamp-2">
        {d.description}
      </p>
      <Handle
        type="source"
        position={Position.Right}
        className="!h-2.5 !w-2.5 !bg-vyuh-teal !border-2 !border-white"
      />
    </div>
  );
}

function EvidenceGraphNode({ data }: NodeProps<Node<CustomNodePayload>>) {
  const d = data.nodeData;
  return (
    <div className="w-[178px] rounded-xl border border-[#78A6DC] bg-[#EAF2FC] px-3.5 py-2.5 shadow-sm transition hover:shadow-md cursor-pointer">
      <Handle
        type="target"
        position={Position.Left}
        className="!h-2.5 !w-2.5 !bg-vyuh-teal !border-2 !border-white"
      />
      <div className="flex items-start gap-2">
        <FileText className="h-5 w-5 text-[#224B7A] shrink-0 mt-0.5 stroke-[1.75]" />
        <div className="min-w-0">
          <p className="text-[13.5px] font-bold text-vyuh-navy leading-tight">
            {d.code}
          </p>
          <p className="text-[11px] text-slate-600 leading-tight mt-0.5">
            {d.subtitle}
          </p>
        </div>
      </div>
      <p className="mt-1.5 text-[11.5px] text-vyuh-navy leading-snug line-clamp-2">
        {d.description}
      </p>
      <Handle
        type="source"
        position={Position.Right}
        className="!h-2.5 !w-2.5 !bg-vyuh-teal !border-2 !border-white"
      />
    </div>
  );
}

function SharedRefGraphNode({ data }: NodeProps<Node<CustomNodePayload>>) {
  const d = data.nodeData;
  return (
    <div className="w-[176px] rounded-xl border border-[#D29B37] bg-[#FDF6E7] px-3.5 py-2.5 shadow-sm transition hover:shadow-md cursor-pointer">
      <Handle
        type="target"
        position={Position.Left}
        className="!h-2.5 !w-2.5 !bg-[#7B8322] !border-2 !border-white"
      />
      <div className="flex items-start gap-2">
        <Link2 className="h-5 w-5 text-[#9E6311] shrink-0 mt-0.5 stroke-[1.75]" />
        <div className="min-w-0">
          <p className="text-[13.5px] font-bold text-vyuh-navy leading-tight">
            {d.code}
          </p>
          <p className="text-[11px] text-[#7D561C] leading-tight mt-0.5">
            {d.subtitle}
          </p>
        </div>
      </div>
      <p className="mt-1.5 text-[11.5px] text-vyuh-navy leading-snug line-clamp-2">
        {d.description}
      </p>
    </div>
  );
}

const NODE_TYPES = {
  caseNode: CaseGraphNode,
  evidenceNode: EvidenceGraphNode,
  sharedRefNode: SharedRefGraphNode,
};

function GraphInner({
  graph,
  onSelectNode,
  heightClass = "h-[340px]",
}: {
  graph: GraphResponse;
  onSelectNode?: (node: GraphNodeData) => void;
  heightClass?: string;
}) {
  const { fitView, zoomIn } = useReactFlow();
  const [filterType, setFilterType] = useState<string>("all");
  const [searchOpen, setSearchOpen] = useState(false);
  const [searchQuery, setSearchQuery] = useState("");

  const { nodes, edges } = useMemo(() => {
    const filteredNodes = graph.nodes.filter((n) => {
      if (filterType !== "all" && n.node_type !== filterType) return false;
      if (
        searchQuery.trim() &&
        !`${n.code} ${n.description}`.toLowerCase().includes(searchQuery.toLowerCase())
      ) {
        return false;
      }
      return true;
    });

    const cases = filteredNodes.filter((n) => n.node_type === "case");
    const evidences = filteredNodes.filter((n) => n.node_type === "evidence");
    const refs = filteredNodes.filter((n) => n.node_type === "shared_ref");

    const flowNodes: Node<CustomNodePayload>[] = [];

    cases.forEach((n, idx) => {
      flowNodes.push({
        id: n.id,
        type: "caseNode",
        position: { x: 24, y: 20 + idx * 105 },
        data: { nodeData: n },
      });
    });

    evidences.forEach((n, idx) => {
      flowNodes.push({
        id: n.id,
        type: "evidenceNode",
        position: { x: 280, y: 55 + idx * 125 },
        data: { nodeData: n },
      });
    });

    refs.forEach((n, idx) => {
      flowNodes.push({
        id: n.id,
        type: "sharedRefNode",
        position: { x: 530, y: 115 + idx * 120 },
        data: { nodeData: n },
      });
    });

    const visibleIds = new Set(flowNodes.map((n) => n.id));
    const flowEdges: Edge[] = graph.edges
      .filter((e) => visibleIds.has(e.source) && visibleIds.has(e.target))
      .map((e) => ({
        id: e.id,
        source: e.source,
        target: e.target,
        type: "default",
        style: {
          stroke: e.label === "shared_reference" ? "#5C6F23" : "#1D7F82",
          strokeWidth: 1.6,
        },
      }));

    return { nodes: flowNodes, edges: flowEdges };
  }, [graph, filterType, searchQuery]);

  return (
    <div className="rounded-xl border border-slate-200 bg-white shadow-sm overflow-hidden">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 px-4 py-3">
        <div className="flex items-center gap-2">
          <Share2 className="h-4 w-4 text-vyuh-teal" />
          <h2 className="text-[15px] font-bold text-vyuh-navy">
            Evidence relationship graph
          </h2>
        </div>

        <div className="flex items-center gap-1.5">
          {searchOpen && (
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Filter node..."
              className="w-32 rounded-md border border-slate-300 px-2 py-1 text-xs focus:border-vyuh-teal focus:outline-none"
            />
          )}
          <button
            type="button"
            onClick={() => setSearchOpen((v) => !v)}
            title="Search / filter nodes"
            className="rounded-md border border-slate-200 bg-white p-1.5 text-slate-600 hover:bg-slate-50 hover:text-vyuh-navy"
          >
            <Search className="h-3.5 w-3.5" />
          </button>
          <button
            type="button"
            onClick={() => {
              zoomIn({ duration: 200 });
              setTimeout(() => fitView({ padding: 0.16, duration: 250 }), 220);
            }}
            title="Fit graph to view"
            className="rounded-md border border-slate-200 bg-white p-1.5 text-slate-600 hover:bg-slate-50 hover:text-vyuh-navy"
          >
            <Maximize2 className="h-3.5 w-3.5" />
          </button>
          <button
            type="button"
            onClick={() =>
              setFilterType((prev) =>
                prev === "all"
                  ? "case"
                  : prev === "case"
                  ? "evidence"
                  : prev === "evidence"
                  ? "shared_ref"
                  : "all"
              )
            }
            title={`Filter: ${filterType}`}
            className={`inline-flex items-center gap-1 rounded-md border px-2 py-1.5 text-xs font-medium ${
              filterType !== "all"
                ? "border-vyuh-teal bg-vyuh-tealPale text-vyuh-teal"
                : "border-slate-200 bg-white text-slate-600 hover:bg-slate-50"
            }`}
          >
            <SlidersHorizontal className="h-3.5 w-3.5" />
            {filterType !== "all" && (
              <span className="capitalize">{filterType.replace("_", " ")}</span>
            )}
          </button>
        </div>
      </div>

      <div className={`${heightClass} w-full vyuh-dot-grid`}>
        <ReactFlow
          nodes={nodes}
          edges={edges}
          nodeTypes={NODE_TYPES}
          fitView
          fitViewOptions={{ padding: 0.14 }}
          proOptions={{ hideAttribution: true }}
          onNodeClick={(_evt, node) => {
            if (onSelectNode && node.data?.nodeData) {
              onSelectNode(node.data.nodeData);
            }
          }}
        >
          <Background
            variant={BackgroundVariant.Dots}
            gap={16}
            size={1}
            color="#CBD5E1"
          />
        </ReactFlow>
      </div>
    </div>
  );
}

export function EvidenceGraphCanvas(props: {
  graph: GraphResponse;
  onSelectNode?: (node: GraphNodeData) => void;
  heightClass?: string;
}) {
  return (
    <ReactFlowProvider>
      <GraphInner {...props} />
    </ReactFlowProvider>
  );
}
