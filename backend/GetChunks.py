"""
HTML-to-Chunk parser for MetaKGP wiki pages.

Extracts:
  - Quick-facts infoboxes
  - Section-scoped chunks (preserving table rows and bullet lists)
  - Internal MetaKGP hyperlinks (`links`) per chunk for Graph of Thoughts cross-page traversal
  - Deterministic chunk IDs and verified wiki.metakgp.org source URLs on EVERY chunk
"""

import hashlib
import re
from typing import List, Dict
from urllib.parse import unquote
from bs4 import BeautifulSoup

MAX_CHUNK_CHARS = 1600
SKIP_LINK_PREFIXES = (
    "Special:",
    "File:",
    "Category:",
    "Template:",
    "Talk:",
    "User:",
    "Help:",
    "MediaWiki:",
    "MetaKGP:",
)


def get_clean_text(element) -> str:
    """Extract text and clean wiki-specific artifacts like [1] or [edit]."""
    if not element:
        return ""
    text = element.get_text(" ", strip=True)
    text = re.sub(r"\[\d+\]|\[edit\]|\[citation needed\]", "", text)
    return re.sub(r"\s+", " ", text).strip()


def extract_internal_links(element, self_slug: str = "") -> List[str]:
    """Extract unique internal /w/<Page_Slug> targets from an HTML element."""
    if not element:
        return []
    links: List[str] = []
    seen = set()
    for a in element.find_all("a", href=True):
        href = a["href"]
        if not href.startswith("/w/"):
            continue
        slug = href.split("/w/", 1)[1].split("#", 1)[0].split("?", 1)[0].strip()
        if not slug or any(slug.startswith(prefix) for prefix in SKIP_LINK_PREFIXES):
            continue
        if "action=edit" in href or "redlink=1" in href:
            continue
        if slug == self_slug or slug in seen:
            continue
        seen.add(slug)
        links.append(slug)
    return links[:25]


def format_node(elem) -> str:
    """Convert HTML tables, lists, and blocks into clean readable text."""
    if elem.name == "table":
        rows = []
        for tr in elem.find_all("tr"):
            cells = [get_clean_text(td) for td in tr.find_all(["td", "th"]) if td.get_text().strip()]
            if cells:
                rows.append(" | ".join(cells))
        return "\n".join(rows)

    if elem.name in ["ul", "ol"]:
        items = [f"• {get_clean_text(li)}" for li in elem.find_all("li", recursive=False)]
        return "\n".join(item for item in items if len(item) > 2)

    return get_clean_text(elem)


def _split_long_text(text: str, max_chars: int = MAX_CHUNK_CHARS) -> List[str]:
    """Split oversized sections along line boundaries without losing lines."""
    if len(text) <= max_chars:
        return [text]
    parts: List[str] = []
    current: List[str] = []
    current_len = 0
    for line in text.split("\n"):
        if current and current_len + len(line) + 1 > max_chars:
            parts.append("\n".join(current))
            current = [line]
            current_len = len(line)
        else:
            current.append(line)
            current_len += len(line) + 1
    if current:
        parts.append("\n".join(current))
    return parts


def _make_chunk(page_name: str, page_slug: str, title: str, text: str, source_url: str, links: List[str], idx: int) -> Dict:
    digest = hashlib.sha1(f"{page_slug}::{title}::{idx}".encode("utf-8")).hexdigest()[:12]
    safe_prefix = re.sub(r"[^a-zA-Z0-9_-]", "", page_slug)[:24] or "page"
    return {
        "chunk_id": f"{safe_prefix}_{digest}",
        "title": title,
        "text": text,
        "page": page_name,
        "page_slug": page_slug,
        "source": source_url,
        "links": links,
    }


def chunk_metakgp_html(html: str, page_name: str, source_url: str = "") -> List[Dict]:
    """Parse MetaKGP HTML into structured, link-enriched chunks."""
    soup = BeautifulSoup(html, "html.parser")
    content = soup.find("div", class_="mw-parser-output") or soup.find("div", id="mw-content-text") or soup

    page_slug = source_url.split("/w/")[-1] if "/w/" in source_url else page_name.replace(" ", "_")
    clean_page_name = unquote(page_name).replace("_", " ")
    if not source_url:
        source_url = f"https://wiki.metakgp.org/w/{page_slug}"

    chunks: List[Dict] = []
    chunk_counter = 0

    infobox = content.find("table", class_="infobox")
    if infobox:
        info_text = format_node(infobox)
        info_links = extract_internal_links(infobox, self_slug=page_slug)
        if info_text.strip():
            chunks.append(
                _make_chunk(
                    page_name=clean_page_name,
                    page_slug=page_slug,
                    title=f"{clean_page_name} - Quick Facts",
                    text=info_text,
                    source_url=source_url,
                    links=info_links,
                    idx=chunk_counter,
                )
            )
            chunk_counter += 1
        infobox.decompose()

    current_title = clean_page_name
    current_buffer: List[str] = []
    current_links: List[str] = []

    def flush_buffer():
        nonlocal chunk_counter, current_buffer, current_links
        if not current_buffer:
            return
        combined = "\n".join(current_buffer).strip()
        if len(combined) < 15:
            current_buffer = []
            current_links = []
            return
        dedup_links = list(dict.fromkeys(current_links))[:20]
        for part in _split_long_text(combined):
            chunks.append(
                _make_chunk(
                    page_name=clean_page_name,
                    page_slug=page_slug,
                    title=current_title,
                    text=part,
                    source_url=source_url,
                    links=dedup_links,
                    idx=chunk_counter,
                )
            )
            chunk_counter += 1
        current_buffer = []
        current_links = []

    for elem in content.find_all(recursive=False):
        classes = elem.get("class") or []
        is_header = elem.name in ["h1", "h2", "h3", "h4", "h5", "h6"] or "mw-heading" in classes

        if is_header:
            flush_buffer()
            header_tag = elem if elem.name in ["h1", "h2", "h3", "h4", "h5", "h6"] else elem.find(["h1", "h2", "h3", "h4", "h5", "h6"])
            parsed_title = get_clean_text(header_tag) if header_tag else "Section"
            current_title = parsed_title or "Section"
        else:
            # Skip References / Archives / External links noise if empty or tiny
            text = format_node(elem)
            if text and len(text) > 5:
                current_buffer.append(text)
                current_links.extend(extract_internal_links(elem, self_slug=page_slug))

    flush_buffer()
    return chunks
