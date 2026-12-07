# AskKGP (GraphMind) — MetaKGP Wiki AI Assistant

A conversational AI that answers questions **strictly using data scraped from `wiki.metakgp.org`**, combining **Hybrid Retrieval + Graph-Link Expansion**, **Graph of Thoughts (GoT)** reasoning, and **Mixture of Experts (MoE)** verification to detect and block hallucinations.

## 👥 Team Members
* Member 1: Santu Das — [https://github.com/scodez3-14](https://github.com/scodez3-14)
* Member 2: [Name] - [GitHub Profile]
* Member 3: [Name] - [GitHub Profile]
* Member 4: [Name] - [GitHub Profile]

## 🔗 Project Links
* **Demo Video:** [Link to YouTube/Loom (3-5 mins)]
* **Hosted Demo:** [Optional: Link to live app]

---

## 🤖 Technical Implementation

### 1. Data Pipeline (Scraping & Indexing)
* **Tools Used:** BeautifulSoup4, Requests, MediaWiki API, Sentence-Transformers (`all-MiniLM-L6-v2`), Pinecone
* **Strategy:**
  1. `backend/crawl.py` — Crawls `wiki.metakgp.org` via MediaWiki `allpages` API (`apfilterredir=nonredirects`) with automatic HTML `Special:AllPages` fallback to eliminate redirect duplicates.
  2. `backend/crawl_soc.py` — Crawls `Category:Societies_and_clubs`.
  3. `backend/scraper.py` — Fetches page HTML cleanly, resolves canonical URLs, strips boilerplate (`printfooter`, `mw-editsection`, `toc`, `navbox`), and automatically falls back to MediaWiki `action=parse` on HTTP 500/timeouts.
  4. `backend/GetChunks.py` — Parses infoboxes, tables, lists, and sections into deterministic chunks, preserving exact `wiki.metakgp.org/w/...` URLs and internal `/w/...` hyperlinks (`links`) on every chunk.
  5. `backend/save_Chunks.py` — Concurrent harvester storing structured JSONs in `all_chunks/`.
  6. `backend/make_db.py` — Embeds `page — title + text` with `all-MiniLM-L6-v2` (384-dim, cosine similarity) and upserts to Pinecone (`metakgp-wiki`).
* **Hybrid Retrieval (`backend/ask_wiki.py`):** Combines Pinecone semantic search, local page-title + keyword matching, deduplication, 1-hop wiki hyperlink graph expansion, and optional live `wiki.metakgp.org` scrape fallback.

### 2. Graph of Thoughts (GoT)
* **Reasoning Model (`backend/got/engine.py`):**
  - **Nodes (`ThoughtNode`):** Key sentence-level facts extracted from retrieved wiki chunks.
  - **Edges (`ThoughtEdge`):**
    - `elaborates`: sequential intra-page fact connections
    - `hyperlinks`: explicit `/w/...` hyperlink edges extracted from scraped HTML
    - `cross-references`: textual entity co-mentions across different MetaKGP pages
  - **Paths (`ReasoningPath`):** Generates 3 distinct reasoning paths per query (*Direct Synthesis*, *Cross-Page Graph Path*, *Temporal & Fact Audit*) grounded in the graph connections.

### 3. Mixture of Experts (MoE) Verification
Each reasoning path is audited in parallel by 3 independent experts (`backend/MoE/`):

| Expert | File | Verification Check |
|---|---|---|
| **Source Matcher** | `Source_master.py` | Verifies every claim is strictly supported by cited chunks and addresses the question. |
| **Hallucination Hunter** | `hallucinate_hunter.py` | Detects any invented names, dates, numbers, or unstated details. |
| **Logic Expert** | `logic_expert.py` | Audits causal relationships, temporal accuracy (e.g., latest academic year), and logical validity. |

Only paths passing **all 3 experts** are eligible. If no path passes verification (or the topic is absent from MetaKGP), the system strictly abstains (*"I don't know..."*) and surfaces the blocked MoE audit trail.

---

## 🏗️ Architecture

```
User Query
    │
    ▼
┌──────────────────────────────────────────────────────────┐
│ 1. Hybrid Retrieval + 1-Hop Link Expansion (ask_wiki.py) │
└──────────────────────────┬───────────────────────────────┘
                           ▼
┌──────────────────────────────────────────────────────────┐
│ 2. Graph of Thoughts (got/engine.py)                     │
│    Nodes + Edges (elaborates / hyperlinks / cross-refs)  │
│    → 3 Distinct Reasoning Paths                          │
└──────────────────────────┬───────────────────────────────┘
                           ▼
┌──────────────────────────────────────────────────────────┐
│ 3. Parallel MoE Verification (Get_ans.py + MoE/)         │
│    Source Matcher + Hallucination Hunter + Logic Expert  │
└──────────────────────────┬───────────────────────────────┘
                           ▼
     Verified Answer (or Strict Abstention)
     + Interactive Graph Visualization + MetaKGP Sources
```

---

## 📊 Setup Instructions

### Prerequisites
- Python 3.10+
- Node.js 18+
- Pinecone API key
- Groq API key

### Environment Variables
Create a `.env` file in the repository root:
```env
GROQ_API_KEY=your_groq_api_key
PINECONE_API_KEY=your_pinecone_api_key
GROQ_MODEL=qwen/qwen3.8-27b
NEXT_PUBLIC_BACKEND_URL=http://localhost:8000
```

### How to Run Scraper & Indexer
```bash
pip install -r requirements.txt
cd backend
python save_Chunks.py --refresh   # Crawl & scrape wiki.metakgp.org into ../all_chunks
python make_db.py --clear         # Embed chunks and index into Pinecone
```

### How to Run Backend
```bash
cd backend
python main.py                    # Starts Flask API on http://localhost:8000
```

### How to Run Frontend
```bash
cd my-app
npm install
npm run dev                       # Starts Next.js UI on http://localhost:3000
```

---

## 📸 Screenshots
* Chat Interface with MoE Verification & Citations
* Interactive Graph of Thoughts Visualization
