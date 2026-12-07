"""
Hybrid Retrieval + Graph Expansion for MetaKGP Wiki.

Combines:
  1. Pinecone semantic vector search (all-MiniLM-L6-v2)
  2. Local keyword + page-title matching over scraped `all_chunks/`
  3. Deduplication across identical/redirect chunks
  4. Graph-link expansion (follows internal `/w/...` wiki links to pull connected pages)
  5. Optional live `wiki.metakgp.org` MediaWiki search+scrape fallback when local coverage is sparse
"""

import os

os.environ.setdefault("USE_TF", "0")
os.environ.setdefault("TRANSFORMERS_NO_TF", "1")

import json
import re
from pathlib import Path
from typing import Dict, List, Set
from urllib.parse import unquote

import requests
from dotenv import load_dotenv
from pinecone import Pinecone
from sentence_transformers import SentenceTransformer

from GetChunks import chunk_metakgp_html
from scraper import fetch_page_with_url

BASE_DIR = Path(__file__).resolve().parent
ROOT_DIR = BASE_DIR.parent
load_dotenv(ROOT_DIR / ".env")

KEY = os.getenv("PINECONE_API_KEY")
INDEX_NAME = "metakgp-wiki"

pc = Pinecone(api_key=KEY)
index = pc.Index(INDEX_NAME)
model = SentenceTransformer("all-MiniLM-L6-v2")

STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "do", "does", "for",
    "from", "how", "i", "in", "is", "it", "many", "me", "of", "on", "or",
    "tell", "that", "the", "their", "there", "these", "this", "to", "was",
    "were", "what", "when", "where", "which", "who", "whom", "whose", "why",
    "with", "about", "current", "list", "give", "explain", "iit", "kgp",
    "kharagpur", "metakgp", "wiki",
}

_LOCAL_CACHE: Dict[str, List[Dict]] = {}
_ALL_CHUNKS_CACHE: List[Dict] = []


def _load_local_chunks():
    """Load scraped JSON chunks from `<repo_root>/all_chunks` once."""
    global _LOCAL_CACHE, _ALL_CHUNKS_CACHE
    if _ALL_CHUNKS_CACHE:
        return

    chunks_dir = ROOT_DIR / "all_chunks"
    if not chunks_dir.exists():
        return

    by_slug: Dict[str, List[Dict]] = {}
    all_chunks: List[Dict] = []

    for json_path in sorted(chunks_dir.glob("*.json")):
        try:
            data = json.loads(json_path.read_text(encoding="utf-8"))
        except Exception:
            continue
        slug_from_file = json_path.stem
        for c in data:
            text = (c.get("text") or "").strip()
            if len(re.sub(r"[\[\]\d\s.,]", "", text)) < 12:
                continue
            page = c.get("page") or unquote(slug_from_file).replace("_", " ")
            source = c.get("source") or f"https://wiki.metakgp.org/w/{slug_from_file}"
            page_slug = c.get("page_slug") or source.split("/w/")[-1]
            norm = {
                "chunk_id": c.get("chunk_id", ""),
                "source": source,
                "text": text,
                "page_id": page,
                "page_slug": page_slug,
                "title": c.get("title") or page,
                "links": c.get("links") or [],
            }
            all_chunks.append(norm)
            by_slug.setdefault(page_slug.lower(), []).append(norm)
            by_slug.setdefault(unquote(page_slug).lower(), []).append(norm)
            by_slug.setdefault(page.lower().replace(" ", "_"), []).append(norm)

    _LOCAL_CACHE = by_slug
    _ALL_CHUNKS_CACHE = all_chunks


def _tokenize(text: str) -> List[str]:
    tokens = re.findall(r"[a-z0-9']+", text.lower())
    return [t for t in tokens if len(t) > 1 and t not in STOPWORDS]


def _keyword_search_local(question: str, limit: int = 12) -> List[Dict]:
    """Score local chunks by exact page/title match and query-term overlap."""
    _load_local_chunks()
    if not _ALL_CHUNKS_CACHE:
        return []

    q_lower = question.lower()
    tokens = _tokenize(question)
    if not tokens:
        return []

    scored = []
    for c in _ALL_CHUNKS_CACHE:
        page_lower = c["page_id"].lower()
        title_lower = c["title"].lower()
        text_lower = c["text"].lower()

        raw_score = 0.0
        # Strong bonus if the page name appears directly in the question
        if len(page_lower) >= 3 and page_lower in q_lower:
            raw_score += 6.0
        # Token matches weighted heavily toward section title & page name
        for tok in tokens:
            if tok in title_lower:
                raw_score += 3.5
            if tok in page_lower:
                raw_score += 2.0
            if tok in text_lower:
                raw_score += 0.9

        if raw_score > 0:
            item = dict(c)
            item["_raw_score"] = raw_score
            item["score"] = min(0.98, 0.35 + raw_score * 0.025)
            item["retrieval_method"] = "keyword+title"
            scored.append(item)

    scored.sort(key=lambda x: x["_raw_score"], reverse=True)
    for item in scored:
        item.pop("_raw_score", None)
    return scored[:limit]


def _live_search_and_scrape(question: str, limit: int = 2) -> List[Dict]:
    """
    Search wiki.metakgp.org via MediaWiki API and scrape top matching pages
    that are missing or need fresh content.
    """
    keywords = " ".join(_tokenize(question)[:6]) or question
    try:
        res = requests.get(
            "https://wiki.metakgp.org/api.php",
            params={
                "action": "query",
                "list": "search",
                "srsearch": keywords,
                "srlimit": limit,
                "format": "json",
            },
            headers={"User-Agent": "AskKGP-MetaKGP-Bot/2.0 (DevSoc-GraphMind)"},
            timeout=5,
        )
        res.raise_for_status()
        hits = res.json().get("query", {}).get("search", [])
    except Exception:
        return []

    live_chunks: List[Dict] = []
    for hit in hits:
        title = hit.get("title", "")
        if not title:
            continue
        slug = title.replace(" ", "_")
        url = f"https://wiki.metakgp.org/w/{slug}"
        html, canonical_url = fetch_page_with_url(url, retries=1, timeout=8)
        if not html:
            continue
        canonical_slug = canonical_url.split("/w/")[-1] if "/w/" in canonical_url else slug
        parsed = chunk_metakgp_html(html, unquote(canonical_slug).replace("_", " "), source_url=canonical_url)
        for c in parsed:
            live_chunks.append({
                "chunk_id": c["chunk_id"],
                "source": c["source"],
                "text": c["text"],
                "page_id": c["page"],
                "page_slug": c["page_slug"],
                "title": c["title"],
                "links": c.get("links", []),
                "score": 0.72,
                "retrieval_method": "live_scrape",
            })
    return live_chunks


def _expand_linked_pages(seed_chunks: List[Dict], question: str, max_extra: int = 4) -> List[Dict]:
    """
    Graph-aware 1-hop expansion: follow `links` from top seed chunks
    to bring in connected MetaKGP pages (e.g., Society -> Student/Fest/Hall).
    """
    _load_local_chunks()
    if not _LOCAL_CACHE:
        return []

    tokens = _tokenize(question)
    seed_pages: Set[str] = {c.get("page_id", "").lower() for c in seed_chunks}
    candidate_links: List[str] = []

    for c in seed_chunks[:6]:
        for slug in c.get("links") or []:
            if slug.lower() not in seed_pages and slug not in candidate_links:
                candidate_links.append(slug)

    expanded: List[Dict] = []
    for slug in candidate_links:
        if len(expanded) >= max_extra:
            break
        linked_chunks = _LOCAL_CACHE.get(slug.lower()) or _LOCAL_CACHE.get(unquote(slug).lower())
        if not linked_chunks:
            continue

        # Pick the most relevant chunk from the linked page (or intro/Quick Facts)
        best = linked_chunks[0]
        best_overlap = -1
        for lc in linked_chunks:
            lc_text = f"{lc['title']} {lc['text']}".lower()
            overlap = sum(1 for t in tokens if t in lc_text)
            if overlap > best_overlap:
                best_overlap = overlap
                best = lc

        item = dict(best)
        item["score"] = 0.58 + min(0.2, best_overlap * 0.05)
        item["retrieval_method"] = "graph_hop"
        expanded.append(item)
        seed_pages.add(item["page_id"].lower())

    return expanded


def ask_question(question: str, top_n: int = 10, allow_live_fallback: bool = True) -> List[Dict]:
    """
    Retrieve top-N deduplicated, graph-enriched MetaKGP chunks for a query.
    """
    _load_local_chunks()
    candidates: List[Dict] = []

    # 1. Semantic retrieval from Pinecone
    try:
        query_vector = model.encode(question).tolist()
        results = index.query(
            vector=query_vector,
            top_k=max(top_n + 6, 15),
            include_metadata=True,
        )
        for match in results.get("matches", []):
            metadata = match.get("metadata", {})
            text = (metadata.get("text") or "").strip()
            if len(re.sub(r"[\[\]\d\s.,]", "", text)) < 12:
                continue
            source = metadata.get("source") or "https://wiki.metakgp.org"
            page = metadata.get("page") or "Unknown"
            page_slug = metadata.get("page_slug") or (source.split("/w/")[-1] if "/w/" in source else page.replace(" ", "_"))
            candidates.append({
                "chunk_id": match.get("id", ""),
                "source": source,
                "text": text,
                "page_id": page,
                "page_slug": page_slug,
                "title": metadata.get("title") or page,
                "links": metadata.get("links") or [],
                "score": float(match.get("score") or 0.0),
                "retrieval_method": "pinecone",
            })
    except Exception as e:
        print(f"Pinecone query warning: {e}")

    # 2. Local exact title + keyword retrieval (fixes semantic misses on tables/names)
    keyword_hits = _keyword_search_local(question, limit=10)
    candidates.extend(keyword_hits)

    # 3. Live MetaKGP scrape fallback if local/Pinecone results are weak or missing
    max_score = max((c["score"] for c in candidates), default=0.0)
    if allow_live_fallback and (not candidates or max_score < 0.52):
        live_hits = _live_search_and_scrape(question, limit=2)
        if live_hits:
            tokens = _tokenize(question)
            for lc in live_hits:
                lc_low = f"{lc['page_id']} {lc['title']} {lc['text']}".lower()
                overlap = sum(1 for t in tokens if t in lc_low)
                lc["score"] = min(0.95, 0.55 + overlap * 0.08)
            candidates.extend(live_hits)

    # 4. Deduplicate by normalized text snippet + (page, title)
    deduped: List[Dict] = []
    seen_text: Set[str] = set()
    seen_sections: Set[tuple] = set()

    candidates.sort(key=lambda x: x.get("score", 0.0), reverse=True)
    for c in candidates:
        text_fp = re.sub(r"\s+", " ", c["text"][:220].lower()).strip()
        sec_fp = (c.get("page_id", "").lower(), c.get("title", "").lower())
        if text_fp in seen_text or sec_fp in seen_sections:
            continue
        seen_text.add(text_fp)
        seen_sections.add(sec_fp)
        deduped.append(c)
        if len(deduped) >= max(top_n - 2, 6):
            break

    # 5. Graph-link 1-hop expansion for cross-page reasoning
    if deduped and len(deduped) < top_n:
        extra = _expand_linked_pages(deduped, question, max_extra=top_n - len(deduped))
        for e in extra:
            text_fp = re.sub(r"\s+", " ", e["text"][:220].lower()).strip()
            if text_fp not in seen_text:
                seen_text.add(text_fp)
                deduped.append(e)

    return deduped[:top_n]


if __name__ == "__main__":
    hits = ask_question("Who are the governors of Technology Literary Society?", top_n=8)
    for idx, h in enumerate(hits):
        print(f"[{idx}] ({h['retrieval_method']}, score={h['score']:.2f}) {h['page_id']} | {h['title']} -> {h['source']}")
