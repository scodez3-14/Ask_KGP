export interface Source {
  id: number;
  page: string;
  title: string;
  source: string;
  snippet: string;
  retrieval_method?: string;
}

export interface ReasoningStep {
  step: number;
  title: string;
  description: string;
  status: string;
}

export interface ThoughtNode {
  id: string;
  content: string;
  source_page: string;
  source_section: string;
  source_url: string;
  chunk_index: number;
  confidence: number;
}

export interface ThoughtEdge {
  source_id: string;
  target_id: string;
  relation: "elaborates" | "hyperlinks" | "cross-references" | string;
  weight: number;
}

export interface MoEVerification {
  passed: boolean;
  grounding?: {
    grounded: boolean;
    unsupported_claims?: string[];
    reasoning?: string;
  };
  hallucination?: {
    hallucinations_found: boolean;
    invented_details?: string[];
    severity?: string;
    reasoning?: string;
  };
  logic?: {
    logic_valid: boolean;
    fallacies?: string[];
    confidence_score?: number;
    reasoning?: string;
  };
}

export interface PathResult {
  path_id: string;
  label: string;
  reasoning?: string;
  answer: string;
  cited_chunks: number[];
  confidence: number;
  status: string;
  rejection_reason: string | null;
  verification?: MoEVerification;
}

export interface ThoughtGraph {
  nodes: ThoughtNode[];
  edges: ThoughtEdge[];
  paths?: PathResult[];
}

export interface Message {
  id: string;
  text: string;
  isUser: boolean;
  timestamp: string;
  sources?: Source[];
  status?: string;
  reasoningSteps?: ReasoningStep[];
  paths?: PathResult[];
  graph?: ThoughtGraph;
}

export interface ChatSession {
  id: string;
  title: string;
  timestamp: string;
  preview: string;
  messages: Message[];
}
