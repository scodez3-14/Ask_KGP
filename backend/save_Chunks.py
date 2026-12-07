"""
Harvester pipeline: Crawls wiki.metakgp.org, scrapes HTML, chunks pages,
and saves structured JSON files into `<repo_root>/all_chunks/`.
"""

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import hashlib
import json
import os
from pathlib import Path
from urllib.parse import unquote

from crawl import get_all_pages
from GetChunks import chunk_metakgp_html
from scraper import fetch_page_with_url

BASE_DIR = Path(__file__).resolve().parent
ROOT_DIR = BASE_DIR.parent
CHUNK_DIR = ROOT_DIR / "all_chunks"
CHUNK_DIR.mkdir(parents=True, exist_ok=True)


def _safe_filename(page_slug: str) -> str:
    """Convert a wiki slug into a safe, <=200-byte filename without directory traversal."""
    clean = page_slug.replace("/", "__")
    if len(clean.encode("utf-8")) > 180:
        digest = hashlib.sha1(clean.encode("utf-8")).hexdigest()[:10]
        clean = clean[:140] + "_" + digest
    return clean


def scrape_one(url: str, refresh: bool = False) -> tuple[str, int, str]:
    """Scrape and chunk a single MetaKGP URL. Returns (page_id, chunk_count, status)."""
    page_id = url.split("/w/")[-1]
    file_path = CHUNK_DIR / f"{_safe_filename(page_id)}.json"

    if file_path.exists() and not refresh:
        return page_id, 0, "skipped"

    html, canonical_url = fetch_page_with_url(url)
    if not html:
        return page_id, 0, "empty"

    canonical_slug = canonical_url.split("/w/")[-1] if "/w/" in canonical_url else page_id
    page_title = unquote(canonical_slug).replace("_", " ")
    chunks = chunk_metakgp_html(html, page_title, source_url=canonical_url)

    if not chunks:
        return page_id, 0, "no_chunks"

    target_path = CHUNK_DIR / f"{_safe_filename(canonical_slug)}.json"
    with open(target_path, "w", encoding="utf-8") as f:
        json.dump(chunks, f, indent=2, ensure_ascii=False)

    # Remove stale redirect filename if canonical slug differed
    if target_path != file_path and file_path.exists():
        file_path.unlink()

    return canonical_slug, len(chunks), "saved"


def run_harvester(refresh: bool = False, limit: int = 0, workers: int = 6, specific_pages: list[str] | None = None):
    if specific_pages:
        all_urls = [
            p if p.startswith("http") else f"https://wiki.metakgp.org/w/{p.replace(' ', '_')}"
            for p in specific_pages
        ]
    else:
        print("Crawling wiki.metakgp.org for all non-redirect pages...")
        all_urls = get_all_pages()

    if limit > 0:
        all_urls = all_urls[:limit]

    print(f"Processing {len(all_urls)} pages (refresh={refresh}, workers={workers})...")
    saved_count = 0
    skipped_count = 0
    empty_count = 0

    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(scrape_one, url, refresh): url for url in all_urls}
        for i, fut in enumerate(as_completed(futures), 1):
            page_id, n_chunks, status = fut.result()
            if status == "saved":
                saved_count += 1
            elif status == "skipped":
                skipped_count += 1
            else:
                empty_count += 1

            if i % 100 == 0 or i == len(all_urls):
                print(f"[{i}/{len(all_urls)}] saved={saved_count}, skipped={skipped_count}, empty={empty_count}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Scrape MetaKGP pages into JSON chunks")
    parser.add_argument("--refresh", action="store_true", help="Re-scrape existing pages")
    parser.add_argument("--limit", type=int, default=0, help="Max pages to process (0 = all)")
    parser.add_argument("--workers", type=int, default=6, help="Concurrent fetch workers")
    parser.add_argument("--pages", nargs="*", help="Specific page slugs or URLs to scrape")
    args = parser.parse_args()

    run_harvester(
        refresh=args.refresh,
        limit=args.limit,
        workers=args.workers,
        specific_pages=args.pages,
    )
