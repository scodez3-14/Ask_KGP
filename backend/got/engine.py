"""
Graph of Thoughts (GoT) Engine for MetaKGP.

Models reasoning as a directed graph:
  - Nodes: Key facts extracted from retrieved wiki chunks
  - Edges: Logical connections (intra-page `elaborates`, wiki `hyperlinks`, `cross-references`)
  - Paths: 3 distinct reasoning chains evaluated independently by MoE experts
"""

from dataclasses import dataclass, field, asdict
import os
import re
from typing import Any, Dict, List, Optional
import uuid
from urllib.parse import unquote

from llm_client import call_json_llm

MODEL_NAME = os.getenv("GOT_MODEL", "openai/gpt-oss-120b")


@dataclass
class ThoughtNode:
    """A single fact/claim extracted from a chunk."""
    id: str
    content: str
    source_page: str
    source_section: str
    source_url: str
    chunk_index: int
    confidence: float = 1.0


@dataclass
class ThoughtEdge:
    """A logical connection between two thought nodes."""
    source_id: str
    target_id: str
    relation: str  # "elaborates", "hyperlinks", "cross-references"
    weight: float = 1.0


@dataclass
class ReasoningPath:
    """One complete reasoning chain from question to answer."""
    path_id: str
    label: str
    reasoning: str
    node_ids: List[str]
    answer: str
    cited_chunk_indices: List[int]
    confidence: float = 0.0
    status: str = "pending"  # "pending", "verified", "rejected"
    rejection_reason: Optional[str] = None


@dataclass
class ThoughtGraph:
    """The full directed graph of reasoning."""
    nodes: Dict[str, ThoughtNode] = field(default_factory=dict)
    edges: List[ThoughtEdge] = field(default_factory=list)
    paths: List[ReasoningPath] = field(default_factory=list)

    def add_node(self, node: ThoughtNode):
        self.nodes[node.id] = node

    def add_edge(self, edge: ThoughtEdge):
        self.edges.append(edge)

    def to_dict(self):
        return {
            "nodes": [asdict(n) for n in self.nodes.values()],
            "edges": [asdict(e) for e in self.edges],
            "paths": [asdict(p) for p in self.paths],
        }


def extract_facts_from_chunks(chunks: List[Dict], max_facts_per_chunk: int = 4) -> List[ThoughtNode]:
    """Extract concise fact nodes from retrieved chunks (capped per chunk for graph clarity)."""
    nodes: List[ThoughtNode] = []
    for i, chunk in enumerate(chunks):
        text = (chunk.get("text") or "").strip()
        page = chunk.get("page_id") or chunk.get("page") or "Unknown"
        title = chunk.get("title") or page
        source = chunk.get("source") or f"https://wiki.metakgp.org/w/{page.replace(' ', '_')}"

        sentences = re.split(r"(?<=[.!?])\s+|\n+", text)
        added_for_chunk = 0
        for sent in sentences:
            sent = sent.strip()
            if len(sent) < 12:
                continue
            nodes.append(
                ThoughtNode(
                    id=f"fact_{i}_{added_for_chunk}_{uuid.uuid4().hex[:6]}",
                    content=sent[:260],
                    source_page=page,
                    source_section=title,
                    source_url=source,
                    chunk_index=i,
                    confidence=round(float(chunk.get("score") or 0.7), 2),
                )
            )
            added_for_chunk += 1
            if added_for_chunk >= max_facts_per_chunk:
                break

        # Ensure every non-empty chunk has at least one node
        if added_for_chunk == 0 and text:
            nodes.append(
                ThoughtNode(
                    id=f"fact_{i}_0_{uuid.uuid4().hex[:6]}",
                    content=text[:260],
                    source_page=page,
                    source_section=title,
                    source_url=source,
                    chunk_index=i,
                    confidence=round(float(chunk.get("score") or 0.7), 2),
                )
            )

    return nodes


def build_edges(nodes: List[ThoughtNode], chunks: List[Dict]) -> List[ThoughtEdge]:
    """
    Build directed edges between nodes:
      1. `elaborates`: consecutive facts within the same wiki page
      2. `hyperlinks`: explicit `/w/...` links extracted from scraped HTML
      3. `cross-references`: textual entity mentions across different pages
    """
    edges: List[ThoughtEdge] = []
    seen_pairs = set()

    def add_unique_edge(src: str, tgt: str, rel: str, weight: float):
        if src == tgt:
            return
        key = (src, tgt, rel)
        if key not in seen_pairs:
            seen_pairs.add(key)
            edges.append(ThoughtEdge(source_id=src, target_id=tgt, relation=rel, weight=weight))

    page_groups: Dict[str, List[ThoughtNode]] = {}
    slug_to_nodes: Dict[str, List[ThoughtNode]] = {}

    for node in nodes:
        page_groups.setdefault(node.source_page, []).append(node)
        chunk = chunks[node.chunk_index] if node.chunk_index < len(chunks) else {}
        slug = (chunk.get("page_slug") or node.source_page.replace(" ", "_")).lower()
        slug_to_nodes.setdefault(slug, []).append(node)
        slug_to_nodes.setdefault(unquote(slug).lower(), []).append(node)

    # 1. Intra-page elaboration edges
    for group in page_groups.values():
        for i in range(len(group) - 1):
            add_unique_edge(group[i].id, group[i + 1].id, "elaborates", 0.8)

    # 2. Explicit wiki hyperlink edges from chunk metadata
    for node in nodes:
        chunk = chunks[node.chunk_index] if node.chunk_index < len(chunks) else {}
        for link_slug in chunk.get("links") or []:
            target_nodes = slug_to_nodes.get(link_slug.lower()) or slug_to_nodes.get(unquote(link_slug).lower())
            if target_nodes and target_nodes[0].source_page != node.source_page:
                add_unique_edge(node.id, target_nodes[0].id, "hyperlinks", 1.0)

    # 3. Textual cross-page entity mentions
    all_pages = list(page_groups.keys())
    for i in range(len(all_pages)):
        for j in range(i + 1, len(all_pages)):
            page_a, page_b = all_pages[i], all_pages[j]
            clean_a = page_a.replace("_", " ").strip()
            clean_b = page_b.replace("_", " ").strip()

            text_a = " ".join(n.content for n in page_groups[page_a]).lower()
            text_b = " ".join(n.content for n in page_groups[page_b]).lower()

            if len(clean_b) >= 4 and re.search(rf"\b{re.escape(clean_b.lower())}\b", text_a):
                add_unique_edge(page_groups[page_a][0].id, page_groups[page_b][0].id, "cross-references", 0.9)
            if len(clean_a) >= 4 and re.search(rf"\b{re.escape(clean_a.lower())}\b", text_b):
                add_unique_edge(page_groups[page_b][0].id, page_groups[page_a][0].id, "cross-references", 0.9)

    return edges


def _summarize_graph_connections(graph: ThoughtGraph) -> str:
    """Summarize cross-page edges so the LLM reasons explicitly over the graph."""
    cross_lines = []
    for edge in graph.edges:
        if edge.relation in ("hyperlinks", "cross-references"):
            src = graph.nodes.get(edge.source_id)
            tgt = graph.nodes.get(edge.target_id)
            if src and tgt and src.source_page != tgt.source_page:
                line = f"- [{src.source_page} (Chunk {src.chunk_index})] --({edge.relation})--> [{tgt.source_page} (Chunk {tgt.chunk_index})]"
                if line not in cross_lines:
                    cross_lines.append(line)
    return "\n".join(cross_lines[:15]) if cross_lines else "No direct cross-page hyperlinks found among retrieved chunks."


def generate_reasoning_paths(question: str, chunks: List[Dict], graph: ThoughtGraph, client) -> List[ReasoningPath]:
    """Use the LLM to generate 3 distinct reasoning paths grounded in the chunks & graph."""
    context_list = []
    for i, c in enumerate(chunks):
        context_list.append(
            f"[Chunk {i}] Page: {c.get('page_id') or c.get('page', 'N/A')} | "
            f"Section: {c.get('title', 'N/A')} | "
            f"Source: {c.get('source', 'N/A')}\n"
            f"{c.get('text', '')}"
        )
    context_text = "\n\n---\n\n".join(context_list)
    graph_summary = _summarize_graph_connections(graph)

    prompt = f"""You are a Graph-of-Thoughts reasoning engine strictly grounded in scraped wiki.metakgp.org data.

QUESTION: {question}

GRAPH CONNECTIONS BETWEEN PAGES:
{graph_summary}

RETRIEVED CHUNKS:
{context_text}

INSTRUCTIONS:
Generate EXACTLY 3 distinct reasoning paths to answer the QUESTION using ONLY facts explicitly present in the RETRIEVED CHUNKS above.
- Path A ("Direct Synthesis"): Answer directly from the most relevant primary page/section chunks.
- Path B ("Cross-Page Graph Path"): Combine facts across connected wiki pages/sections if applicable, or use secondary supporting chunks.
- Path C ("Strict Verification / Latest Check"): Check dates/recency (e.g., latest academic year listed) or verify whether the chunks actually contain the answer. If the chunks do NOT contain the answer, explicitly write: "Information not available in scraped MetaKGP data." and set confidence <= 0.2.

STRICT RULES:
1. NEVER use pre-trained knowledge or invent names, dates, numbers, or facts not in the chunks.
2. Every path MUST list the exact integer chunk indices it used in `cited_chunks`.
3. If citing a table row (e.g. "2025-26 | Name1 | Name2"), quote the names accurately without altering or adding anyone.
4. Return ONLY valid JSON matching this schema:
{{
  "paths": [
    {{
      "label": "Path A: Direct Synthesis",
      "reasoning": "Concise step-by-step reasoning referencing Chunk indices",
      "answer": "Clear, complete factual answer grounded in cited chunks",
      "cited_chunks": [0, 1],
      "confidence": 0.90
    }},
    {{
      "label": "Path B: Cross-Page Graph Path",
      "reasoning": "How connected chunks/pages support or add context",
      "answer": "Answer from graph-connected evidence",
      "cited_chunks": [2, 3],
      "confidence": 0.75
    }},
    {{
      "label": "Path C: Temporal & Fact Audit",
      "reasoning": "Verification of dates, completeness, or missing info",
      "answer": "Verified answer or 'Information not available in scraped MetaKGP data.'",
      "cited_chunks": [0],
      "confidence": 0.80
    }}
  ]
}}"""

    try:
        parsed = call_json_llm(
            client,
            prompt,
            primary_model=MODEL_NAME,
            temperature=0.1,
            max_tokens=1600,
        )

        paths: List[ReasoningPath] = []
        for p in parsed.get("paths", []):
            raw_cited = p.get("cited_chunks", [])
            cited = [int(idx) for idx in raw_cited if isinstance(idx, (int, str)) and str(idx).isdigit() and 0 <= int(idx) < len(chunks)]

            node_ids = [
                node.id for node in graph.nodes.values()
                if node.chunk_index in cited
            ]

            paths.append(
                ReasoningPath(
                    path_id=uuid.uuid4().hex[:8],
                    label=p.get("label", "Reasoning Path"),
                    reasoning=p.get("reasoning", ""),
                    node_ids=node_ids[:15],
                    answer=str(p.get("answer", "")).strip(),
                    cited_chunk_indices=cited,
                    confidence=max(0.0, min(1.0, float(p.get("confidence", 0.5)))),
                    status="pending",
                )
            )

        if paths:
            return paths
    except Exception as e:
        print(f"GoT path generation failed: {e}")

    return [
        ReasoningPath(
            path_id=uuid.uuid4().hex[:8],
            label="Path A (Fallback)",
            reasoning="Direct fallback due to reasoning generator error.",
            node_ids=list(graph.nodes.keys())[:6],
            answer="Information not available in scraped MetaKGP data.",
            cited_chunk_indices=[],
            confidence=0.0,
            status="pending",
        )
    ]


def run_got_pipeline(question: str, chunks: List[Dict], client) -> Dict[str, Any]:
    """
    Full Graph-of-Thoughts pipeline:
      1. Extract fact nodes from chunks
      2. Build intra-page, hyperlink, and cross-reference edges
      3. Generate 3 distinct reasoning paths over the graph
    """
    nodes = extract_facts_from_chunks(chunks)
    graph = ThoughtGraph()
    for node in nodes:
        graph.add_node(node)

    edges = build_edges(nodes, chunks)
    for edge in edges:
        graph.add_edge(edge)

    paths = generate_reasoning_paths(question, chunks, graph, client)
    graph.paths = paths

    return {
        "graph": graph,
        "paths": paths,
    }
