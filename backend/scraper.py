"""
Scraper for wiki.metakgp.org pages.

Uses thread-local requests.Session objects for safe concurrency,
fetches via MediaWiki `action=parse` API (fast, immune to skin 500 errors)
with HTML `/w/<slug>` fallback, and cleans MediaWiki boilerplate.
"""

import threading
import time
from typing import Tuple
from urllib.parse import quote, unquote
import requests
from bs4 import BeautifulSoup

BASE = "https://wiki.metakgp.org"
API_URL = f"{BASE}/api.php"

HEADERS = {
    "User-Agent": "AskKGP-MetaKGP-Bot/2.0 (DevSoc-GraphMind)"
}

_thread_local = threading.local()


def _get_session() -> requests.Session:
    session = getattr(_thread_local, "session", None)
    if session is None:
        session = requests.Session()
        session.headers.update(HEADERS)
        _thread_local.session = session
    return session


def _clean_content_html(raw_html: str) -> str:
    soup = BeautifulSoup(raw_html, "html.parser")
    content_element = (
        soup.find("div", id="mw-content-text")
        or soup.find("div", class_="mw-parser-output")
        or soup
    )

    for extra in content_element.find_all(
        ["div", "table", "span", "script", "style"],
        class_=[
            "printfooter",
            "mw-editsection",
            "toc",
            "navbox",
            "sistersitebox",
            "catlinks",
        ],
    ):
        extra.decompose()

    for tag in content_element.find_all(["script", "style", "noscript"]):
        tag.decompose()

    toc_id = content_element.find(id="toc")
    if toc_id:
        toc_id.decompose()

    return str(content_element)


def _fetch_via_parse_api(page_slug: str, timeout: int = 20) -> Tuple[str, str]:
    """Fetch parsed page HTML cleanly via MediaWiki action=parse API."""
    page_title = unquote(page_slug).replace("_", " ")
    session = _get_session()
    try:
        res = session.get(
            API_URL,
            params={
                "action": "parse",
                "page": page_title,
                "redirects": 1,
                "prop": "text",
                "format": "json",
            },
            timeout=timeout,
        )
        res.raise_for_status()
        data = res.json()
        parse_obj = data.get("parse")
        if not parse_obj:
            return "", f"{BASE}/w/{page_slug}"
        resolved_title = parse_obj.get("title", page_title)
        resolved_slug = quote(resolved_title.replace(" ", "_"), safe="/():,'-!~")
        canonical_url = f"{BASE}/w/{resolved_slug}"
        raw_html = parse_obj.get("text", {}).get("*", "")
        if not raw_html:
            return "", canonical_url
        return _clean_content_html(raw_html), canonical_url
    except Exception:
        return "", f"{BASE}/w/{page_slug}"


def fetch_page_with_url(url: str, retries: int = 1, timeout: int = 20) -> Tuple[str, str]:
    """
    Fetch a MetaKGP wiki page and return (cleaned_html, canonical_url).
    Uses MediaWiki action=parse first (immune to skin 500s) and falls back to HTML `/w/<slug>`.
    """
    page_slug = url.split("/w/")[-1] if "/w/" in url else ""
    if page_slug:
        html, canonical_url = _fetch_via_parse_api(page_slug, timeout=timeout)
        if html:
            return html, canonical_url

    session = _get_session()
    for attempt in range(retries + 1):
        try:
            res = session.get(url, timeout=timeout, allow_redirects=True)
            if res.status_code == 404 or res.status_code >= 500:
                return "", url
            res.raise_for_status()

            canonical_url = res.url
            soup = BeautifulSoup(res.text, "html.parser")
            canonical_tag = soup.find("link", rel="canonical")
            if canonical_tag and canonical_tag.get("href"):
                canonical_url = canonical_tag["href"]

            content_element = soup.find("div", id="mw-content-text")
            if content_element:
                return _clean_content_html(str(content_element)), canonical_url
            return "", canonical_url

        except requests.RequestException:
            if attempt < retries:
                time.sleep(0.8 * (attempt + 1))

    return "", url


def fetch_page(url: str) -> str:
    """Backward-compatible wrapper returning cleaned HTML for a MetaKGP URL."""
    html, _ = fetch_page_with_url(url)
    return html


def fetch_page_title_and_html(page_slug_or_title: str) -> Tuple[str, str, str]:
    """
    Fetch a specific MetaKGP page by slug or title.
    Returns (page_title, cleaned_html, canonical_url).
    """
    slug = page_slug_or_title.strip().replace(" ", "_")
    url = f"{BASE}/w/{slug}"
    html, canonical_url = fetch_page_with_url(url)
    if not html:
        return page_slug_or_title.replace("_", " "), "", canonical_url
    title = canonical_url.split("/w/")[-1].replace("_", " ") if "/w/" in canonical_url else page_slug_or_title.replace("_", " ")
    return title, html, canonical_url


if __name__ == "__main__":
    sample_html, resolved = fetch_page_with_url("https://wiki.metakgp.org/w/Ambar")
    print(f"Fetched {resolved}, HTML length: {len(sample_html)}")
