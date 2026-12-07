"""
Vector DB Indexer: Embeds scraped MetaKGP chunks using all-MiniLM-L6-v2
(with page + section title prepended for strong retrieval) and upserts to Pinecone.
"""

import os

os.environ.setdefault("USE_TF", "0")
os.environ.setdefault("TRANSFORMERS_NO_TF", "1")

import argparse
import json
from pathlib import Path
from dotenv import load_dotenv
from pinecone import Pinecone, ServerlessSpec
from sentence_transformers import SentenceTransformer

BASE_DIR = Path(__file__).resolve().parent
ROOT_DIR = BASE_DIR.parent
load_dotenv(ROOT_DIR / ".env")

KEY = os.getenv("PINECONE_API_KEY")
INDEX_NAME = "metakgp-wiki"


def get_pinecone_index():
    pc = Pinecone(api_key=KEY)
    if INDEX_NAME not in pc.list_indexes().names():
        pc.create_index(
            name=INDEX_NAME,
            dimension=384,
            metric="cosine",
            spec=ServerlessSpec(cloud="aws", region="us-east-1"),
        )
    return pc.Index(INDEX_NAME)


def run_db_filler(clear_first: bool = False, batch_size: int = 100):
    index = get_pinecone_index()
    model = SentenceTransformer("all-MiniLM-L6-v2")

    if clear_first:
        print("Clearing existing vectors in Pinecone namespace...")
        try:
            index.delete(delete_all=True)
        except Exception as e:
            print(f"Delete warning (index may already be empty): {e}")

    source_folder = ROOT_DIR / "all_chunks"
    chunk_files = sorted(f for f in os.listdir(source_folder) if f.endswith(".json"))

    all_vectors = []
    for filename in chunk_files:
        file_path = source_folder / filename
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                chunks = json.load(f)
        except Exception as e:
            print(f"Skipping unreadable file {filename}: {e}")
            continue

        valid_chunks = [c for c in chunks if (c.get("text") or "").strip()]
        if not valid_chunks:
            continue

        # Prepend page + section title so table/list chunks retrieve accurately
        embed_texts = [
            f"{c.get('page', '')} — {c.get('title', '')}\n{c['text']}"
            for c in valid_chunks
        ]
        embeddings = model.encode(embed_texts, show_progress_bar=False).tolist()

        for i, c in enumerate(valid_chunks):
            chunk_id = str(c.get("chunk_id") or f"{filename}_{i}")
            # Pinecone metadata limits string/list sizes cleanly
            links = [str(l) for l in (c.get("links") or [])[:20]]
            all_vectors.append({
                "id": chunk_id,
                "values": embeddings[i],
                "metadata": {
                    "text": c["text"][:8000],
                    "title": str(c.get("title", "Unknown"))[:300],
                    "page": str(c.get("page", "Unknown"))[:300],
                    "page_slug": str(c.get("page_slug", ""))[:300],
                    "source": str(c.get("source", "https://wiki.metakgp.org"))[:500],
                    "links": links,
                },
            })

    total_upserted = 0
    for start in range(0, len(all_vectors), batch_size):
        batch = all_vectors[start : start + batch_size]
        index.upsert(vectors=batch)
        total_upserted += len(batch)
        if total_upserted % 500 == 0 or total_upserted == len(all_vectors):
            print(f"Upserted {total_upserted}/{len(all_vectors)} vectors...")

    stats = index.describe_index_stats()
    print(f"Done! Total vectors in Pinecone '{INDEX_NAME}': {stats.get('total_vector_count')}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Embed and index scraped MetaKGP chunks into Pinecone")
    parser.add_argument("--clear", action="store_true", help="Clear existing Pinecone vectors before upserting")
    args = parser.parse_args()
    run_db_filler(clear_first=args.clear)
