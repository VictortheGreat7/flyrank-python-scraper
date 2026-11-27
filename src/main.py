import json
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup
from pydantic import BaseModel, ConfigDict, Field, ValidationError

HEADERS = {
    "User-Agent": "FlyRankInternshipA9/1.0 (+https://github.com/VictortheGreat7/flyrank-python-scraper)"
}
CACHE_DIR = Path(__file__).resolve().parent.parent / "cache"
CACHE_DIR.mkdir(parents=True, exist_ok=True)
OUTPUT_DIR = Path(__file__).resolve().parent.parent / "output"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
START_URL = "https://books.toscrape.com/catalogue/page-1.html"
MAX_PAGES = 3
DELAY_SECONDS = 0.6


class BookRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1)
    product_url: str = Field(pattern=r"^https://")
    price_text: str = Field(min_length=1)
    price_gbp: float = Field(ge=0)
    availability_text: str = Field(min_length=1)
    rating_text: Literal["One", "Two", "Three", "Four", "Five"]
    description: str | None = None
    source_page: str = Field(pattern=r"^https://")
    fetched_at: datetime


def cache_path_for(url):
    path = urlparse(url).path.strip("/")
    return CACHE_DIR / (path.replace("/", "__") or "index")


def fetch_page(url):
    cache_path = cache_path_for(url)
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
            discovered.append(
                {
                    "product_url": urljoin(page_url, a["href"]),
                    "source_page": page_url,
                }
            )

        next_a = soup.select_one("li.next a")
        if next_a:
            page_url = urljoin(page_url, next_a["href"])
        else:
            page_url = None

    unique = {}
    for item in discovered:
        unique.setdefault(item["product_url"], item)

    discovered_books = list(unique.values())
    print(
        f"catalogue_pages={pages}, discovered={len(discovered)}, unique_urls={len(discovered_books)}"
    )

    return discovered_books


def extract_book(html, product_url, source_page):
    soup = BeautifulSoup(html, "html.parser")
    main = soup.select_one("div.product_main")

    rating_tag = main.select_one("p.star-rating")
    desc_tag = soup.select_one("#product_description + p")

    title = main.select_one("h1").get_text(strip=True)
    price_text = main.select_one("p.price_color").get_text(strip=True)
    availability_text = " ".join(main.select_one("p.availability").get_text().split())
    rating_text = next(c for c in rating_tag["class"] if c != "star-rating")
    description = desc_tag.get_text(strip=True) if desc_tag else None
    fetched_at = datetime.now(UTC).isoformat()

    return {
        "title": title,
        "product_url": product_url,
        "price_text": price_text,
        "availability_text": availability_text,
        "rating_text": rating_text,
        "description": description,
        "source_page": source_page,
        "fetched_at": fetched_at,
    }


def parse_price(price_text):
    return float(price_text.replace("£", "").replace(",", "").strip())


def normalize(raw):
    clean = dict(raw)
    clean["price_gbp"] = parse_price(raw["price_text"])
    return clean


def store(records):
    by_url = {r["product_url"]: r for r in records}
    return list(by_url.values())


def write_json(path, data):
    path.write_text(
        json.dumps(data, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def validate_records(raw_records):
    valid, errors = [], []

    for raw in raw_records:
        try:
            clean = normalize(raw)
            book = BookRecord.model_validate(clean)
            valid.append(book.model_dump(mode="json"))
        except ValidationError as e:
            errors.append(
                {
                    "product_url": raw.get("product_url"),
                    "error": e.errors(
                        include_url=False, include_context=False, include_input=False
                    ),
                }
            )
        except ValueError as e:
            errors.append(
                {
                    "product_url": raw.get("product_url"),
                    "error": str(e),
                }
            )

    return valid, errors


def main():
    discovered_books = discover_book_urls()

    raw_records = []
    for book in discovered_books:
        html = fetch_page(book["product_url"])
        record = extract_book(html, book["product_url"], book["source_page"])
        raw_records.append(record)

    print(f"detail_pages={len(raw_records)}")

    valid, errors = validate_records(raw_records)
    clean_records = store(valid)

    write_json(OUTPUT_DIR / "books.json", clean_records)
    write_json(OUTPUT_DIR / "errors.json", errors)

    print(f"records={len(clean_records)}")


if __name__ == "__main__":
    main()
