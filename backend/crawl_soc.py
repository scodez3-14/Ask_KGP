"""
Crawler for MetaKGP Societies and Clubs category.
"""

from urllib.parse import urljoin
import requests
from bs4 import BeautifulSoup

BASE = "https://wiki.metakgp.org"
START = "/w/Category:Societies_and_clubs"
HEADERS = {"User-Agent": "AskKGP-MetaKGP-Bot/2.0 (DevSoc-GraphMind)"}


def get_soc_links() -> list[str]:
    """Return all society/club page URLs from Category:Societies_and_clubs."""
    session = requests.Session()
    session.headers.update(HEADERS)
    all_pages: list[str] = []
    next_page = START

    while next_page:
        url = urljoin(BASE, next_page)
        print(f"Fetching: {url}")
        try:
            res = session.get(url, timeout=20)
            res.raise_for_status()
        except requests.RequestException as e:
            print(f"Error fetching {url}: {e}")
            break

        soup = BeautifulSoup(res.text, "html.parser")
        pages_div = soup.find("div", id="mw-pages")
        if pages_div:
            for a in pages_div.find_all("a"):
                href = a.get("href")
                if href and "/w/" in href and "pagefrom" not in href and "Category:" not in href:
                    all_pages.append(urljoin(BASE, href))

            next_page = None
            for link in pages_div.find_all("a"):
                if "next page" in link.get_text().lower():
                    next_page = link.get("href")
                    break
        else:
            next_page = None

    return sorted(set(all_pages))


if __name__ == "__main__":
    pages = get_soc_links()
    for p in pages:
        print(p)
    print(f"\nTotal societies/pages found: {len(pages)}")
