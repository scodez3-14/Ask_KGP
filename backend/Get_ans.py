"""
AskKGP Answer Pipeline — Integrates Hybrid Retrieval + GoT + Parallel MoE Verification.

Flow:
  1. Retrieve relevant & graph-connected chunks from Pinecone + local index (+ live wiki fallback)
  2. Build a Graph of Thoughts (GoT) with 3 distinct reasoning paths
  3. Verify every path in parallel using 3 MoE experts:
       - Source Matcher
       - Hallucination Hunter
       - Logic Expert
  4. Select the highest-confidence verified path (or strictly abstain with "I don't know" if none pass)
  5. Return full audit trail + graph + MetaKGP citations for the frontend
"""

from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import traceback
from dotenv import load_dotenv
from groq import Groq

from ask_wiki import ask_question
from got.engine import run_got_pipeline
from MoE.Source_master import verify_grounding
from MoE.hallucinate_hunter import detect_hallucinations
from MoE.logic_expert import audit_logic

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR.parent / ".env")

ai_client = Groq(api_key=os.getenv("GROQ_API_KEY"))

NO_INFO_PHRASES = (
    "information not available",
    "not available in scraped",
    "not found in the scraped",
    "i don't know",
    "i do not know",
    "no information available",
)


def _is_abstain_answer(answer: str) -> bool:
    low = (answer or "").lower()
    return any(p in low for p in NO_INFO_PHRASES)


def verify_path(question: str, path, chunks, client):
    """Run all 3 MoE experts on a single reasoning path in parallel."""
    cited_chunks = [
        chunks[i] for i in path.cited_chunk_indices
        if isinstance(i, int) and 0 <= i < len(chunks)
    ]

    if not path.answer or _is_abstain_answer(path.answer):
        return {
            "grounding": {"grounded": False, "unsupported_claims": [], "reasoning": "Path abstained / no data in chunks"},
            "hallucination": {"hallucinations_found": False, "severity": "none", "invented_details": []},
            "logic": {"logic_valid": False, "confidence_score": 0.0, "fallacies": ["Insufficient evidence in retrieved chunks"]},
            "passed": False,
        }

    if not cited_chunks:
        return {
            "grounding": {"grounded": False, "unsupported_claims": ["No chunks cited"], "reasoning": "No chunks cited"},
            "hallucination": {"hallucinations_found": True, "severity": "high", "invented_details": ["No source data used"]},
            "logic": {"logic_valid": False, "confidence_score": 0.0, "fallacies": ["No evidence base"]},
            "passed": False,
        }

    with ThreadPoolExecutor(max_workers=3) as pool:
        f_g = pool.submit(verify_grounding, question, cited_chunks, path.answer, client)
        f_h = pool.submit(detect_hallucinations, cited_chunks, path.answer, client)
        f_l = pool.submit(audit_logic, cited_chunks, path.answer, client, question)

        try:
            g_check = f_g.result()
        except Exception as e:
            g_check = {"grounded": False, "unsupported_claims": [], "reasoning": f"Expert failed: {e}"}

        try:
            h_check = f_h.result()
        except Exception as e:
            h_check = {"hallucinations_found": True, "severity": "unknown", "invented_details": [f"Expert failed: {e}"]}

        try:
            l_check = f_l.result()
        except Exception as e:
            l_check = {"logic_valid": False, "confidence_score": 0.0, "fallacies": [f"Expert failed: {e}"]}

    passed = (
        bool(g_check.get("grounded", False))
        and not bool(h_check.get("hallucinations_found", True))
        and bool(l_check.get("logic_valid", False))
    )

    return {
        "grounding": g_check,
        "hallucination": h_check,
        "logic": l_check,
        "passed": passed,
    }


def build_structured_sources(chunks, cited_indices):
    """Build frontend-friendly source list from cited chunk indices (deduplicated)."""
    sources = []
    seen = set()
    for idx in cited_indices:
        if not isinstance(idx, int) or idx < 0 or idx >= len(chunks):
            continue
        if idx in seen:
            continue
        seen.add(idx)
        c = chunks[idx]
        page = c.get("page_id") or c.get("page", "")
        title = c.get("title") or page or "Source"
        source_url = c.get("source") or f"https://wiki.metakgp.org/w/{page.replace(' ', '_')}"

        sources.append({
            "id": idx,
            "page": page,
            "title": title,
            "source": source_url,
            "snippet": (c.get("text") or "")[:400],
            "retrieval_method": c.get("retrieval_method", "pinecone"),
        })
    return sources


def ask_kgp_with_got(question: str):
    """
    Full pipeline: Retrieve → GoT → Parallel MoE → Select best verified path.

    Returns (answer, audit_payload).
    """
    steps = []

    # ── Step 1: Hybrid Retrieve + Graph Expansion ──────────────
    steps.append({
        "step": 1,
        "title": "Scrape / Retrieve",
        "description": f'Searching MetaKGP index for: "{question}"',
        "status": "running",
    })

    chunks = ask_question(question, top_n=10)
    steps[-1]["status"] = "done"
    unique_pages = len({c.get("page_id") for c in chunks})
    steps[-1]["description"] = f"Retrieved {len(chunks)} chunks across {unique_pages} MetaKGP wiki pages."

    if not chunks:
        return (
            "I don't know — I couldn't find any relevant information in the scraped wiki.metakgp.org data.",
            {
                "status": "NO_DATA",
                "reasoning_steps": steps,
                "paths": [],
                "graph": {"nodes": [], "edges": [], "paths": []},
                "sources": [],
            },
        )

    # ── Step 2: Graph of Thoughts ──────────────────────────────
    steps.append({
        "step": 2,
        "title": "Graph of Thoughts",
        "description": "Building fact graph and generating 3 reasoning paths...",
        "status": "running",
    })

    try:
        got_result = run_got_pipeline(question, chunks, ai_client)
        graph = got_result["graph"]
        paths = got_result["paths"]
    except Exception as e:
        traceback.print_exc()
        steps[-1]["status"] = "error"
        steps[-1]["description"] = f"GoT failed: {e}"
        return (
            "An error occurred during reasoning. Please try again.",
            {
                "status": "ERROR",
                "reasoning_steps": steps,
                "paths": [],
                "graph": {"nodes": [], "edges": [], "paths": []},
                "sources": [],
            },
        )

    cross_edges = sum(1 for e in graph.edges if e.relation in ("hyperlinks", "cross-references"))
    steps[-1]["status"] = "done"
    steps[-1]["description"] = (
        f"Built graph with {len(graph.nodes)} fact nodes, {len(graph.edges)} edges "
        f"({cross_edges} cross-page), and {len(paths)} reasoning paths."
    )

    # ── Step 3: Parallel MoE Verification ──────────────────────
    steps.append({
        "step": 3,
        "title": "MoE Verification",
        "description": "Auditing each path with Source Matcher, Hallucination Hunter, and Logic Expert...",
        "status": "running",
    })

    with ThreadPoolExecutor(max_workers=max(1, len(paths))) as pool:
        verifications = list(pool.map(lambda p: verify_path(question, p, chunks, ai_client), paths))

    path_results = []
    best_path = None
    best_score = -1.0

    for path, verification in zip(paths, verifications):
        path.status = "verified" if verification["passed"] else "rejected"
        if not verification["passed"]:
            reasons = []
            if _is_abstain_answer(path.answer):
                reasons.append("Insufficient evidence in cited chunks")
            else:
                if not verification["grounding"].get("grounded", True):
                    reasons.append("Source Matcher: Claim not strictly grounded")
                if verification["hallucination"].get("hallucinations_found", False):
                    invented = verification["hallucination"].get("invented_details") or []
                    detail_str = f" ({', '.join(map(str, invented[:2]))})" if invented else ""
                    reasons.append(f"Hallucination Hunter: Unverified details{detail_str}")
                if not verification["logic"].get("logic_valid", True):
                    reasons.append("Logic Expert: Logical or temporal inconsistency")
            path.rejection_reason = "; ".join(reasons) if reasons else "Failed expert verification"

        logic_conf = float(verification["logic"].get("confidence_score", path.confidence) or path.confidence)
        combined_score = (path.confidence + logic_conf) / 2.0

        path_results.append({
            "path_id": path.path_id,
            "label": path.label,
            "reasoning": path.reasoning,
            "answer": path.answer,
            "cited_chunks": path.cited_chunk_indices,
            "confidence": round(path.confidence, 2),
            "status": path.status,
            "rejection_reason": path.rejection_reason,
            "verification": verification,
        })

        if verification["passed"] and combined_score > best_score:
            best_score = combined_score
            best_path = path

    verified_count = sum(1 for p in path_results if p["status"] == "verified")
    steps[-1]["status"] = "done"
    steps[-1]["description"] = f"{verified_count}/{len(path_results)} reasoning paths passed all 3 MoE experts."

    # ── Step 4: Select Best Verified Answer or Abstain ─────────
    if best_path:
        final_answer = best_path.answer
        final_status = "VERIFIED"
        cited_indices = best_path.cited_chunk_indices
    else:
        all_abstained = bool(paths) and all(_is_abstain_answer(p.answer) for p in paths)
        if all_abstained:
            final_answer = (
                "I don't know — the scraped wiki.metakgp.org pages do not contain "
                "enough information to answer this question."
            )
            final_status = "NO_DATA"
        else:
            final_answer = (
                "I don't know — none of the generated reasoning paths passed all Mixture of Experts "
                "verification checks (Source Matcher, Hallucination Hunter, Logic Expert), so I cannot "
                "provide a verified answer strictly grounded in MetaKGP."
            )
            final_status = "HALLUCINATED"

        # Surface the chunks inspected so the user can inspect the MetaKGP pages directly
        cited_indices = []
        for p in paths:
            for idx in p.cited_chunk_indices:
                if idx not in cited_indices:
                    cited_indices.append(idx)
        if not cited_indices:
            cited_indices = list(range(min(3, len(chunks))))

    sources = build_structured_sources(chunks, cited_indices)

    steps.append({
        "step": 4,
        "title": "Final Decision",
        "description": (
            f"Selected {best_path.label} (Status: {final_status})."
            if best_path
            else f"Blocked unverified output (Status: {final_status})."
        ),
        "status": "done",
    })

    return final_answer, {
        "status": final_status,
        "reasoning_steps": steps,
        "paths": path_results,
        "graph": graph.to_dict(),
        "sources": sources,
    }


def ask_kgp_with_rerun(question):
    """Legacy compatibility wrapper."""
    answer, audit = ask_kgp_with_got(question)
    sources = audit.pop("sources", [])
    return answer, audit, sources


if __name__ == "__main__":
    ans, meta = ask_kgp_with_got("Who are the governors of the Technology Literary Society?")
    print("STATUS:", meta["status"])
    print("ANSWER:", ans)
    print("SOURCES:", [s["source"] for s in meta["sources"]])
