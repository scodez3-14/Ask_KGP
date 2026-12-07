# AskKGP Backend — Technical Deep Dive

The `backend/` directory implements the complete **Data Ingestion**, **Hybrid + Graph Retrieval**, **Graph of Thoughts (GoT)** reasoning, **Mixture of Experts (MoE)** verification, and **Flask HTTP API** for AskKGP (GraphMind).

---

## 1. Directory & Module Map

```
backend/
├── main.py                  # Flask app entrypoint (port 8000, CORS enabled)
├── routes/
│   └── chat.py              # HTTP routes: GET /health, POST /chat
├── crawl.py                 # MediaWiki API + HTML Special:AllPages crawler
├── crawl_soc.py             # Societies & Clubs category crawler
├── scraper.py               # Thread-safe page fetcher (action=parse + HTML fallback)
├── GetChunks.py             # HTML parser, section chunker, internal link extractor
├── save_Chunks.py           # Concurrent harvester -> ../all_chunks/*.json
├── make_db.py               # SentenceTransformer embedder + Pinecone upserter
├── ask_wiki.py              # Hybrid search (Pinecone + local BM25-lite + 1-hop graph + live scrape)
├── llm_client.py            # Shared Groq JSON client with reasoning_effort & 429 fallback
├── got/
│   └── engine.py            # Graph of Thoughts (ThoughtNode, ThoughtEdge, 3 ReasoningPaths)
├── MoE/
│   ├── Source_master.py     # Expert 1: Grounding & question-relevance checker
│   ├── hallucinate_hunter.py# Expert 2: Unstated entity/date/number detector
│   └── logic_expert.py      # Expert 3: Causal & temporal logic auditor
└── Get_ans.py               # End-to-end orchestrator + parallel MoE + strict abstention
```

---

## 2. Phase 1: Offline Data Pipeline (Scraping & Indexing)

### Step A — Page Discovery (`crawl.py`, `crawl_soc.py`)
* `get_all_pages()` calls `get_all_pages_api()` against `https://wiki.metakgp.org/api.php` with `action=query`, `list=allpages`, `apnamespace=0`, `apfilterredir=nonredirects`, `aplimit=200`.
* Filtering out redirects (`apfilterredir=nonredirects`) avoids duplicate pages (e.g., `TSG`, `Gymkhana`, `Technology_Students'_Gymkhana`).
* Individual course-code syllabus pages matching `COURSE_PATTERN` (`[A-Z]{2}\d{5}[_ :].*`) are skipped unless `include_courses=True`.
* If the API fails, `get_all_pages_html()` falls back to paginating `/w/Special:AllPages`.

### Step B — Resilient HTML Scraping (`scraper.py`)
* Uses `threading.local()` so each worker thread maintains its own `requests.Session()`.
* `fetch_page_with_url(url)` queries `api.php?action=parse&redirects=1&prop=text&format=json` first—this bypasses MediaWiki skin PHP 500 errors on certain pages (such as `Ambar`) and resolves redirects to their canonical title.
* If `action=parse` fails, it falls back to fetching `/w/<slug>` directly.
* `_clean_content_html()` extracts `#mw-content-text` / `.mw-parser-output` and strips `.printfooter`, `.mw-editsection`, `#toc`/`.toc`, `.navbox`, `.sistersitebox`, `.catlinks`, `<script>`, `<style>`, and `<noscript>`.

### Step C — Section Chunking & Link Extraction (`GetChunks.py`)
* `chunk_metakgp_html(html, page_name, source_url)` splits a page into:
  1. **Infobox chunk** (`table.infobox`, titled `<Page> - Quick Facts`).
  2. **Section chunks** split on `h1..h6` / `.mw-heading`, converting `<table>` rows into pipe-delimited text (`A | B | C`) and `<ul>`/`<ol>` items into `• item` lines.
* Oversized sections (> `MAX_CHUNK_CHARS = 1600`) are split along newline boundaries by `_split_long_text()`.
* `extract_internal_links()` captures up to 25 internal `/w/<Page_Slug>` links per section (excluding `Special:`, `File:`, `Category:`, `Template:`, etc.) and stores them in `links`.
* Every chunk gets:
  * Deterministic ASCII-safe `chunk_id` (`<safe_prefix>_<sha1[:12]>`) so re-scrapes overwrite cleanly in Pinecone instead of duplicating vectors.
  * Verified `source` URL (`https://wiki.metakgp.org/w/<page_slug>`).

### Step D — Harvesting & Vector Indexing (`save_Chunks.py`, `make_db.py`)
* `save_Chunks.py` runs `scrape_one()` across a `ThreadPoolExecutor`, writing JSON files to `<repo_root>/all_chunks/` using `_safe_filename()` (capped under 200 bytes to avoid `ENAMETOOLONG` on long URL-encoded slugs).
* `make_db.py` sets `USE_TF=0` and `TRANSFORMERS_NO_TF=1` before importing `SentenceTransformer("all-MiniLM-L6-v2")` (384 dimensions).
* **Contextual Embedding:** Each vector embeds `"{page} — {title}\n{text}"` (not just raw body text), so section tables like *Technology Literary Society — Governors* match queries accurately, while storing clean `text`, `title`, `page`, `page_slug`, `source`, and `links` in Pinecone metadata.
* Vectors are upserted in batches of `100` to the Pinecone serverless index `metakgp-wiki` (cosine metric).

---

## 3. Phase 2: Runtime Query Pipeline (`ask_kgp_with_got`)

When `POST /chat` receives `{"message": "..."}`, `routes/chat.py` invokes `ask_kgp_with_got(question)` in `Get_ans.py`:

### Step 1 — Hybrid Retrieval & 1-Hop Graph Expansion (`ask_wiki.py`)
`ask_question(question, top_n=10)` runs up to 5 stages:
1. **Semantic Search:** Encodes the query with `all-MiniLM-L6-v2` and queries Pinecone (`top_k=max(top_n + 6, 15)`).
2. **Local Keyword + Title Scoring:** `_keyword_search_local()` scans the cached `all_chunks/` in memory, weighting exact page-name hits (`+6.0`), section title hits (`+3.5`), page title hits (`+2.0`), and body hits (`+0.9`). Trivial citation-only chunks (`[1] [2] [3]`) are filtered out.
3. **Live MetaKGP Fallback:** If local + Pinecone max score `< 0.52` (or empty), `_live_search_and_scrape()` queries `wiki.metakgp.org/api.php?action=query&list=search` and scrapes/chunks the top 2 matching live pages on the fly.
4. **Deduplication:** Removes duplicate text fingerprints and duplicate `(page_id, title)` pairs.
5. **1-Hop Graph Expansion:** `_expand_linked_pages()` inspects the `links` metadata on the top 6 chunks and pulls relevant chunks from connected MetaKGP pages (tagged `retrieval_method: "graph_hop"`), enabling multi-hop cross-page reasoning.

### Step 2 — Graph of Thoughts (`got/engine.py`)
`run_got_pipeline(question, chunks, client)` constructs a `ThoughtGraph`:
1. **`ThoughtNode` Extraction (`extract_facts_from_chunks`):** Splits each chunk into up to 4 concise sentence-level fact nodes (capped at 260 chars each).
2. **`ThoughtEdge` Construction (`build_edges`):**
   * `elaborates` (`weight=0.8`): sequential fact nodes within the same wiki page.
   * `hyperlinks` (`weight=1.0`): directed edges derived from scraped `/w/...` HTML links between pages.
   * `cross-references` (`weight=0.9`): regex word-boundary entity mentions across different pages (min page-name length 4).
3. **3-Path Reasoning (`generate_reasoning_paths`):** Summarizes cross-page edges + numbered chunks into `openai/gpt-oss-120b` (`GOT_MODEL`) to produce 3 distinct `ReasoningPath` JSON objects:
   * `Path A: Direct Synthesis`
   * `Path B: Cross-Page Graph Path`
   * `Path C: Temporal & Fact Audit`

### Step 3 — Parallel MoE Verification (`Get_ans.py`, `MoE/`, `llm_client.py`)
Every non-abstaining path is audited concurrently across 3 experts using `ThreadPoolExecutor`:
* **Source Matcher (`MoE/Source_master.py`, default `qwen/qwen3.8-27b`):** Checks `verify_grounding(question, cited_chunks, answer)` → verifies every claim appears in the cited chunks and answers the question.
* **Hallucination Hunter (`MoE/hallucinate_hunter.py`, default `openai/gpt-oss-20b`):** Checks `detect_hallucinations(cited_chunks, answer)` → flags any unstated person names, dates, numbers, or facts (`hallucinations_found`).
* **Logic Expert (`MoE/logic_expert.py`, default `openai/gpt-oss-120b`):** Checks `audit_logic(cited_chunks, answer, question)` → audits relationship direction, contradictions, and temporal accuracy (`logic_valid`, `confidence_score`).

Routing across independent Groq models (`llm_client.py`) avoids single-model output-token rate limits (e.g., `qwen/qwen3.8-27b`'s 1,000 OTPM cap), applies `reasoning_effort="low"` for `openai/gpt-oss-*` models, and automatically retries/falls back across `FALLBACK_MODELS` on HTTP `429` or JSON errors.

### Step 4 — Selection or Strict Abstention (`Get_ans.py`)
A `ReasoningPath` passes **only** if:
```python
grounding["grounded"] and not hallucination["hallucinations_found"] and logic["logic_valid"]
```
* **If ≥ 1 path passes:** Selects the verified path with the highest combined `(path.confidence + logic.confidence_score) / 2` (`status: "VERIFIED"`).
* **If all paths abstain:** Returns `"I don't know — the scraped wiki.metakgp.org pages do not contain enough information..."` (`status: "NO_DATA"`).
* **If paths attempted answers but failed MoE:** Strictly blocks the unverified text and returns `"I don't know — none of the generated reasoning paths passed all Mixture of Experts verification checks..."` (`status: "HALLUCINATED"`), while still returning the rejected paths and graph in the audit payload for transparency.

---

## 4. HTTP API (`routes/chat.py`, `main.py`)

* **`GET /health`**
  Returns `{ "status": "ok", "model": "<GROQ_MODEL>", "vectors": <pinecone_vector_count> }`.
* **`POST /chat`**
  Request: `{ "message": "Who are the current governors of the Technology Literary Society?" }`  
  Response:
  ```json
  {
    "answer": "...",
    "status": "VERIFIED | HALLUCINATED | NO_DATA | ERROR",
    "reasoning_steps": [...],
    "paths": [...],
    "graph": { "nodes": [...], "edges": [...], "paths": [...] },
    "sources": [...]
  }
  ```

---

## 5. Environment Variables & Commands

Required in `<repo_root>/.env`:
```env
GROQ_API_KEY=...
PINECONE_API_KEY=...
```
Optional model overrides: `GROQ_MODEL`, `GOT_MODEL`, `SOURCE_EXPERT_MODEL`, `HALLUCINATION_EXPERT_MODEL`, `LOGIC_EXPERT_MODEL`, `PORT` (default `8000`).

```bash
# 1. Scrape wiki.metakgp.org (or --refresh to re-fetch existing pages)
cd /home/santu/OnlyMeta/backend
python3 save_Chunks.py

# 2. Rebuild Pinecone vector index
python3 make_db.py --clear

# 3. Start Flask API server
python3 main.py
```
