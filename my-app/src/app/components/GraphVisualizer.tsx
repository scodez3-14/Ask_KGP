"use client";

import React, { useMemo, useState } from "react";
import { ExternalLink, ZoomIn, ZoomOut, RotateCcw, Network } from "lucide-react";
import type { PathResult, ThoughtGraph, ThoughtNode } from "@/types/chat";

interface GraphVisualizerProps {
  graph: ThoughtGraph;
  paths?: PathResult[];
}

const PAGE_ACCENTS = [
  "#f59e0b", // amber
  "#38bdf8", // sky
  "#10b981", // emerald
  "#fb7185", // rose
  "#a78bfa", // violet
  "#94a3b8", // slate
];

export function GraphVisualizer({ graph, paths = [] }: GraphVisualizerProps) {
  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(null);
  const [activePathFilter, setActivePathFilter] = useState<string>("all");
  const [zoom, setZoom] = useState<number>(1);

  const nodes = useMemo(() => graph?.nodes || [], [graph?.nodes]);
  const edges = useMemo(() => graph?.edges || [], [graph?.edges]);

  const verifiedNodeIds = useMemo(() => {
    const ids = new Set<string>();
    for (const p of graph?.paths || []) {
      if (p.status === "verified") {
        for (const nid of (p as unknown as { node_ids?: string[] }).node_ids || []) {
          ids.add(nid);
        }
      }
    }
    return ids;
  }, [graph]);

  const highlightedNodeIds = useMemo(() => {
    if (activePathFilter === "all") return null;
    const graphPath = (graph?.paths || []).find((p) => p.path_id === activePathFilter);
    const ids = new Set<string>((graphPath as unknown as { node_ids?: string[] })?.node_ids || []);
    if (ids.size === 0) {
      const uiPath = paths.find((p) => p.path_id === activePathFilter);
      if (uiPath) {
        for (const n of nodes) {
          if (uiPath.cited_chunks.includes(n.chunk_index)) {
            ids.add(n.id);
          }
        }
      }
    }
    return ids;
  }, [activePathFilter, graph, paths, nodes]);

  const layout = useMemo(() => {
    const pages: string[] = [];
    const byPage: Record<string, ThoughtNode[]> = {};
    for (const n of nodes) {
      if (!byPage[n.source_page]) {
        byPage[n.source_page] = [];
        pages.push(n.source_page);
      }
      byPage[n.source_page].push(n);
    }

    const colWidth = 236;
    const rowHeight = 86;
    const padX = 24;
    const padY = 56;
    const maxRows = Math.max(1, ...pages.map((p) => byPage[p].length));

    const positions: Record<string, { x: number; y: number; color: string }> = {};
    const pageHeaders: { page: string; x: number; color: string }[] = [];

    pages.forEach((page, colIdx) => {
      const color = PAGE_ACCENTS[colIdx % PAGE_ACCENTS.length];
      const cx = padX + colIdx * colWidth + 98;
      pageHeaders.push({ page, x: cx, color });
      byPage[page].forEach((node, rowIdx) => {
        positions[node.id] = {
          x: cx,
          y: padY + rowIdx * rowHeight + 28,
          color,
        };
      });
    });

    const width = Math.max(540, padX * 2 + pages.length * colWidth);
    const height = Math.max(260, padY + maxRows * rowHeight + 28);
    return { positions, pageHeaders, width, height };
  }, [nodes]);

  const selectedNode = useMemo(
    () => nodes.find((n) => n.id === selectedNodeId) || nodes[0] || null,
    [nodes, selectedNodeId]
  );

  if (!nodes.length) return null;

  const crossCount = edges.filter(
    (e) => e.relation === "hyperlinks" || e.relation === "cross-references"
  ).length;

  return (
    <div className="space-y-3">
      {/* Toolbar */}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-1.5">
          <button
            onClick={() => setActivePathFilter("all")}
            className={`px-2.5 py-1 rounded-md text-[11px] font-mono border transition-colors cursor-pointer ${
              activePathFilter === "all"
                ? "bg-amber-500/15 text-amber-300 border-amber-500/35"
                : "bg-white/[0.03] text-zinc-400 border-white/[0.08] hover:text-zinc-200"
            }`}
          >
            All ({nodes.length} nodes · {crossCount} cross-links)
          </button>
          {paths.map((p) => (
            <button
              key={p.path_id}
              onClick={() => setActivePathFilter(p.path_id)}
              className={`px-2.5 py-1 rounded-md text-[11px] font-mono border transition-colors cursor-pointer ${
                activePathFilter === p.path_id
                  ? p.status === "verified"
                    ? "bg-emerald-500/15 text-emerald-300 border-emerald-500/35"
                    : "bg-red-500/15 text-red-300 border-red-500/35"
                  : "bg-white/[0.03] text-zinc-400 border-white/[0.08] hover:text-zinc-200"
              }`}
            >
              {p.label.split(":")[0]} {p.status === "verified" ? "✓" : "✕"}
            </button>
          ))}
        </div>

        <div className="flex items-center gap-1">
          <button
            onClick={() => setZoom((z) => Math.max(0.6, +(z - 0.15).toFixed(2)))}
            className="p-1.5 rounded-md bg-white/[0.04] hover:bg-white/[0.08] text-zinc-400 hover:text-zinc-100 cursor-pointer"
            title="Zoom out"
          >
            <ZoomOut className="size-3.5" />
          </button>
          <button
            onClick={() => setZoom(1)}
            className="p-1.5 rounded-md bg-white/[0.04] hover:bg-white/[0.08] text-zinc-400 hover:text-zinc-100 cursor-pointer"
            title="Reset zoom"
          >
            <RotateCcw className="size-3.5" />
          </button>
          <button
            onClick={() => setZoom((z) => Math.min(1.6, +(z + 0.15).toFixed(2)))}
            className="p-1.5 rounded-md bg-white/[0.04] hover:bg-white/[0.08] text-zinc-400 hover:text-zinc-100 cursor-pointer"
            title="Zoom in"
          >
            <ZoomIn className="size-3.5" />
          </button>
        </div>
      </div>

      {/* Dot-Grid Interactive Graph Canvas */}
      <div className="rounded-lg graph-dot-grid border border-white/[0.08] overflow-auto max-h-80">
        <svg
          width={layout.width * zoom}
          height={layout.height * zoom}
          viewBox={`0 0 ${layout.width} ${layout.height}`}
          className="block"
        >
          <defs>
            <marker id="arrow-elab" markerWidth="6" markerHeight="6" refX="5" refY="3" orient="auto">
              <path d="M0,0 L6,3 L0,6 Z" fill="#52525b" />
            </marker>
            <marker id="arrow-link" markerWidth="7" markerHeight="7" refX="6" refY="3.5" orient="auto">
              <path d="M0,0 L7,3.5 L0,7 Z" fill="#38bdf8" />
            </marker>
            <marker id="arrow-xref" markerWidth="7" markerHeight="7" refX="6" refY="3.5" orient="auto">
              <path d="M0,0 L7,3.5 L0,7 Z" fill="#f59e0b" />
            </marker>
          </defs>

          {/* Column Headers */}
          {layout.pageHeaders.map((col) => (
            <g key={col.page}>
              <rect
                x={col.x - 92}
                y={12}
                width={184}
                height={26}
                rx={6}
                fill="#14161a"
                stroke={col.color}
                strokeOpacity={0.45}
                strokeWidth={1}
              />
              <text
                x={col.x}
                y={29}
                textAnchor="middle"
                fill={col.color}
                fontSize={10}
                fontWeight={600}
              >
                {col.page.length > 24 ? col.page.slice(0, 22) + "…" : col.page}
              </text>
            </g>
          ))}

          {/* Edges */}
          {edges.map((edge, idx) => {
            const src = layout.positions[edge.source_id];
            const tgt = layout.positions[edge.target_id];
            if (!src || !tgt) return null;

            const isHighlighted =
              !highlightedNodeIds ||
              (highlightedNodeIds.has(edge.source_id) && highlightedNodeIds.has(edge.target_id));

            const isHyper = edge.relation === "hyperlinks";
            const isXref = edge.relation === "cross-references";
            const stroke = isHyper ? "#38bdf8" : isXref ? "#f59e0b" : "#3f3f46";
            const marker = isHyper ? "url(#arrow-link)" : isXref ? "url(#arrow-xref)" : "url(#arrow-elab)";

            const dx = tgt.x - src.x;
            const dy = tgt.y - src.y;
            const cx1 = src.x + dx * 0.45;
            const cy1 = src.y - (Math.abs(dx) > 20 ? 18 : 0);
            const cx2 = tgt.x - dx * 0.45;
            const cy2 = tgt.y - (Math.abs(dx) > 20 ? 18 : 0);

            return (
              <path
                key={`${edge.source_id}-${edge.target_id}-${idx}`}
                d={`M ${src.x} ${src.y} C ${cx1} ${cy1}, ${cx2} ${cy2}, ${tgt.x - Math.sign(dx) * 8} ${tgt.y - Math.sign(dy) * 8}`}
                fill="none"
                stroke={stroke}
                strokeWidth={isHyper || isXref ? 1.7 : 1.1}
                strokeDasharray={isXref ? "4 3" : undefined}
                strokeOpacity={isHighlighted ? (isHyper || isXref ? 0.85 : 0.5) : 0.08}
                markerEnd={marker}
              />
            );
          })}

          {/* Nodes */}
          {nodes.map((node) => {
            const pos = layout.positions[node.id];
            if (!pos) return null;
            const isSelected = selectedNode?.id === node.id;
            const isVerified = verifiedNodeIds.has(node.id);
            const isDimmed = highlightedNodeIds && !highlightedNodeIds.has(node.id);

            return (
              <g
                key={node.id}
                transform={`translate(${pos.x - 90}, ${pos.y - 24})`}
                onClick={() => setSelectedNodeId(node.id)}
                className="cursor-pointer"
                opacity={isDimmed ? 0.2 : 1}
              >
                <rect
                  width={180}
                  height={48}
                  rx={7}
                  fill={isSelected ? "#1c1f26" : "#121418"}
                  stroke={isSelected ? "#f59e0b" : isVerified ? "#10b981" : pos.color}
                  strokeWidth={isSelected ? 1.8 : isVerified ? 1.4 : 1}
                  strokeOpacity={isSelected || isVerified ? 1 : 0.4}
                />
                <text x={9} y={15} fill={pos.color} fontSize={9} fontWeight={600} fontFamily="monospace">
                  [{node.chunk_index}] {node.source_section.slice(0, 19)}
                </text>
                <text x={9} y={29} fill="#e4e4e7" fontSize={9.5}>
                  {node.content.slice(0, 28)}
                </text>
                <text x={9} y={40} fill="#71717a" fontSize={8.5}>
                  {node.content.length > 28 ? node.content.slice(28, 56) + "…" : ""}
                </text>
              </g>
            );
          })}
        </svg>
      </div>

      {/* Legend */}
      <div className="flex flex-wrap items-center gap-4 text-[10px] font-mono text-zinc-400">
        <span className="flex items-center gap-1.5">
          <span className="inline-block w-3 h-0.5 bg-sky-400" /> hyperlink
        </span>
        <span className="flex items-center gap-1.5">
          <span className="inline-block w-3 h-0.5 border-t border-dashed border-amber-400" /> cross-ref
        </span>
        <span className="flex items-center gap-1.5">
          <span className="inline-block w-3 h-0.5 bg-zinc-600" /> elaborates
        </span>
        <span className="flex items-center gap-1.5">
          <span className="inline-block size-2.5 rounded-sm border border-emerald-400" /> verified node
        </span>
      </div>

      {/* Selected Node Inspector */}
      {selectedNode && (
        <div className="rounded-lg bg-[#0d0f12] border border-white/[0.08] p-3 space-y-1.5">
          <div className="flex items-center justify-between gap-2">
            <span className="flex items-center gap-1.5 text-[11px] font-medium text-amber-300">
              <Network className="size-3.5" />
              {selectedNode.source_page} · {selectedNode.source_section}
            </span>
            <a
              href={selectedNode.source_url}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center gap-1 text-[10px] font-mono text-zinc-400 hover:text-amber-300 transition-colors"
            >
              wiki.metakgp.org <ExternalLink className="size-3" />
            </a>
          </div>
          <p className="text-xs text-zinc-300 leading-relaxed">{selectedNode.content}</p>
        </div>
      )}
    </div>
  );
}
