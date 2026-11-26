import time
import requests
from pathlib import Path
from urllib.parse import urlparse, urljoin
from bs4 import BeautifulSoup

HEADERS = {
    "User-Agent": "FlyRankInternshipA9/1.0 (+https://github.com/VictortheGreat7/flyrank-python-scraper)"
}
CACHE_DIR = Path(__file__).resolve().parent.parent / "cache"
CACHE_DIR.mkdir(parents=True, exist_ok=True)
START_URL = "https://books.toscrape.com/catalogue/page-1.html"
MAX_PAGES = 3
DELAY_SECONDS = 0.6


def cache_path_for(url):
    path = urlparse(url).path.strip("/")
    return CACHE_DIR / (path.replace("/", "__") or "index")

def fetch_page(url):
    cache_path = cache_path_for(url)
    if cache_path.exists() and cache_path.stat().st_size > 0:
        return cache_path.read_text(encoding="utf-8")

    response = requests.get(url, headers=HEADERS, timeout=10)
    if response.status_code != 200:
        raise RuntimeError(f"Fetch failed: {response.status_code} for {url}")

    response.encoding = "utf-8"
    html = response.text

    tmp_path = cache_path.with_suffix(".tmp")
    tmp_path.write_text(html, encoding="utf-8")
    tmp_path.replace(cache_path)

    time.sleep(DELAY_SECONDS)
    return html

def discover_book_urls():
    page_url = START_URL
    pages = 0
    discovered = []
    while page_url and pages < MAX_PAGES:
        soup = BeautifulSoup(fetch_page(page_url), "html.parser")
        pages += 1
        for a in soup.select("article.product_pod h3 a"):
            discovered.append(urljoin(page_url, a["href"]))
        next_a = soup.select_one("li.next a")
        if next_a:
            page_url = urljoin(page_url, next_a["href"])
        else:
            page_url = None

    unique = list(dict.fromkeys(discovered))
    print(f"catalogue_pages={pages}, discovered={len(discovered)}, unique_urls={len(unique)}")
    return unique

    

def main():
    discover_book_urls()


if __name__ == "__main__":
    main()
