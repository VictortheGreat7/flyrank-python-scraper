import requests
from pathlib import Path

HEADERS = {
    "User-Agent": "FlyRankInternshipA9/1.0 (+https://github.com/VictortheGreat7/flyrank-python-scraper)"
}
CACHE_DIR = Path(__file__).resolve().parent.parent / "cache"
CACHE_DIR.mkdir(parents=True, exist_ok=True)


def fetch_page(url, cache_path):
    if cache_path.exists() and cache_path.stat().st_size > 0:
        html = cache_path.read_text(encoding="utf-8")
        print(f"CACHE HIT {cache_path.name} ({len(html)} chars)")
        return html

    response = requests.get(url, headers=HEADERS, timeout=10)
    if response.status_code != 200:
        raise RuntimeError(f"Fetch failed: {response.status_code} for {url}")

    response.encoding = "utf-8"
    html = response.text

    tmp_path = cache_path.with_suffix(".tmp")
    tmp_path.write_text(html, encoding="utf-8")
    tmp_path.replace(cache_path)

    print(f"FETCH {cache_path.name} ({len(html)} chars)")
    return html

def main():
    fetch_page(
        "https://books.toscrape.com/catalogue/page-1.html",
        CACHE_DIR / "catalogue-page-1.html"
    )


if __name__ == "__main__":
    main()
