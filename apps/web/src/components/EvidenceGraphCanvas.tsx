"use client";

import React, { useEffect, useMemo, useState } from "react";
import Link from "next/link";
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
  Minus,
  Plus,
  Scan,
  Search,
  Share2,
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
  heightClass = "h-[400px]",
}: {
  graph: GraphResponse;
  onSelectNode?: (node: GraphNodeData) => void;
  heightClass?: string;
}) {
  const { fitView, zoomIn, zoomOut } = useReactFlow();
  const [searchOpen, setSearchOpen] = useState(false);
  const [searchQuery, setSearchQuery] = useState("");

  const { nodes, edges } = useMemo(() => {
    const filteredNodes = graph.nodes.filter((n) => {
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
        position: { x: 24, y: 24 + idx * 108 },
        data: { nodeData: n },
      });
    });

    evidences.forEach((n, idx) => {
      flowNodes.push({
        id: n.id,
        type: "evidenceNode",
        position: { x: 270, y: 52 + idx * 124 },
        data: { nodeData: n },
      });
    });

    refs.forEach((n, idx) => {
      flowNodes.push({
        id: n.id,
        type: "sharedRefNode",
        position: { x: 510, y: 110 + idx * 120 },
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
  }, [graph, searchQuery]);

  useEffect(() => {
    const id = setTimeout(() => {
      fitView({ padding: 0.18, duration: 200 });
    }, 60);
    return () => clearTimeout(id);
  }, [nodes.length, edges.length, fitView]);

  return (
    <div className="rounded-xl border border-vyuh-border bg-white shadow-sm overflow-hidden min-w-0">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-vyuh-border px-4 py-3">
        <div className="flex items-center gap-2">
          <Share2 className="h-4 w-4 text-vyuh-teal" />
          <h2 className="text-[15px] font-bold text-vyuh-text">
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
              className="w-28 rounded-md border border-vyuh-border px-2 py-1 text-xs focus:border-vyuh-teal focus:outline-none"
            />
          )}
          <button
            type="button"
            onClick={() => setSearchOpen((v) => !v)}
            title="Search nodes"
            className="rounded-md border border-vyuh-border bg-white p-1.5 text-vyuh-muted hover:bg-slate-50 hover:text-vyuh-text"
          >
            <Search className="h-3.5 w-3.5" />
          </button>
          <Link
            href="/graph"
            title="Open full intelligence graph"
            className="rounded-md border border-vyuh-border bg-white p-1.5 text-vyuh-muted hover:bg-slate-50 hover:text-vyuh-text"
          >
            <Maximize2 className="h-3.5 w-3.5" />
          </Link>
          <div className="inline-flex items-center rounded-md border border-vyuh-border bg-white overflow-hidden">
            <button
              type="button"
              onClick={() => zoomIn({ duration: 180 })}
              title="Zoom in"
              className="p-1.5 text-vyuh-muted hover:bg-slate-50 hover:text-vyuh-text border-r border-vyuh-border"
            >
              <Plus className="h-3.5 w-3.5" />
            </button>
            <button
              type="button"
              onClick={() => zoomOut({ duration: 180 })}
              title="Zoom out"
              className="p-1.5 text-vyuh-muted hover:bg-slate-50 hover:text-vyuh-text"
            >
              <Minus className="h-3.5 w-3.5" />
            </button>
          </div>
          <button
            type="button"
            onClick={() => fitView({ padding: 0.18, duration: 250 })}
            title="Fit graph to view"
            className="rounded-md border border-vyuh-border bg-white p-1.5 text-vyuh-muted hover:bg-slate-50 hover:text-vyuh-text"
          >
            <Scan className="h-3.5 w-3.5" />
          </button>
        </div>
      </div>

      <div className={`${heightClass} w-full vyuh-dot-grid min-w-0`}>
        <ReactFlow
          nodes={nodes}
          edges={edges}
          nodeTypes={NODE_TYPES}
          fitView
          minZoom={0.4}
          maxZoom={1.5}
          fitViewOptions={{ padding: 0.18 }}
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
