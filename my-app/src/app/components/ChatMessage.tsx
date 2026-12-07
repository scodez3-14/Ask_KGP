"use client";

import React, { useState } from "react";
import {
  ExternalLink,
  ShieldCheck,
  ShieldAlert,
  ShieldX,
  Network,
  CheckCircle2,
  XCircle,
  BookOpen,
  GitBranch,
} from "lucide-react";
import { GraphVisualizer } from "@/app/components/GraphVisualizer";
import type { PathResult, ReasoningStep, Source, ThoughtGraph } from "@/types/chat";

interface ChatMessageProps {
  message: string;
  isUser: boolean;
  timestamp: string;
  sources?: Source[];
  status?: string;
  reasoningSteps?: ReasoningStep[];
  paths?: PathResult[];
  graph?: ThoughtGraph;
}

type InspectorTab = "sources" | "graph" | "audit" | null;

function renderInlineMarkdown(text: string): React.ReactNode[] {
  const parts = text.split(/(\*\*[^*]+\*\*|`[^`]+`|\[[^\]]+\]\(https?:\/\/[^)]+\))/g);
  return parts.map((part, idx) => {
    if (part.startsWith("**") && part.endsWith("**") && part.length > 4) {
      return (
        <strong key={idx} className="font-semibold text-zinc-50">
          {part.slice(2, -2)}
        </strong>
      );
    }
    if (part.startsWith("`") && part.endsWith("`") && part.length > 2) {
      return (
        <code
          key={idx}
          className="px-1.5 py-0.5 rounded bg-white/[0.06] border border-white/[0.08] text-amber-300 text-[12px] font-mono"
        >
          {part.slice(1, -1)}
        </code>
      );
    }
    const linkMatch = part.match(/^\[([^\]]+)\]\((https?:\/\/[^)]+)\)$/);
    if (linkMatch) {
      return (
        <a
          key={idx}
          href={linkMatch[2]}
          target="_blank"
          rel="noopener noreferrer"
          className="text-amber-300 underline decoration-amber-500/40 hover:text-amber-200"
        >
          {linkMatch[1]}
        </a>
      );
    }
    return <React.Fragment key={idx}>{part}</React.Fragment>;
  });
}

function MarkdownText({ content }: { content: string }) {
  const lines = content.split("\n");
  return (
    <div className="text-[15px] leading-[1.65] text-zinc-200 space-y-2">
      {lines.map((line, i) => {
        const trimmed = line.trim();
        if (!trimmed) return <div key={i} className="h-1" />;
        if (/^[-*•]\s+/.test(trimmed)) {
          return (
            <div key={i} className="flex items-start gap-2.5 pl-1">
              <span className="text-amber-400 mt-1 text-xs">▪</span>
              <span>{renderInlineMarkdown(trimmed.replace(/^[-*•]\s+/, ""))}</span>
            </div>
          );
        }
        return <p key={i}>{renderInlineMarkdown(line)}</p>;
      })}
    </div>
  );
}

export function ChatMessage({
  message,
  isUser,
  timestamp,
  sources = [],
  status,
  reasoningSteps = [],
  paths = [],
  graph,
}: ChatMessageProps) {
  const [activeTab, setActiveTab] = useState<InspectorTab>(null);

  const toggleTab = (tab: Exclude<InspectorTab, null>) => {
    setActiveTab((prev) => (prev === tab ? null : tab));
  };

  if (isUser) {
    return (
      <div className="pt-4 pb-1">
        <div className="flex items-baseline justify-between gap-4 mb-1">
          <span className="text-[10px] font-mono uppercase tracking-widest text-zinc-500">
            Inquiry
          </span>
          <span className="text-[10px] font-mono text-zinc-600">{timestamp}</span>
        </div>
        <h2 className="text-lg sm:text-xl font-medium text-zinc-50 tracking-tight leading-snug">
          {message}
        </h2>
      </div>
    );
  }

  const statusConfig: Record<string, { icon: React.ReactNode; color: string; label: string }> = {
    VERIFIED: {
      icon: <ShieldCheck className="size-3.5" />,
      color: "bg-emerald-500/10 text-emerald-400 border-emerald-500/25",
      label: "MoE Verified",
    },
    HALLUCINATED: {
      icon: <ShieldAlert className="size-3.5" />,
      color: "bg-amber-500/10 text-amber-400 border-amber-500/25",
      label: "Blocked by MoE",
    },
    NO_DATA: {
      icon: <ShieldX className="size-3.5" />,
      color: "bg-zinc-500/10 text-zinc-300 border-zinc-500/25",
      label: "Not in MetaKGP",
    },
    ERROR: {
      icon: <ShieldX className="size-3.5" />,
      color: "bg-red-500/10 text-red-400 border-red-500/25",
      label: "System Error",
    },
  };

  const badge = status && status !== "UNKNOWN" ? statusConfig[status] || statusConfig.ERROR : null;
  const hasGraph = Boolean(graph && graph.nodes && graph.nodes.length > 0);
  const hasAudit = reasoningSteps.length > 0 || paths.length > 0;

  // Deduplicate quick-citation page pills shown right under the answer
  const uniquePages = Array.from(
    new Map(sources.map((s) => [s.source, s])).values()
  ).slice(0, 4);

  return (
    <div className="pb-6 border-b border-white/[0.07] space-y-3.5">
      {/* Status & Timestamp Row */}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          {badge && (
            <span
              className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-md text-[11px] font-mono border ${badge.color}`}
            >
              {badge.icon}
              {badge.label}
            </span>
          )}
          <span className="text-[11px] font-mono text-zinc-500">{timestamp}</span>
        </div>
      </div>

      {/* Main Answer Prose */}
      <MarkdownText content={message} />

      {/* Inline Quick Source Pills */}
      {uniquePages.length > 0 && (
        <div className="flex flex-wrap items-center gap-1.5 pt-1">
          {uniquePages.map((src) => (
            <a
              key={src.source}
              href={src.source}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md bg-[#14171c] hover:bg-[#1a1e25] border border-white/[0.08] text-[11px] text-zinc-300 hover:text-amber-300 transition-colors"
            >
              <span className="font-mono text-[10px] text-amber-400">[{src.id}]</span>
              <span className="truncate max-w-[190px]">{src.page || src.title}</span>
              <ExternalLink className="size-2.5 text-zinc-500" />
            </a>
          ))}
        </div>
      )}

      {/* Unified Inspector Tab Strip */}
      {(sources.length > 0 || hasGraph || hasAudit) && (
        <div className="pt-1 space-y-2.5">
          <div className="flex flex-wrap items-center gap-1.5">
            {sources.length > 0 && (
              <button
                onClick={() => toggleTab("sources")}
                className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium border transition-colors cursor-pointer ${
                  activeTab === "sources"
                    ? "bg-white/[0.08] text-zinc-100 border-white/20"
                    : "bg-[#121417] text-zinc-400 border-white/[0.07] hover:text-zinc-200"
                }`}
              >
                <BookOpen className="size-3.5 text-amber-400" />
                Sources ({sources.length})
              </button>
            )}

            {hasGraph && graph && (
              <button
                onClick={() => toggleTab("graph")}
                className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium border transition-colors cursor-pointer ${
                  activeTab === "graph"
                    ? "bg-white/[0.08] text-zinc-100 border-white/20"
                    : "bg-[#121417] text-zinc-400 border-white/[0.07] hover:text-zinc-200"
                }`}
              >
                <Network className="size-3.5 text-sky-400" />
                Thought Graph ({graph.nodes.length} nodes)
              </button>
            )}

            {hasAudit && (
              <button
                onClick={() => toggleTab("audit")}
                className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium border transition-colors cursor-pointer ${
                  activeTab === "audit"
                    ? "bg-white/[0.08] text-zinc-100 border-white/20"
                    : "bg-[#121417] text-zinc-400 border-white/[0.07] hover:text-zinc-200"
                }`}
              >
                <GitBranch className="size-3.5 text-emerald-400" />
                MoE Audit ({paths.length} paths)
              </button>
            )}
          </div>

          {/* Active Inspector Panel */}
          {activeTab === "sources" && (
            <div className="rounded-xl bg-[#121417] border border-white/[0.08] p-3.5 space-y-2">
              {sources.map((src, i) => (
                <a
                  key={i}
                  href={src.source}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="block rounded-lg bg-[#0d0f12] hover:bg-[#161920] border border-white/[0.06] px-3.5 py-2.5 transition-colors group"
                >
                  <div className="flex items-center gap-2">
                    <span className="text-[11px] font-mono text-amber-400 shrink-0">[{src.id}]</span>
                    <span className="text-xs font-medium text-zinc-200 group-hover:text-amber-300 truncate">
                      {src.page} — {src.title}
                    </span>
                    {src.retrieval_method && (
                      <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-white/[0.05] text-zinc-400 shrink-0">
                        {src.retrieval_method}
                      </span>
                    )}
                    <ExternalLink className="size-3 text-zinc-500 shrink-0 ml-auto" />
                  </div>
                  <p className="text-[11px] text-zinc-400 mt-1 line-clamp-2">{src.snippet}</p>
                  <p className="text-[10px] font-mono text-zinc-600 mt-1 truncate">{src.source}</p>
                </a>
              ))}
            </div>
          )}

          {activeTab === "graph" && graph && (
            <div className="rounded-xl bg-[#121417] border border-white/[0.08] p-3.5">
              <GraphVisualizer graph={graph} paths={paths} />
            </div>
          )}

          {activeTab === "audit" && (
            <div className="rounded-xl bg-[#121417] border border-white/[0.08] p-4 space-y-4">
              {/* Pipeline Execution Steps */}
              <div className="space-y-2">
                <p className="text-[10px] font-mono uppercase tracking-wider text-zinc-500">
                  Pipeline Execution
                </p>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                  {reasoningSteps.map((step) => (
                    <div
                      key={step.step}
                      className="flex items-start gap-2.5 rounded-lg bg-[#0d0f12] border border-white/[0.06] px-3 py-2"
                    >
                      <span
                        className={`mt-0.5 size-5 rounded flex items-center justify-center shrink-0 text-[10px] font-mono font-bold ${
                          step.status === "done"
                            ? "bg-emerald-500/15 text-emerald-400"
                            : step.status === "error"
                            ? "bg-red-500/15 text-red-400"
                            : "bg-amber-500/15 text-amber-400"
                        }`}
                      >
                        {step.step}
                      </span>
                      <div className="min-w-0">
                        <p className="text-xs font-medium text-zinc-200">{step.title}</p>
                        <p className="text-[11px] text-zinc-400 leading-snug">{step.description}</p>
                      </div>
                    </div>
                  ))}
                </div>
              </div>

              {/* Reasoning Paths & MoE Matrix */}
              {paths.length > 0 && (
                <div className="space-y-2">
                  <p className="text-[10px] font-mono uppercase tracking-wider text-zinc-500">
                    Reasoning Paths &amp; Expert Verdicts
                  </p>
                  {paths.map((path) => {
                    const gOk = Boolean(path.verification?.grounding?.grounded);
                    const hOk = path.verification?.hallucination
                      ? !path.verification.hallucination.hallucinations_found
                      : false;
                    const lOk = Boolean(path.verification?.logic?.logic_valid);

                    return (
                      <div
                        key={path.path_id}
                        className={`rounded-lg px-3.5 py-3 text-xs border space-y-2 ${
                          path.status === "verified"
                            ? "bg-emerald-500/[0.04] border-emerald-500/20"
                            : "bg-red-500/[0.04] border-red-500/15"
                        }`}
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-medium text-zinc-100">{path.label}</span>
                          <span
                            className={`px-2 py-0.5 rounded font-mono text-[10px] font-semibold ${
                              path.status === "verified"
                                ? "bg-emerald-500/15 text-emerald-400"
                                : "bg-red-500/15 text-red-400"
                            }`}
                          >
                            {path.status === "verified" ? "PASS" : "REJECTED"}
                          </span>
                        </div>

                        {path.reasoning && (
                          <p className="text-[11px] text-zinc-400 italic">{path.reasoning}</p>
                        )}
                        <p className="text-zinc-200 leading-relaxed">{path.answer}</p>

                        {path.verification && (
                          <div className="grid grid-cols-1 sm:grid-cols-3 gap-1.5 pt-1">
                            <div className="flex items-center gap-1.5 text-[11px] font-mono text-zinc-300 bg-[#0b0c0e] border border-white/[0.05] rounded px-2.5 py-1.5">
                              {gOk ? (
                                <CheckCircle2 className="size-3.5 text-emerald-400 shrink-0" />
                              ) : (
                                <XCircle className="size-3.5 text-red-400 shrink-0" />
                              )}
                              <span>Source Matcher</span>
                            </div>
                            <div className="flex items-center gap-1.5 text-[11px] font-mono text-zinc-300 bg-[#0b0c0e] border border-white/[0.05] rounded px-2.5 py-1.5">
                              {hOk ? (
                                <CheckCircle2 className="size-3.5 text-emerald-400 shrink-0" />
                              ) : (
                                <XCircle className="size-3.5 text-red-400 shrink-0" />
                              )}
                              <span>Hallucination Hunter</span>
                            </div>
                            <div className="flex items-center gap-1.5 text-[11px] font-mono text-zinc-300 bg-[#0b0c0e] border border-white/[0.05] rounded px-2.5 py-1.5">
                              {lOk ? (
                                <CheckCircle2 className="size-3.5 text-emerald-400 shrink-0" />
                              ) : (
                                <XCircle className="size-3.5 text-red-400 shrink-0" />
                              )}
                              <span>Logic Expert</span>
                            </div>
                          </div>
                        )}

                        {path.rejection_reason && (
                          <p className="text-red-400/90 text-[11px] font-mono">
                            → {path.rejection_reason}
                          </p>
                        )}

                        <div className="flex items-center gap-4 text-[10px] font-mono text-zinc-500">
                          <span>confidence={(path.confidence * 100).toFixed(0)}%</span>
                          <span>chunks=[{path.cited_chunks.join(", ")}]</span>
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
