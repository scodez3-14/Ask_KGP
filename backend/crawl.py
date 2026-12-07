"""
Crawler for wiki.metakgp.org.

Discovers all non-redirect main-namespace wiki pages via the MediaWiki API
(with automatic HTML Special:AllPages fallback) and retries transient timeouts.
"""

import re
import time
from urllib.parse import quote, urljoin
import requests
from bs4 import BeautifulSoup

BASE = "https://wiki.metakgp.org"
API_URL = f"{BASE}/api.php"
START = "/w/Special:AllPages"

HEADERS = {
    "User-Agent": "AskKGP-MetaKGP-Bot/2.0 (DevSoc-GraphMind)"
}

# Skip individual course-code syllabus pages (e.g. AE21001:_Introduction...) unless requested
COURSE_PATTERN = re.compile(r"(?:^|/)[A-Z]{2}\d{5}[_ :].*")


def _get_with_retry(session: requests.Session, url: str, params=None, retries: int = 3, timeout: int = 25):
    """GET request with exponential backoff for transient MetaKGP timeouts."""
    for attempt in range(retries):
        try:
            res = session.get(url, params=params, timeout=timeout)
            res.raise_for_status()
            return res
        except requests.RequestException as exc:
            if attempt == retries - 1:
                raise exc
            time.sleep(1.5 * (attempt + 1))


def get_all_pages_api(include_courses: bool = False) -> list[str]:
    """Fetch all non-redirect main-namespace URLs via MediaWiki API."""
    session = requests.Session()
    session.headers.update(HEADERS)

    all_pages: list[str] = []
    apcontinue = None

    while True:
        params = {
            "action": "query",
            "list": "allpages",
            "apnamespace": 0,
            "apfilterredir": "nonredirects",
            "aplimit": 200,
            "format": "json",
        }
        if apcontinue:
            params["apcontinue"] = apcontinue

        res = _get_with_retry(session, API_URL, params=params)
        data = res.json()
        pages = data.get("query", {}).get("allpages", [])

        for page in pages:
            title = page.get("title", "")
            if not title:
                continue
            slug = quote(title.replace(" ", "_"), safe="/():,'-!~")
            if not include_courses and COURSE_PATTERN.match(slug):
                continue
            all_pages.append(f"{BASE}/w/{slug}")

        if "continue" in data and "apcontinue" in data["continue"]:
            apcontinue = data["continue"]["apcontinue"]
        else:
            break

    return sorted(set(all_pages))


def get_all_pages_html(include_courses: bool = False) -> list[str]:
    """Fallback HTML crawler via Special:AllPages."""
    session = requests.Session()
    session.headers.update(HEADERS)

    all_pages: list[str] = []
    next_page = START

    while next_page:
        url = urljoin(BASE, next_page)
        print(f"Fetching: {url}")
        try:
            res = _get_with_retry(session, url)
        except requests.RequestException as e:
            print(f"Error fetching {url}: {e}")
            break

        soup = BeautifulSoup(res.text, "html.parser")
        links = soup.select("ul.mw-allpages-chunk li a")

        for a in links:
            # Skip redirect entries in Special:AllPages
            if "mw-redirect" in (a.get("class") or []):
                continue
            href = a.get("href")
            if not href or href.startswith("/w/:") or ":" in href.split("/w/")[-1].split("_")[0]:
                # Keep titles with ':' only if not Special:/File:/Category: namespaces
                if any(href.startswith(f"/w/{ns}:") for ns in ("Special", "File", "Category", "Template", "Talk", "User", "Help", "MediaWiki")):
                    continue
            if not include_courses and COURSE_PATTERN.search(href):
                continue
            all_pages.append(urljoin(BASE, href))

        nav_div = soup.select_one("div.mw-allpages-nav")
        next_link = None
        if nav_div:
            for link in nav_div.find_all("a"):
                if "Next page" in link.get_text() or (link.get("title") and "Next page" in link.get("title")):
                    next_link = link.get("href")
                    break
        next_page = next_link

    return sorted(set(all_pages))


def get_all_pages(include_courses: bool = False) -> list[str]:
    """Discover all MetaKGP wiki pages using MediaWiki API with HTML fallback."""
    try:
        pages = get_all_pages_api(include_courses=include_courses)
        if pages:
            return pages
    except Exception as e:
        print(f"API crawl failed ({e}), falling back to HTML Special:AllPages...")
    return get_all_pages_html(include_courses=include_courses)


if __name__ == "__main__":
    discovered = get_all_pages()
    print(f"Total pages found: {len(discovered)}")
